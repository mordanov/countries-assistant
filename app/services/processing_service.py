"""Turn the two stored Markdown files into a READY lesson.

Order: render both PDFs (no side effects), store the bundle in the archive, upload both PDFs.
The lesson is READY only after every step succeeded. Any failure marks it FAILED; sending the
files again (or calling process_lesson again) retries. Every step is safe to repeat.
"""

import uuid

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import AppError
from app.logging import get_logger
from app.models import ArtifactType, Lesson, LessonArtifact, LessonStatus, LessonUpload
from app.services import archive_service, lesson_service, pdf_service, storage_service
from app.services.storage_service import Storage
from app.services.upload_service import (
    LESSON_NOT_ACCEPTING_FILES,
    PRESENTATION_MD,
    REQUIRED_FILES,
    SPEECH_MD,
)

log = get_logger(__name__)

FILES_MISSING = "FILES_MISSING"
PROCESSING_FAILED = "PROCESSING_FAILED"


async def process_lesson(
    session: AsyncSession,
    settings: Settings,
    storage: Storage,
    lesson_id: uuid.UUID,
    *,
    archive_client: httpx.AsyncClient | None = None,
    archive_backoff: float = archive_service.BACKOFF_SECONDS,
) -> Lesson:
    files = await _start(session, lesson_id)
    try:
        presentation, speech = await pdf_service.render_pdfs(
            files[PRESENTATION_MD], files[SPEECH_MD]
        )
        folder_id = await archive_service.upload_bundle(
            settings, lesson_id, files, client=archive_client, backoff=archive_backoff
        )
        pdfs = {ArtifactType.PRESENTATION: presentation, ArtifactType.SPEECH: speech}
        for kind, data in pdfs.items():
            await storage.upload_pdf(storage_service.object_key(lesson_id, kind), data)
        return await _finish(session, storage, lesson_id, folder_id, pdfs)
    except AppError as exc:
        await _fail(session, lesson_id, exc.code)
        raise
    except Exception:
        log.exception("lesson processing crashed", extra={"lesson_id": str(lesson_id)})
        await _fail(session, lesson_id, PROCESSING_FAILED)
        raise AppError(PROCESSING_FAILED, 500) from None


async def _start(session: AsyncSession, lesson_id: uuid.UUID) -> dict[str, str]:
    lesson = await session.scalar(
        select(Lesson)
        .where(Lesson.id == lesson_id)
        .with_for_update(of=Lesson)
        .execution_options(populate_existing=True)
    )
    if lesson is None:
        raise AppError("NOT_FOUND", 404)
    if lesson.status not in (LessonStatus.CONTENT_PENDING, LessonStatus.FAILED):
        await session.rollback()
        raise AppError(LESSON_NOT_ACCEPTING_FILES, 409)
    rows = (
        await session.scalars(select(LessonUpload).where(LessonUpload.lesson_id == lesson_id))
    ).all()
    files = {r.filename: r.content for r in rows}
    if not all(name in files for name in REQUIRED_FILES):
        await session.rollback()
        raise AppError(FILES_MISSING, 409)
    await lesson_service.change_status(session, lesson, LessonStatus.PROCESSING)
    await session.commit()
    return files


async def _finish(
    session: AsyncSession,
    storage: Storage,
    lesson_id: uuid.UUID,
    folder_id: str | None,
    pdfs: dict[ArtifactType, bytes],
) -> Lesson:
    lesson = await lesson_service.get_lesson(session, lesson_id)
    await session.execute(delete(LessonArtifact).where(LessonArtifact.lesson_id == lesson_id))
    for kind, data in pdfs.items():
        session.add(
            LessonArtifact(
                lesson_id=lesson_id,
                artifact_type=kind,
                bucket=storage.bucket,
                object_key=storage_service.object_key(lesson_id, kind),
                filename=storage_service.pdf_filename(kind),
                content_type=storage_service.PDF_CONTENT_TYPE,
                size_bytes=len(data),
            )
        )
    lesson.archive_folder_id = folder_id
    await session.execute(delete(LessonUpload).where(LessonUpload.lesson_id == lesson_id))
    await lesson_service.change_status(session, lesson, LessonStatus.READY)
    await session.commit()
    await session.refresh(lesson)
    return lesson


async def _fail(session: AsyncSession, lesson_id: uuid.UUID, code: str) -> None:
    await session.rollback()
    lesson = await lesson_service.get_lesson(session, lesson_id)
    if lesson.status == LessonStatus.PROCESSING:
        await lesson_service.change_status(session, lesson, LessonStatus.FAILED)
        await session.commit()
    log.error("lesson processing failed", extra={"lesson_id": str(lesson_id), "error_code": code})


async def fail_interrupted(session: AsyncSession) -> int:
    """At startup: a lesson left in PROCESSING by a crash or restart becomes FAILED."""
    ids = (
        await session.scalars(select(Lesson.id).where(Lesson.status == LessonStatus.PROCESSING))
    ).all()
    for lesson_id in ids:
        await _fail(session, lesson_id, "INTERRUPTED")
    return len(ids)
