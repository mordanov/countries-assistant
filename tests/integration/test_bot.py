"""Bot handlers run against real PostgreSQL, moto S3 and a mocked archive. No Telegram needed."""

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from telegram.error import TelegramError
from telegram.ext import ApplicationHandlerStop

from app.bot import texts
from app.bot.application import build_application
from app.bot.deps import Deps
from app.bot.handlers import commands, documents
from app.config import get_settings
from app.models import Lesson
from app.services import lesson_service
from app.services.storage_service import Storage

pytestmark = pytest.mark.integration

SPEECH = "# Рассказ\n\nТекст.".encode()
PRESENTATION = "# Слайд\n\n---\n# Ещё слайд".encode()


class Chat:
    """Collects what the bot sends, in order."""

    def __init__(self) -> None:
        self.reply_text = AsyncMock()

    @property
    def texts(self) -> list[str]:
        return [c.args[0] for c in self.reply_text.call_args_list]

    @property
    def last_markup(self) -> Any:
        return self.reply_text.call_args_list[-1].kwargs.get("reply_markup")


def _buttons(markup: Any) -> list[Any]:
    return [b for row in markup.inline_keyboard for b in row]


def _update(chat: Chat, *, document: Any = None, data: str | None = None) -> Any:
    query = None
    if data is not None:
        query = SimpleNamespace(
            data=data, answer=AsyncMock(), message=chat, edit_message_text=AsyncMock()
        )
    return SimpleNamespace(
        effective_message=SimpleNamespace(reply_text=chat.reply_text, document=document),
        callback_query=query,
    )


def _document(name: str, content: bytes, unique_id: str) -> Any:
    tg_file = SimpleNamespace(download_as_bytearray=AsyncMock(return_value=bytearray(content)))
    return SimpleNamespace(
        file_name=name,
        file_size=len(content),
        file_unique_id=unique_id,
        get_file=AsyncMock(return_value=tg_file),
    )


def _archive(status: int) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(status, json={"folder_id": "f"}))
    )


@pytest.fixture
async def deps(session: AsyncSession, storage: Storage) -> AsyncIterator[Deps]:
    engine = session.bind
    assert isinstance(engine, AsyncEngine)
    d = Deps(
        async_sessionmaker(engine, expire_on_commit=False),
        get_settings(),
        storage,
        archive_client=_archive(200),
    )
    yield d
    assert d.archive_client is not None
    await d.archive_client.aclose()


def _ctx(deps: Deps, *args: str) -> Any:
    return SimpleNamespace(bot_data={"deps": deps}, args=list(args))


async def _send(deps: Deps, chat: Chat, name: str, content: bytes, unique_id: str) -> None:
    update = _update(chat, document=_document(name, content, unique_id))
    await documents.on_document(update, _ctx(deps))


async def _current(deps: Deps) -> Lesson:
    async with deps.sessionmaker() as s:
        lesson = await lesson_service.get_current_lesson(s)
    assert lesson is not None
    return lesson


async def test_only_the_allowed_user_passes_the_gate(deps: Deps) -> None:
    app = build_application(deps, "123456:TEST-TOKEN", allowed_user_id=42)
    gate = app.handlers[-1][0].callback
    await gate(SimpleNamespace(effective_user=SimpleNamespace(id=42)), None)
    for user in (SimpleNamespace(id=7), None):
        with pytest.raises(ApplicationHandlerStop):
            await gate(SimpleNamespace(effective_user=user), None)


async def test_new_by_name_then_current(deps: Deps) -> None:
    chat = Chat()
    await commands.new(_update(chat), _ctx(deps, "spain"))
    assert "Испания" in chat.texts[0]
    lesson = await _current(deps)
    assert str(lesson.id) in chat.texts[0]

    again = Chat()
    await commands.current(_update(again), _ctx(deps))
    assert "CONTENT_PENDING" in again.texts[0]
    assert "presentation.md, speech.md" in again.texts[0]


async def test_new_without_name_offers_buttons_and_next_country_creates(deps: Deps) -> None:
    chat = Chat()
    await commands.new(_update(chat), _ctx(deps))
    assert [b.callback_data for b in _buttons(chat.last_markup)] == ["nn", "cp:0"]

    await commands.new_next(_update(chat, data="nn"), _ctx(deps))
    assert "CONTENT_PENDING" in chat.texts[-1]
    await commands.new_next(_update(chat, data="nn"), _ctx(deps))
    assert chat.texts[-1] == texts.error_text("ACTIVE_LESSON_EXISTS")


async def test_unknown_country_name(deps: Deps) -> None:
    chat = Chat()
    await commands.new(_update(chat), _ctx(deps, "Atlantis"))
    assert chat.texts == [texts.NOT_FOUND_COUNTRY]


async def test_countries_page_and_choosing_a_country(deps: Deps) -> None:
    chat = Chat()
    update = _update(chat, data="cp:0")
    await commands.countries_page(update, _ctx(deps))
    update.callback_query.edit_message_text.assert_awaited_once()
    markup = update.callback_query.edit_message_text.call_args.kwargs["reply_markup"]
    buttons = _buttons(markup)
    assert buttons[-1].callback_data == "cp:1"
    await commands.new_for_country(_update(chat, data=buttons[0].callback_data), _ctx(deps))
    assert "CONTENT_PENDING" in chat.texts[-1]


async def test_uploads_in_either_order_produce_ready_lesson_with_links(deps: Deps) -> None:
    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    chat = Chat()
    await _send(deps, chat, "speech.md", SPEECH, "u1")
    assert chat.texts == [texts.received("speech.md", ("presentation.md",))]

    await _send(deps, chat, "presentation.md", PRESENTATION, "u2")
    assert chat.texts[1] == texts.PROCESSING
    assert "READY" in chat.texts[2]
    assert "Испания" in chat.texts[2]
    links = _buttons(chat.last_markup)
    assert len(links) == 2
    assert all(b.url and "X-Amz-Signature" in b.url for b in links)
    assert (await _current(deps)).status == "READY"


async def test_file_checks(deps: Deps) -> None:
    chat = Chat()
    await _send(deps, chat, "presentation.md", PRESENTATION, "u1")  # no lesson yet
    assert chat.texts[-1] == texts.NO_CURRENT

    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    await _send(deps, chat, "notes.txt", b"x", "u2")
    assert chat.texts[-1] == texts.ONLY_MD
    await _send(deps, chat, "notes.md", b"x", "u3")
    assert chat.texts[-1] == texts.error_text("UNEXPECTED_FILENAME")
    await _send(deps, chat, "speech.md", b"", "u4")
    assert chat.texts[-1] == texts.error_text("FILE_EMPTY")


async def test_duplicate_update_is_not_processed_twice(deps: Deps) -> None:
    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    chat = Chat()
    await _send(deps, chat, "speech.md", SPEECH, "u1")
    await _send(deps, chat, "speech.md", SPEECH, "u1")
    assert "already received" in chat.texts[-1]


async def test_download_failure_stores_nothing(deps: Deps) -> None:
    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    chat = Chat()
    document = _document("speech.md", SPEECH, "u1")
    document.get_file = AsyncMock(side_effect=TelegramError("boom"))
    await documents.on_document(_update(chat, document=document), _ctx(deps))
    assert chat.texts == [texts.DOWNLOAD_FAILED]
    await commands.current(_update(chat), _ctx(deps))
    assert "Waiting for: presentation.md, speech.md" in chat.texts[-1]


async def test_failed_processing_can_be_retried_from_the_button(deps: Deps) -> None:
    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    assert deps.archive_client is not None
    await deps.archive_client.aclose()
    deps.archive_client = _archive(401)

    chat = Chat()
    await _send(deps, chat, "speech.md", SPEECH, "u1")
    await _send(deps, chat, "presentation.md", PRESENTATION, "u2")
    assert chat.texts[-1] == texts.error_text("ARCHIVE_AUTH_FAILED")
    retry = _buttons(chat.last_markup)[0]
    lesson = await _current(deps)
    assert (lesson.status, retry.callback_data) == ("FAILED", f"proc:{lesson.id}")

    deps.archive_client = _archive(200)  # the administrator fixed the key
    await commands.process(_update(chat, data=retry.callback_data), _ctx(deps))
    assert "READY" in chat.texts[-1]


async def test_history_open_download_and_complete(deps: Deps) -> None:
    await commands.new(_update(Chat()), _ctx(deps, "spain"))
    chat = Chat()
    await _send(deps, chat, "speech.md", SPEECH, "u1")
    await _send(deps, chat, "presentation.md", PRESENTATION, "u2")
    lesson = await _current(deps)

    await commands.complete(_update(chat, data=f"done:{lesson.id}"), _ctx(deps))
    assert "COMPLETED" in chat.texts[-1]
    assert "Download PDFs" in [b.text for b in _buttons(chat.last_markup)]

    hist = _update(chat)
    await commands.history(hist, _ctx(deps))
    open_button = _buttons(chat.last_markup)[0]
    assert open_button.callback_data == f"lesson:{lesson.id}"
    assert "Испания" in open_button.text

    await commands.download(_update(chat, data=f"dl:{lesson.id}"), _ctx(deps))
    assert chat.texts[-1] == texts.LINKS_VALID
    assert len(_buttons(chat.last_markup)) == 2
