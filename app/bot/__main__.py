"""Run the bot: `python -m app.bot`."""

import logging
import sys

from telegram import Update

from app.bot.application import build_application
from app.bot.deps import Deps
from app.config import get_settings
from app.db import get_sessionmaker
from app.logging import configure_logging, get_logger
from app.services.storage_service import get_storage


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    # httpx logs every request URL at INFO, and the Bot API URL contains the token.
    for noisy in ("httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    log = get_logger(__name__)

    if settings.telegram_bot_token is None or settings.telegram_allowed_user_id is None:
        sys.exit("TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_USER_ID must be set to run the bot")
    deps = Deps(get_sessionmaker(), settings, get_storage())
    app = build_application(
        deps, settings.telegram_bot_token.get_secret_value(), settings.telegram_allowed_user_id
    )
    log.info("bot starting")
    app.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY])


if __name__ == "__main__":
    main()
