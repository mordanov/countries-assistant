"""Build the text and buttons that describe one lesson."""

from sqlalchemy.ext.asyncio import AsyncSession
from telegram import InlineKeyboardMarkup

from app.bot import keyboards, texts
from app.models import ArtifactType, Lesson, LessonStatus
from app.services import artifact_service, upload_service
from app.services.storage_service import Storage


async def lesson_view(
    session: AsyncSession, lesson: Lesson
) -> tuple[str, InlineKeyboardMarkup | None]:
    stored = await upload_service.stored_filenames(session, lesson.id)
    has_documents = bool(await artifact_service.list_artifacts(session, lesson.id))
    both_stored = all(f in stored for f in upload_service.REQUIRED_FILES)
    markup = keyboards.lesson_actions(
        lesson.id,
        has_documents=has_documents,
        can_complete=lesson.status == LessonStatus.READY,
        can_process=both_stored
        and lesson.status in (LessonStatus.CONTENT_PENDING, LessonStatus.FAILED),
    )
    return texts.lesson_text(lesson, stored, has_documents), markup


async def download_markup(
    session: AsyncSession, storage: Storage, lesson: Lesson
) -> InlineKeyboardMarkup:
    """URL buttons with fresh presigned links."""
    urls = {}
    for kind, label in (
        (ArtifactType.PRESENTATION, "Presentation (PDF)"),
        (ArtifactType.SPEECH, "Speaking script (PDF)"),
    ):
        urls[label] = await artifact_service.download_url(session, storage, lesson.id, kind)
    return keyboards.download_links(urls)
