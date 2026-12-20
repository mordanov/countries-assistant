import asyncio
import contextlib
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from app.bot import texts
from app.bot.deps import Deps
from app.bot.handlers import commands, documents
from app.bot.handlers.common import Context
from app.db import dispose
from app.logging import get_logger
from app.services import processing_service

log = get_logger(__name__)

HEARTBEAT_FILE = Path("/tmp/bot-heartbeat")  # noqa: S108 - tmpfs inside the container
HEARTBEAT_SECONDS = 30


def build_application(deps: Deps, token: str, allowed_user_id: int) -> Application:  # type: ignore[type-arg]
    app = (
        ApplicationBuilder()
        .token(token)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )
    app.bot_data["deps"] = deps

    async def gate(update: Update, _: Context) -> None:
        """Fail closed: anyone but the configured user is ignored."""
        user = update.effective_user
        if user is None or user.id != allowed_user_id:
            log.warning(
                "update from a user that is not allowed", extra={"user_id": user and user.id}
            )
            raise ApplicationHandlerStop

    app.add_handler(TypeHandler(Update, gate), group=-1)
    for name, handler in (
        ("start", commands.start),
        ("help", commands.start),
        ("new", commands.new),
        ("current", commands.current),
        ("history", commands.history),
        ("countries", commands.countries),
    ):
        app.add_handler(CommandHandler(name, handler))
    for pattern, handler in (
        (r"^nn$", commands.new_next),
        (r"^nc:", commands.new_for_country),
        (r"^cp:\d+$", commands.countries_page),
        (r"^hp:\d+$", commands.history_page),
        (r"^lesson:", commands.open_lesson),
        (r"^dl:", commands.download),
        (r"^done:", commands.complete),
        (r"^proc:", commands.process),
    ):
        app.add_handler(CallbackQueryHandler(handler, pattern=pattern))
    app.add_handler(MessageHandler(filters.Document.ALL, documents.on_document))
    app.add_error_handler(_on_error)
    return app


async def _on_error(update: object, context: Context) -> None:
    log.error("unhandled bot error", exc_info=context.error)
    if isinstance(update, Update) and update.effective_message is not None:
        await update.effective_message.reply_text(texts.GENERIC_ERROR)


async def _post_init(app: Application) -> None:  # type: ignore[type-arg]
    deps: Deps = app.bot_data["deps"]
    async with deps.sessionmaker() as session:
        interrupted = await processing_service.fail_interrupted(session)
    if interrupted:
        log.warning("interrupted lessons marked FAILED", extra={"count": interrupted})
    app.bot_data["heartbeat"] = asyncio.create_task(_heartbeat())


async def _post_shutdown(app: Application) -> None:  # type: ignore[type-arg]
    task: asyncio.Task[None] | None = app.bot_data.get("heartbeat")
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await dispose()


async def _heartbeat() -> None:
    """The container health check reads the age of this file."""
    while True:
        await asyncio.to_thread(HEARTBEAT_FILE.touch)
        await asyncio.sleep(HEARTBEAT_SECONDS)
