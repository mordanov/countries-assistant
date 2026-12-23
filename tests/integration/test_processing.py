import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.errors import AppError
from app.models import Lesson, LessonStatus
from app.services import processing_service, upload_service

pytestmark = pytest.mark.integration

PRESENTATION = "# Испания\n\n---\n# Еда".encode()
SPEECH = "# Рассказ\n\nЖила-была страна.".encode()


def _archive(*statuses: int, sent: list[httpx.Request] | None = None) -> httpx.AsyncClient:
    answers = list(statuses)

    def handler(request: httpx.Request) -> httpx.Response:
        if sent is not None:
            sent.append(request)
        status = answers.pop(0) if len(answers) > 1 else answers[0]
        return httpx.Response(status, json={"folder_id": "f1"} if status < 400 else {})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _send_both(session: AsyncSession, lesson: Lesson) -> None:
    await upload_service.receive_markdown(
        session, lesson, filename="speech.md", data=SPEECH, file_unique_id="u-speech"
    )
    await upload_service.receive_markdown(
        session, lesson, filename="presentation.md", data=PRESENTATION, file_unique_id="u-pres"
    )


async def _process(session: AsyncSession, lesson: Lesson, archive: httpx.AsyncClient) -> Lesson:
    async with archive:
        return await processing_service.process_lesson(
            session, get_settings(), lesson.id, archive_client=archive, archive_backoff=0
        )


async def test_files_are_accepted_in_either_order_and_progress_is_reported(
    session: AsyncSession, lesson: Lesson
) -> None:
    first = await upload_service.receive_markdown(
        session, lesson, filename="speech.md", data=SPEECH, file_unique_id="u1"
    )
    assert (first.missing, first.complete) == (("presentation.md",), False)
    second = await upload_service.receive_markdown(
        session, lesson, filename="PRESENTATION.md", data=PRESENTATION, file_unique_id="u2"
    )
    assert second.complete


async def test_same_telegram_file_is_a_duplicate(session: AsyncSession, lesson: Lesson) -> None:
    async def send(data: bytes, unique_id: str) -> bool:
        result = await upload_service.receive_markdown(
            session, lesson, filename="speech.md", data=data, file_unique_id=unique_id
        )
        return result.duplicate

    assert not await send(SPEECH, "u1")
    assert await send(SPEECH, "u1")
    assert not await send(b"new text", "u9")


async def test_bad_files_are_rejected_and_not_stored(session: AsyncSession, lesson: Lesson) -> None:
    with pytest.raises(AppError) as err:
        await upload_service.receive_markdown(session, lesson, filename="notes.md", data=b"x")
    assert err.value.code == "UNEXPECTED_FILENAME"
    with pytest.raises(AppError):
        await upload_service.receive_markdown(session, lesson, filename="speech.md", data=b"")
    assert await upload_service.stored_filenames(session, lesson.id) == set()


async def test_full_processing_stores_markdown_and_pdfs_in_the_archive(
    session: AsyncSession, lesson: Lesson
) -> None:
    await _send_both(session, lesson)
    sent: list[httpx.Request] = []
    result = await _process(session, lesson, _archive(200, sent=sent))

    assert result.status == LessonStatus.READY
    assert result.archive_folder_id == "f1"
    assert len(sent) == 1
    body = sent[0].content
    for name in ("presentation.md", "speech.md", "presentation.pdf", "speech.pdf"):
        assert f'filename="{name}"'.encode() in body
    assert body.count(b"%PDF") >= 2
    assert await upload_service.stored_filenames(session, lesson.id) == set()  # temporary copy gone


async def test_archive_failure_keeps_the_files_and_a_retry_succeeds(
    session: AsyncSession, lesson: Lesson
) -> None:
    await _send_both(session, lesson)
    with pytest.raises(AppError) as err:
        await _process(session, lesson, _archive(500))
    assert err.value.code == "ARCHIVE_UNAVAILABLE"

    await session.refresh(lesson)
    assert lesson.status == LessonStatus.FAILED
    assert await upload_service.stored_filenames(session, lesson.id) == {
        "presentation.md",
        "speech.md",
    }

    result = await _process(session, lesson, _archive(200))  # recovery: same stored files
    assert result.status == LessonStatus.READY


async def test_processing_needs_both_files(session: AsyncSession, lesson: Lesson) -> None:
    await upload_service.receive_markdown(session, lesson, filename="speech.md", data=SPEECH)
    with pytest.raises(AppError) as err:
        await _process(session, lesson, _archive(200))
    assert err.value.code == "FILES_MISSING"
    await session.refresh(lesson)
    assert lesson.status == LessonStatus.CONTENT_PENDING


async def test_ready_lesson_refuses_new_files(session: AsyncSession, lesson: Lesson) -> None:
    await _send_both(session, lesson)
    await _process(session, lesson, _archive(200))
    with pytest.raises(AppError) as err:
        await upload_service.receive_markdown(session, lesson, filename="speech.md", data=SPEECH)
    assert err.value.code == "LESSON_NOT_ACCEPTING_FILES"


async def test_interrupted_processing_is_failed_at_startup(
    session: AsyncSession, lesson: Lesson
) -> None:
    lesson.status = LessonStatus.PROCESSING
    await session.commit()
    assert await processing_service.fail_interrupted(session) == 1
    await session.refresh(lesson)
    assert lesson.status == LessonStatus.FAILED
    assert await processing_service.fail_interrupted(session) == 0
