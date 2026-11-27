import asyncio
import json
import logging
import socket
from typing import Any
from uuid import UUID, uuid4

from redis.exceptions import ResponseError

from market_intelligence.cache.client import (
    close_redis_client,
    create_redis_client,
)
from market_intelligence.core.config import Settings
from market_intelligence.db.pool import create_database_pool
from market_intelligence.db.repositories.datasets import (
    get_dataset_columns,
    get_ready_dataset_for_user,
)
from market_intelligence.db.repositories.research_jobs import (
    DEFAULT_LEASE_DURATION_SECONDS,
    claim_research_job,
    complete_research_job,
    get_research_job,
    get_research_job_execution_context,
    heartbeat_research_job,
    initialize_research_jobs,
    retry_research_job,
)
from market_intelligence.mcp.langchain_bridge import MCPToolBridge
from market_intelligence.orchestration.graph import build_research_graph
from market_intelligence.orchestration.visualizations import (
    build_research_visualizations,
)
from market_intelligence.services.dataset_analytics_context import (
    UploadedDatasetContext,
)
from market_intelligence.services.dataset_ingestion import (
    resolve_registered_dataset_file,
)
from market_intelligence.services.reference_image_analyzer import (
    analyze_reference_images,
)
from market_intelligence.services.reference_image_context import (
    load_verified_reference_images,
)
from market_intelligence.services.research_model_selection import (
    resolve_research_model_settings,
)
from market_intelligence.services.research_outbox_publisher import (
    run_outbox_publisher,
)
from market_intelligence.services.research_queue import (
    MAX_MALFORMED_DELIVERIES,
    QUEUE_GROUP,
    QUEUE_STREAM,
    acknowledge_research_message,
    dead_letter_research_message,
    get_pending_delivery_count,
    publish_job_event,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


LEASE_DURATION_SECONDS = DEFAULT_LEASE_DURATION_SECONDS
HEARTBEAT_INTERVAL_SECONDS = max(1, LEASE_DURATION_SECONDS // 3)
CANCELLATION_POLL_INTERVAL_SECONDS = 1.0


class LeaseLostError(RuntimeError):
    """Raised when a worker no longer owns its job lease."""


class JobCancelledError(RuntimeError):
    """Raised when a user cancels an active research job."""


async def publish_event_best_effort(
    redis: Any,
    job_id: UUID,
    event: str,
    data: dict[str, Any],
) -> None:
    """
    Publish a Redis event without allowing event delivery failure
    to change the authoritative PostgreSQL job state.
    """

    try:
        await publish_job_event(
            redis,
            job_id,
            event,
            data,
        )
    except Exception:
        logger.exception(
            "Unable to publish %s event for job %s. PostgreSQL remains authoritative.",
            event,
            job_id,
        )


async def maintain_job_lease(
    pool: Any,
    job_id: UUID,
    lease_token: UUID,
) -> None:
    """
    Renew the database lease periodically while a job is running.
    """

    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)

        try:
            renewed = await heartbeat_research_job(
                pool,
                job_id,
                lease_token,
                lease_duration_seconds=LEASE_DURATION_SECONDS,
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            raise LeaseLostError(f"Unable to renew lease for job {job_id}.") from exc

        if not renewed:
            job = await get_research_job(pool, job_id)

            if job is not None and job["status"] == "cancelled":
                raise JobCancelledError(f"Research job {job_id} was cancelled by the user.")

            raise LeaseLostError(f"Worker no longer owns the lease for job {job_id}.")


async def monitor_job_cancellation(
    pool: Any,
    job_id: UUID,
) -> None:
    """
    Poll PostgreSQL for cancellation while the research graph is executing.

    PostgreSQL remains the authoritative source of job state.
    """

    while True:
        await asyncio.sleep(CANCELLATION_POLL_INTERVAL_SECONDS)

        try:
            job = await get_research_job(pool, job_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "Unable to check cancellation status for job %s.",
                job_id,
            )
            continue

        if job is None:
            raise LeaseLostError(f"Research job {job_id} no longer exists.")

        current_status = job["status"]

        if current_status == "cancelled":
            raise JobCancelledError(f"Research job {job_id} was cancelled by the user.")

        if current_status != "running":
            raise LeaseLostError(
                f"Research job {job_id} is no longer running. Current status: {current_status}."
            )


async def handle_malformed_queue_message(
    redis: Any,
    message_id: str | bytes,
    fields: dict[Any, Any],
    error: Exception,
) -> None:
    """
    Keep malformed messages pending until their delivery limit is reached.
    Then atomically move them to the dead-letter stream.
    """

    try:
        delivery_count = await get_pending_delivery_count(
            redis,
            message_id,
        )

        if delivery_count is None:
            logger.warning(
                "Malformed message %s is no longer pending.",
                message_id,
            )
            return

        if delivery_count < MAX_MALFORMED_DELIVERIES:
            logger.warning(
                "Malformed message %s has delivery %s/%s. It will remain pending for recovery.",
                message_id,
                delivery_count,
                MAX_MALFORMED_DELIVERIES,
            )
            return

        dead_lettered = await dead_letter_research_message(
            redis,
            message_id,
            fields,
            delivery_count,
            f"{type(error).__name__}: {error}",
        )

        if dead_lettered:
            logger.error(
                "Malformed message %s moved to dead-letter stream after %s deliveries.",
                message_id,
                delivery_count,
            )
        else:
            logger.warning(
                "Malformed message %s could not be dead-lettered because it is no longer pending.",
                message_id,
            )

    except Exception:
        logger.exception(
            "Unable to process malformed queue message %s. It will remain pending for recovery.",
            message_id,
        )


async def maintain_redis_pending_message(
    redis: Any,
    job_id: UUID,
    message_id: str | bytes,
    consumer_name: str,
) -> None:
    """
    Refresh the Redis pending-message idle timer while a job is executing.

    PostgreSQL remains authoritative for job ownership. Redis heartbeat
    failures are logged but do not independently invalidate the job.
    """

    while True:
        await asyncio.sleep(HEARTBEAT_INTERVAL_SECONDS)

        try:
            claimed_ids = await redis.xclaim(
                QUEUE_STREAM,
                QUEUE_GROUP,
                consumer_name,
                min_idle_time=0,
                message_ids=[message_id],
                justid=True,
            )

            if not claimed_ids:
                logger.warning(
                    "Redis pending message %s for job %s could not be refreshed.",
                    message_id,
                    job_id,
                )

        except Exception:
            logger.exception(
                "Unable to refresh Redis pending message %s for job %s. "
                "PostgreSQL lease remains authoritative.",
                message_id,
                job_id,
            )

async def prepare_research_graph_input(
    payload: dict[str, Any],
    settings: Settings,
    *,
    pool: Any | None,
    job_owner_id: UUID | None,
) -> dict[str, Any]:
    """
    Prepare graph input while keeping reference-image files outside graph state.

    Only the validated dashboard design specification is forwarded to
    LangGraph. Image IDs, paths, bytes and model-selection metadata stay out.
    """

    graph_payload = dict(payload)

    reference_image_ids = graph_payload.pop("reference_image_ids", [])

    # These fields configure execution, not graph state.
    graph_payload.pop("model_provider", None)
    graph_payload.pop("model_id", None)

    # Never accept a client-supplied design specification.
    graph_payload.pop("dashboard_design_spec", None)

    if not reference_image_ids:
        return graph_payload

    if pool is None:
        raise RuntimeError(
            "Database access is required to process reference images."
        )

    verified_images = await load_verified_reference_images(
        pool,
        reference_image_ids,
        job_owner_id,
        settings,
    )

    design_spec = await analyze_reference_images(
        settings,
        verified_images,
    )

    graph_payload["dashboard_design_spec"] = design_spec.model_dump(
        mode="json"
    )

    return graph_payload

async def execute_research_graph(
    job_id: UUID,
    payload: dict[str, Any],
    settings: Settings,
    redis: Any,
    *,
    uploaded_dataset_context: UploadedDatasetContext | None = None,
    pool: Any | None = None,
    job_owner_id: UUID | None = None,
) -> dict[str, Any]:
    """
    Execute the LangGraph research workflow and publish progress events.
    """

    graph_input = await prepare_research_graph_input(
        payload,
        settings,
        pool=pool,
        job_owner_id=job_owner_id,
    )

    async with MCPToolBridge() as bridge:
        graph = build_research_graph(
            bridge.tools,
            settings=settings,
            uploaded_dataset_context=uploaded_dataset_context,
        )

        final_state: dict[str, Any] = {}
        emitted_stages: set[str] = set()

        progress_checks = [
            (
                "supervisor_decision",
                "planning",
                "Research plan prepared.",
            ),
            (
                "internal_data",
                "internal_retrieval",
                "Internal data retrieval completed.",
            ),
            (
                "external_evidence",
                "external_retrieval",
                "External evidence retrieval completed.",
            ),
            (
                "quantitative_analysis",
                "quantitative_analysis",
                "Quantitative analysis completed.",
            ),
            (
                "uploaded_dataset_analytics",
                "uploaded_dataset_analytics",
                "Uploaded dataset analytics completed.",
            ),
            (
                "collector_findings",
                "evidence_assessment",
                "Evidence assessment completed.",
            ),
            (
                "analyst_findings",
                "interpretation",
                "Analytical interpretation completed.",
            ),
        ]

        async for snapshot in graph.astream(
            graph_input,
            stream_mode="values",
        ):
            final_state = snapshot

            for key, stage, message in progress_checks:
                if key in snapshot and stage not in emitted_stages:
                    emitted_stages.add(stage)

                    await publish_event_best_effort(
                        redis,
                        job_id,
                        "progress",
                        {
                            "stage": stage,
                            "message": message,
                        },
                    )

        report = final_state.get("report")

        if not report:
            raise RuntimeError("Research graph completed without generating a report.")

        internal_data = final_state.get("internal_data")

        if not isinstance(internal_data, dict):
            internal_data = {}

        visualizations = build_research_visualizations(internal_data)

        return {
            "report": report,
            "analyst_findings": final_state.get("analyst_findings"),
            "collector_findings": final_state.get("collector_findings"),
            "evidence_grade": final_state.get("evidence_grade"),
            "quantitative_analysis": final_state.get("quantitative_analysis"),
            "uploaded_dataset_analytics_plan": final_state.get("uploaded_dataset_analytics_plan"),
            "uploaded_dataset_analytics": final_state.get("uploaded_dataset_analytics"),
            "uploaded_dataset_analytics_status": final_state.get(
                "uploaded_dataset_analytics_status"
            ),
            "visualizations": visualizations,
            "dashboard_design_spec": final_state.get("dashboard_design_spec"),
            "errors": final_state.get("errors", []),
        }


async def execute_with_heartbeat(
    job_id: UUID,
    lease_token: UUID,
    payload: dict[str, Any],
    settings: Settings,
    redis: Any,
    pool: Any,
    message_id: str | bytes | None = None,
    consumer_name: str | None = None,
    *,
    uploaded_dataset_context: UploadedDatasetContext | None = None,
    job_owner_id: UUID | None = None,
) -> dict[str, Any]:
    """
    Run the research graph while maintaining its PostgreSQL lease
    and, when available, its Redis pending-message idle timer.

    Losing PostgreSQL lease ownership cancels graph execution.
    Redis heartbeat failures do not override PostgreSQL ownership.
    """

    execution_task = asyncio.create_task(
        execute_research_graph(
            job_id,
            payload,
            settings,
            redis,
            uploaded_dataset_context=uploaded_dataset_context,
            pool=pool,
            job_owner_id=job_owner_id,
        ),
        name=f"research-execution-{job_id}",
    )

    heartbeat_task = asyncio.create_task(
        maintain_job_lease(
            pool,
            job_id,
            lease_token,
        ),
        name=f"research-heartbeat-{job_id}",
    )

    cancellation_task = asyncio.create_task(
        monitor_job_cancellation(
            pool,
            job_id,
        ),
        name=f"research-cancellation-monitor-{job_id}",
    )

    tasks = [
        execution_task,
        heartbeat_task,
        cancellation_task,
    ]

    if message_id is not None:
        if consumer_name is None:
            raise ValueError("consumer_name is required when message_id is provided.")

        redis_heartbeat_task = asyncio.create_task(
            maintain_redis_pending_message(
                redis,
                job_id,
                message_id,
                consumer_name,
            ),
            name=f"redis-pending-heartbeat-{job_id}",
        )

        tasks.append(redis_heartbeat_task)

    try:
        done, _ = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_COMPLETED,
        )

        # Cancellation takes precedence when multiple tasks finish together.
        if cancellation_task in done:
            cancellation_task.result()

        # Prefer the graph result if execution has finished.
        # Database completion still verifies lease ownership.
        if execution_task in done:
            return execution_task.result()

        # A heartbeat task should never finish normally.
        for task in done:
            task.result()

        raise LeaseLostError(f"A heartbeat stopped unexpectedly for job {job_id}.")

    finally:
        for task in tasks:
            if not task.done():
                task.cancel()

        await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )


async def process_research_job(
    job_id: UUID,
    payload: dict[str, Any],
    settings: Settings,
    redis: Any,
    pool: Any,
    worker_id: str,
    message_id: str | bytes | None = None,
) -> bool:
    """
    Execute a job only after successfully acquiring its database lease.

    Returns:
        True:
            The queue message can be acknowledged.

        False:
            Another worker may own the job, or lease ownership was lost.
            Keep the Redis message pending for future recovery.
    """

    lease_token = await claim_research_job(
        pool,
        job_id,
        worker_id,
        lease_duration_seconds=LEASE_DURATION_SECONDS,
    )

    if lease_token is None:
        # Determine whether the job is active elsewhere or terminal.
        job = await get_research_job(
            pool,
            job_id,
        )

        if job is None:
            logger.error(
                "Queue message references nonexistent job %s.",
                job_id,
            )
            return True

        current_status = job["status"]

        if current_status == "completed":
            await publish_event_best_effort(
                redis,
                job_id,
                "completed",
                {
                    "message": "Research report generated successfully.",
                    "status": "completed",
                },
            )
            return True

        if current_status == "failed":
            await publish_event_best_effort(
                redis,
                job_id,
                "failed",
                {
                    "message": job.get("error") or "Research job failed.",
                    "status": "failed",
                },
            )
            return True

        if current_status == "cancelled":
            await publish_event_best_effort(
                redis,
                job_id,
                "cancelled",
                {
                    "message": "Research was cancelled.",
                    "status": "cancelled",
                },
            )
            return True

        logger.info(
            "Skipping job %s because it is not currently claimable. Current status: %s",
            job_id,
            current_status,
        )

        # Do not acknowledge a job that may still have an active owner.
        return False

    logger.info(
        "Worker %s acquired job %s, attempt %s.",
        worker_id,
        job_id,
        (await get_research_job(pool, job_id))["attempt_count"],
    )

    try:
        # PostgreSQL is authoritative for the job owner and request payload.
        # Never use the Redis-delivered payload to resolve user datasets.
        execution_context = await get_research_job_execution_context(
            pool,
            job_id,
        )

        if execution_context is None:
            raise RuntimeError(f"Research job {job_id} disappeared after it was claimed.")

        payload = execution_context["request_payload"]
        job_owner_id = execution_context["user_id"]
        effective_settings = resolve_research_model_settings(
            settings,
            payload,
        )

        uploaded_dataset_context: UploadedDatasetContext | None = None

        dataset_id_value = payload.get("dataset_id")

        if dataset_id_value is not None:
            try:
                dataset_id = UUID(str(dataset_id_value))
            except (TypeError, ValueError, AttributeError) as exc:
                raise ValueError("Research job contains an invalid dataset ID.") from exc

            if job_owner_id is None:
                raise ValueError(
                    "A research job without an owner cannot access an uploaded dataset."
                )

            dataset_record = await get_ready_dataset_for_user(
                pool,
                dataset_id,
                job_owner_id,
            )

            if dataset_record is None:
                raise ValueError(
                    "The research job references a dataset that is missing, "
                    "not ready, or not owned by the job owner."
                )

            # Verify the stored file against its registered metadata.
            # This checks its storage location, file size and SHA-256 checksum.
            dataset_path = await resolve_registered_dataset_file(
                dataset_record,
                expected_user_id=job_owner_id,
                settings=settings,
            )

            column_records = await get_dataset_columns(
                pool,
                dataset_id,
                job_owner_id,
            )
            if len(column_records) != dataset_record["column_count"]:
                raise ValueError(
                    "Registered dataset column metadata does not match "
                    "the dataset's recorded column count."
                )

            uploaded_dataset_context = UploadedDatasetContext(
                dataset_id=dataset_id,
                dataset_name=dataset_record["name"],
                file_path=dataset_path,
                file_format=dataset_record["file_format"],
                row_count=dataset_record["row_count"],
                column_count=dataset_record["column_count"],
                columns=tuple(dict(column) for column in column_records),
            )

            if not column_records:
                raise ValueError("The uploaded dataset does not contain registered columns.")

            logger.info(
                "Validated uploaded dataset %s for research job %s with %s columns.",
                dataset_id,
                job_id,
                len(column_records),
            )
        await publish_event_best_effort(
            redis,
            job_id,
            "started",
            {
                "message": "Research execution started.",
                "status": "running",
            },
        )

        result = await execute_with_heartbeat(
            job_id,
            lease_token,
            payload,
            effective_settings,
            redis,
            pool,
            message_id=message_id,
            consumer_name=worker_id,
            uploaded_dataset_context=uploaded_dataset_context,
            job_owner_id=job_owner_id
        )

        persisted = await complete_research_job(
            pool,
            job_id,
            result,
            lease_token=lease_token,
        )

        if not persisted:
            current_job = await get_research_job(
                pool,
                job_id,
            )

            if current_job is not None and current_job["status"] == "cancelled":
                await publish_event_best_effort(
                    redis,
                    job_id,
                    "cancelled",
                    {
                        "message": "Research was cancelled.",
                        "status": "cancelled",
                    },
                )

                return True

            logger.warning(
                "Job %s produced a result but its lease was no longer "
                "valid. The result was not persisted by this worker.",
                job_id,
            )

            return False

        # PostgreSQL completion succeeds independently of event delivery.
        await publish_event_best_effort(
            redis,
            job_id,
            "completed",
            {
                "message": "Research report generated successfully.",
                "status": "completed",
            },
        )

        logger.info(
            "Research job %s completed successfully.",
            job_id,
        )

        return True

    except LeaseLostError:
        logger.warning(
            "Worker %s lost ownership of job %s. Stopping this execution.",
            worker_id,
            job_id,
        )
    except JobCancelledError:
        logger.info(
            "Research job %s was cancelled. Stopping execution without retrying.",
            job_id,
        )

        await publish_event_best_effort(
            redis,
            job_id,
            "cancelled",
            {
                "message": "Research was cancelled.",
                "status": "cancelled",
            },
        )

        return True

    except Exception as exc:
        logger.exception(
            "Research job %s failed during execution.",
            job_id,
        )

        retry_status = await retry_research_job(
            pool,
            job_id,
            f"{type(exc).__name__}: {str(exc)}",
            lease_token=lease_token,
        )

        if retry_status is None:
            current_job = await get_research_job(
                pool,
                job_id,
            )

            if current_job is not None and current_job["status"] == "cancelled":
                await publish_event_best_effort(
                    redis,
                    job_id,
                    "cancelled",
                    {
                        "message": "Research was cancelled.",
                        "status": "cancelled",
                    },
                )

                return True

            logger.warning(
                "Worker %s could not schedule another attempt for job %s "
                "because it no longer owns the lease.",
                worker_id,
                job_id,
            )

            return False

        if retry_status == "queued":
            logger.warning(
                "Research job %s failed on this attempt and has been "
                "returned to the queue for another attempt.",
                job_id,
            )

            # Keep the Redis message pending. XAUTOCLAIM will make it
            # available for another attempt when its idle threshold is met.
            return False

        if retry_status == "failed":
            logger.error(
                "Research job %s exhausted its permitted attempts.",
                job_id,
            )

            await publish_event_best_effort(
                redis,
                job_id,
                "failed",
                {
                    "message": "Research execution failed after exhausting retry attempts.",
                    "status": "failed",
                },
            )

            return True

        logger.error(
            "Unexpected retry status %r for research job %s.",
            retry_status,
            job_id,
        )
        return False


async def run_worker() -> None:
    """Start the research consumer and transactional outbox publisher."""

    settings = Settings()

    redis = create_redis_client(settings)
    pool = None
    publisher_task: asyncio.Task | None = None

    consumer = f"{socket.gethostname()}-{uuid4().hex[:8]}"

    try:
        await redis.ping()

        pool = await create_database_pool(settings)

        # Initialize research jobs, lease migrations and outbox storage.
        await initialize_research_jobs(pool)

        # Initialize the Redis consumer group.
        try:
            await redis.xgroup_create(
                QUEUE_STREAM,
                QUEUE_GROUP,
                id="0",
                mkstream=True,
            )
        except ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

        logger.info(
            "Research worker started: %s",
            consumer,
        )

        # Run the outbox publisher independently from the research consumer.
        # Both tasks share the same Redis client and PostgreSQL pool.
        publisher_task = asyncio.create_task(
            run_outbox_publisher(redis, pool),
            name="research-outbox-publisher",
        )

        while True:
            # Recover abandoned Redis pending messages.
            claimed = await redis.xautoclaim(
                QUEUE_STREAM,
                QUEUE_GROUP,
                consumer,
                min_idle_time=LEASE_DURATION_SECONDS * 1000,
                start_id="0-0",
                count=1,
            )

            pending_entries = claimed[1]

            if pending_entries:
                entries = [(QUEUE_STREAM, pending_entries)]
            else:
                entries = await redis.xreadgroup(
                    QUEUE_GROUP,
                    consumer,
                    {QUEUE_STREAM: ">"},
                    count=1,
                    block=5000,
                )

            for _, messages in entries:
                for message_id, fields in messages:
                    try:
                        job_id = UUID(fields["job_id"])

                        payload = json.loads(fields["payload"])

                        if not isinstance(payload, dict):
                            raise ValueError("Research job payload must be a JSON object.")

                    except (
                        KeyError,
                        ValueError,
                        TypeError,
                        json.JSONDecodeError,
                    ) as exc:
                        logger.exception(
                            "Malformed research queue message %s.",
                            message_id,
                        )

                        await handle_malformed_queue_message(
                            redis,
                            message_id,
                            fields,
                            exc,
                        )

                        continue

                    try:
                        should_acknowledge = await process_research_job(
                            job_id,
                            payload,
                            settings,
                            redis,
                            pool,
                            consumer,
                            message_id=message_id,
                        )

                        if should_acknowledge:
                            acknowledged = await acknowledge_research_message(
                                redis,
                                message_id,
                            )

                            if not acknowledged:
                                logger.warning(
                                    "Queue message %s was already acknowledged "
                                    "or is no longer pending.",
                                    message_id,
                                )

                    except Exception:
                        logger.exception(
                            "Unexpected worker error for queue message %s.",
                            message_id,
                        )
                        # Leave the message pending for recovery.

    finally:
        # Stop the publisher before closing its shared dependencies.
        if publisher_task is not None:
            publisher_task.cancel()

            await asyncio.gather(
                publisher_task,
                return_exceptions=True,
            )

        if pool is not None:
            await pool.close()

        await close_redis_client(redis)


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
