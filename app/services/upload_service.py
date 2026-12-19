"""Markdown validation and the temporary store for received files (PostgreSQL, restart-safe)."""

import re
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.logging import get_logger
from app.models import Lesson, LessonStatus, LessonUpload

log = get_logger(__name__)

PRESENTATION_MD = "presentation.md"
SPEECH_MD = "speech.md"
REQUIRED_FILES = (PRESENTATION_MD, SPEECH_MD)
MAX_BYTES = 1_000_000
SLIDE_SEPARATOR = re.compile(r"^[ \t]*---[ \t]*$", re.MULTILINE)

UNEXPECTED_FILENAME = "UNEXPECTED_FILENAME"
FILE_TOO_LARGE = "FILE_TOO_LARGE"
FILE_NOT_UTF8 = "FILE_NOT_UTF8"
FILE_EMPTY = "FILE_EMPTY"
LESSON_NOT_ACCEPTING_FILES = "LESSON_NOT_ACCEPTING_FILES"


def normalize_filename(name: str) -> str:
    """Return the canonical filename or raise. Matching is case-insensitive."""
    lowered = name.strip().lower()
    if lowered not in REQUIRED_FILES:
        raise AppError(UNEXPECTED_FILENAME, 422)
    return lowered


def validate_markdown(data: bytes) -> str:
    """Return the decoded text. Raises AppError with a stable code on bad input."""
    if len(data) > MAX_BYTES:
        raise AppError(FILE_TOO_LARGE, 422)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise AppError(FILE_NOT_UTF8, 422) from None
    if "\x00" in text or not SLIDE_SEPARATOR.sub("", text).strip():
        raise AppError(FILE_EMPTY, 422)
    return text


def split_slides(markdown: str) -> list[str]:
    """Split a presentation on `---` lines. Empty slides are dropped."""
    return [s.strip() for s in SLIDE_SEPARATOR.split(markdown) if s.strip()]


@dataclass(frozen=True)
class ReceiveResult:
    filename: str
    duplicate: bool  # the same Telegram file was already stored: nothing changed
    missing: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.missing


async def stored_filenames(session: AsyncSession, lesson_id: uuid.UUID) -> set[str]:
    rows = await session.scalars(
        select(LessonUpload.filename).where(LessonUpload.lesson_id == lesson_id)
    )
    return set(rows.all())


async def receive_markdown(
    session: AsyncSession,
    lesson: Lesson,
    *,
    filename: str,
    data: bytes,
    file_unique_id: str | None = None,
) -> ReceiveResult:
    """Validate and store one file. Sending a file again replaces the stored one."""
    if lesson.status not in (LessonStatus.CONTENT_PENDING, LessonStatus.FAILED):
        raise AppError(LESSON_NOT_ACCEPTING_FILES, 409)
    name = normalize_filename(filename)
    text = validate_markdown(data)

    existing = await session.scalar(
        select(LessonUpload).where(
            LessonUpload.lesson_id == lesson.id, LessonUpload.filename == name
        )
    )
    duplicate = (
        existing is not None
        and file_unique_id is not None
        and existing.telegram_file_unique_id == file_unique_id
    )
    if duplicate:
        log.info("duplicate document ignored", extra={"lesson_id": str(lesson.id), "file": name})
    elif existing is not None:
        existing.content = text
        existing.telegram_file_unique_id = file_unique_id
    else:
        session.add(
            LessonUpload(
                lesson_id=lesson.id,
                filename=name,
                content=text,
                telegram_file_unique_id=file_unique_id,
            )
        )
    await session.commit()
    log.info(
        "document received",
        extra={"lesson_id": str(lesson.id), "file": name, "size_bytes": len(data)},
    )
    have = await stored_filenames(session, lesson.id)
    missing = tuple(f for f in REQUIRED_FILES if f not in have)
    return ReceiveResult(filename=name, duplicate=duplicate, missing=missing)
