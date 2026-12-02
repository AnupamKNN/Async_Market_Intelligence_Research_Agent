from uuid import uuid4

import asyncpg
import pytest

from market_intelligence.core.config import Settings
from market_intelligence.db.pool import create_database_pool
from market_intelligence.db.repositories.auth import (
    create_email_user,
    initialize_auth_tables,
)
from market_intelligence.db.repositories.datasets import (
    create_dataset_record,
    get_dataset_columns,
    get_ready_dataset_for_user,
    initialize_dataset_tables,
)
from market_intelligence.db.repositories.research_jobs import (
    initialize_research_jobs,
)
from market_intelligence.ingestion.dataset_parser import (
    DatasetProfile,
    ParsedColumn,
)


@pytest.fixture
async def db_pool():
    pool = await create_database_pool(Settings())

    try:
        await initialize_research_jobs(pool)
        await initialize_auth_tables(pool)
        await initialize_dataset_tables(pool)

        yield pool

    finally:
        await pool.close()


@pytest.fixture
async def dataset_user(db_pool):
    user_id = uuid4()

    await create_email_user(
        db_pool,
        user_id,
        f"dataset-{user_id}@example.test",
        "Dataset Test User",
        "test-password-hash",
    )

    yield user_id

    await db_pool.execute(
        "DELETE FROM users WHERE id = $1",
        user_id,
    )


def build_test_profile() -> DatasetProfile:
    return DatasetProfile(
        row_count=3,
        column_count=2,
        columns=(
            ParsedColumn(
                ordinal_position=0,
                column_name="Product",
                normalized_name="product",
                inferred_type="string",
                null_count=0,
                distinct_count=3,
            ),
            ParsedColumn(
                ordinal_position=1,
                column_name="Revenue",
                normalized_name="revenue",
                inferred_type="number",
                null_count=1,
                distinct_count=None,
            ),
        ),
    )


@pytest.mark.asyncio
async def test_create_dataset_record_persists_dataset_and_columns(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    result = await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Sales Dataset",
        original_filename="sales.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="a" * 64,
        profile=build_test_profile(),
    )

    assert result["id"] == dataset_id
    assert result["user_id"] == dataset_user
    assert result["name"] == "Sales Dataset"
    assert result["status"] == "ready"
    assert result["row_count"] == 3
    assert result["column_count"] == 2

    columns = await db_pool.fetch(
        """
        SELECT
            ordinal_position,
            column_name,
            normalized_name,
            inferred_type,
            null_count,
            distinct_count
        FROM dataset_columns
        WHERE dataset_id = $1
        ORDER BY ordinal_position
        """,
        dataset_id,
    )

    assert len(columns) == 2

    assert columns[0]["column_name"] == "Product"
    assert columns[0]["normalized_name"] == "product"
    assert columns[0]["inferred_type"] == "string"
    assert columns[0]["distinct_count"] == 3

    assert columns[1]["column_name"] == "Revenue"
    assert columns[1]["normalized_name"] == "revenue"
    assert columns[1]["inferred_type"] == "number"
    assert columns[1]["null_count"] == 1
    assert columns[1]["distinct_count"] is None


@pytest.mark.asyncio
async def test_create_dataset_record_rolls_back_on_column_failure(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    invalid_profile = DatasetProfile(
        row_count=2,
        column_count=2,
        columns=(
            ParsedColumn(
                ordinal_position=0,
                column_name="Order ID",
                normalized_name="order_id",
                inferred_type="string",
                null_count=0,
                distinct_count=2,
            ),
            ParsedColumn(
                ordinal_position=1,
                column_name="order-id",
                normalized_name="order_id",
                inferred_type="string",
                null_count=0,
                distinct_count=2,
            ),
        ),
    )

    with pytest.raises(asyncpg.UniqueViolationError):
        await create_dataset_record(
            db_pool,
            dataset_id=dataset_id,
            user_id=dataset_user,
            name="Invalid Dataset",
            original_filename="invalid.csv",
            storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
            file_format="csv",
            mime_type="text/csv",
            file_size_bytes=100,
            checksum_sha256="b" * 64,
            profile=invalid_profile,
        )

    dataset_exists = await db_pool.fetchval(
        "SELECT EXISTS(SELECT 1 FROM datasets WHERE id = $1)",
        dataset_id,
    )

    column_count = await db_pool.fetchval(
        "SELECT COUNT(*) FROM dataset_columns WHERE dataset_id = $1",
        dataset_id,
    )

    assert dataset_exists is False
    assert column_count == 0


@pytest.mark.asyncio
async def test_get_ready_dataset_for_user_returns_owned_dataset(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Sales Dataset",
        original_filename="sales.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="a" * 64,
        profile=build_test_profile(),
    )

    result = await get_ready_dataset_for_user(
        db_pool,
        dataset_id,
        dataset_user,
    )

    assert result is not None
    assert result["id"] == dataset_id
    assert result["user_id"] == dataset_user
    assert result["name"] == "Sales Dataset"
    assert result["storage_key"] == f"{dataset_user}/{dataset_id.hex}.csv"
    assert result["status"] == "ready"


@pytest.mark.asyncio
async def test_get_ready_dataset_for_user_rejects_another_user(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()
    another_user_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Private Dataset",
        original_filename="private.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="b" * 64,
        profile=build_test_profile(),
    )

    result = await get_ready_dataset_for_user(
        db_pool,
        dataset_id,
        another_user_id,
    )

    assert result is None


@pytest.mark.asyncio
async def test_get_ready_dataset_for_user_rejects_non_ready_and_missing_datasets(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Pending Dataset",
        original_filename="pending.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="c" * 64,
        profile=build_test_profile(),
    )

    await db_pool.execute(
        """
        UPDATE datasets
        SET status = 'uploaded'
        WHERE id = $1
        """,
        dataset_id,
    )

    non_ready_result = await get_ready_dataset_for_user(
        db_pool,
        dataset_id,
        dataset_user,
    )

    missing_result = await get_ready_dataset_for_user(
        db_pool,
        uuid4(),
        dataset_user,
    )

    assert non_ready_result is None
    assert missing_result is None


@pytest.mark.asyncio
async def test_get_dataset_columns_returns_owned_columns_in_order(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Sales Dataset",
        original_filename="sales.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="a" * 64,
        profile=build_test_profile(),
    )

    columns = await get_dataset_columns(
        db_pool,
        dataset_id,
        dataset_user,
    )

    assert len(columns) == 2
    assert [column["ordinal_position"] for column in columns] == [0, 1]
    assert [column["normalized_name"] for column in columns] == [
        "product",
        "revenue",
    ]
    assert [column["inferred_type"] for column in columns] == [
        "string",
        "number",
    ]


@pytest.mark.asyncio
async def test_get_dataset_columns_rejects_another_user(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()
    another_user_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Private Dataset",
        original_filename="private.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="b" * 64,
        profile=build_test_profile(),
    )

    columns = await get_dataset_columns(
        db_pool,
        dataset_id,
        another_user_id,
    )

    assert columns == []


@pytest.mark.asyncio
async def test_get_dataset_columns_rejects_non_ready_and_missing_datasets(
    db_pool,
    dataset_user,
) -> None:
    dataset_id = uuid4()

    await create_dataset_record(
        db_pool,
        dataset_id=dataset_id,
        user_id=dataset_user,
        name="Pending Dataset",
        original_filename="pending.csv",
        storage_key=f"{dataset_user}/{dataset_id.hex}.csv",
        file_format="csv",
        mime_type="text/csv",
        file_size_bytes=1024,
        checksum_sha256="c" * 64,
        profile=build_test_profile(),
    )

    await db_pool.execute(
        """
        UPDATE datasets
        SET status = 'uploaded'
        WHERE id = $1
        """,
        dataset_id,
    )

    non_ready_columns = await get_dataset_columns(
        db_pool,
        dataset_id,
        dataset_user,
    )

    missing_columns = await get_dataset_columns(
        db_pool,
        uuid4(),
        dataset_user,
    )

    assert non_ready_columns == []
    assert missing_columns == []
