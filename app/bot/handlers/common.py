import functools
from collections.abc import Callable, Coroutine
from typing import Any

from telegram import InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from app.bot import texts
from app.bot.deps import Deps
from app.errors import AppError
from app.logging import get_logger

log = get_logger(__name__)

Context = ContextTypes.DEFAULT_TYPE
Handler = Callable[[Update, Context], Coroutine[Any, Any, None]]


def get_deps(context: Any) -> Deps:
    deps: Deps = context.bot_data["deps"]
    return deps


async def reply(update: Update, text: str, markup: InlineKeyboardMarkup | None = None) -> None:
    message = update.effective_message
    if message is not None:
        await message.reply_text(text, parse_mode=ParseMode.HTML, reply_markup=markup)


def guarded(handler: Handler) -> Handler:
    """Answer the callback query and turn AppError into a readable message."""

    @functools.wraps(handler)
    async def wrapper(update: Update, context: Context) -> None:
        if update.callback_query is not None:
            await update.callback_query.answer()
        try:
            await handler(update, context)
        except AppError as exc:
            log.warning("bot request refused", extra={"error_code": exc.code})
            await reply(update, texts.error_text(exc.code))

    return wrapper
