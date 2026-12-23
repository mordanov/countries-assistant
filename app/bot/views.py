"""Build the text and buttons that describe one lesson."""

from sqlalchemy.ext.asyncio import AsyncSession
from telegram import InlineKeyboardMarkup

from app.bot import keyboards, texts
from app.models import Lesson, LessonStatus
from app.services import upload_service


async def lesson_view(
    session: AsyncSession, lesson: Lesson
) -> tuple[str, InlineKeyboardMarkup | None]:
    stored = await upload_service.stored_filenames(session, lesson.id)
    both_stored = all(f in stored for f in upload_service.REQUIRED_FILES)
    markup = keyboards.lesson_actions(
        lesson.id,
        can_complete=lesson.status == LessonStatus.READY,
        can_process=both_stored
        and lesson.status in (LessonStatus.CONTENT_PENDING, LessonStatus.FAILED),
    )
    return texts.lesson_text(lesson, stored), markup
