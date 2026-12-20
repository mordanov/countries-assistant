import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.logging import get_logger
from app.models import ArtifactType, LessonArtifact
from app.services.storage_service import Storage

log = get_logger(__name__)

ARTIFACT_NOT_FOUND = "ARTIFACT_NOT_FOUND"


async def list_artifacts(session: AsyncSession, lesson_id: uuid.UUID) -> list[LessonArtifact]:
    rows = await session.scalars(
        select(LessonArtifact)
        .where(LessonArtifact.lesson_id == lesson_id)
        .order_by(LessonArtifact.artifact_type)
    )
    return list(rows.all())


async def download_url(
    session: AsyncSession, storage: Storage, lesson_id: uuid.UUID, kind: ArtifactType
) -> str:
    """A short-lived presigned URL, created on every request and never stored."""
    artifact = await session.scalar(
        select(LessonArtifact).where(
            LessonArtifact.lesson_id == lesson_id, LessonArtifact.artifact_type == kind
        )
    )
    if artifact is None:
        raise AppError(ARTIFACT_NOT_FOUND, 404)
    log.info("download url created", extra={"lesson_id": str(lesson_id), "artifact": kind})
    return storage.presigned_url(artifact.object_key, artifact.filename)
