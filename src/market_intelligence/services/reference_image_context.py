"""Secure retrieval and verification of research reference images."""

import asyncio
from pathlib import Path
from uuid import UUID

from market_intelligence.core.config import Settings
from market_intelligence.db.repositories.reference_images import (
    get_reference_images_for_user,
)
from market_intelligence.services.reference_image_storage import (
    resolve_registered_reference_image_file,
)

VerifiedReferenceImage = tuple[Path, str]


async def load_verified_reference_images(
    pool,
    image_ids: object,
    user_id: UUID | None,
    settings: Settings,
) -> list[VerifiedReferenceImage]:
    """
    Retrieve and verify reference images belonging to a research-job owner.

    Returns in-memory file-path and MIME-type pairs. These must never be
    serialized into Redis messages or LangGraph state.
    """

    if image_ids is None:
        return []

    if not isinstance(image_ids, list):
        raise ValueError("Research job contains invalid reference-image IDs.")

    if not image_ids:
        return []

    if len(image_ids) > settings.reference_image_max_per_request:
        raise ValueError("Research job exceeds the reference-image limit.")

    if user_id is None:
        raise ValueError(
            "A research job without an owner cannot access reference images."
        )

    try:
        parsed_ids = [UUID(str(image_id)) for image_id in image_ids]
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(
            "Research job contains an invalid reference-image ID."
        ) from exc

    if len(set(parsed_ids)) != len(parsed_ids):
        raise ValueError("Research job contains duplicate reference-image IDs.")

    records = await get_reference_images_for_user(
        pool,
        parsed_ids,
        user_id,
    )

    if len(records) != len(parsed_ids):
        raise ValueError(
            "The research job references a missing reference image "
            "or an image not owned by the job owner."
        )

    verified_paths = await asyncio.gather(
        *(
            resolve_registered_reference_image_file(
                record,
                expected_user_id=user_id,
                settings=settings,
            )
            for record in records
        )
    )

    return [
        (path, record["mime_type"])
        for path, record in zip(verified_paths, records, strict=True)
    ]
