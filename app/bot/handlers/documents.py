"""Telegram document uploads: presentation.md and speech.md, in either order."""

from telegram import Update
from telegram.error import TelegramError

from app.bot import texts
from app.bot.handlers.commands import process_and_report
from app.bot.handlers.common import Context, get_deps, guarded, reply
from app.errors import AppError
from app.logging import get_logger
from app.services import lesson_service, upload_service

log = get_logger(__name__)


@guarded
async def on_document(update: Update, context: Context) -> None:
    message = update.effective_message
    document = message.document if message else None
    if document is None:
        return
    name = document.file_name or ""
    if not name.lower().endswith(".md"):
        await reply(update, texts.ONLY_MD)
        return
    filename = upload_service.normalize_filename(name)  # AppError for unexpected names
    log.info(
        "telegram document received", extra={"file": filename, "size_bytes": document.file_size}
    )

    deps = get_deps(context)
    async with deps.sessionmaker() as session:
        lesson = await lesson_service.get_current_lesson(session)
        if lesson is None:
            raise AppError(lesson_service.NO_ACTIVE_LESSON)
        if document.file_size and document.file_size > upload_service.MAX_BYTES:
            raise AppError(upload_service.FILE_TOO_LARGE)
        try:
            tg_file = await document.get_file()
            data = bytes(await tg_file.download_as_bytearray())
        except TelegramError:
            log.exception("telegram file download failed")
            await reply(update, texts.DOWNLOAD_FAILED)
            return

        result = await upload_service.receive_markdown(
            session, lesson, filename=filename, data=data, file_unique_id=document.file_unique_id
        )
        lesson_id = lesson.id

    if result.duplicate and not result.complete:
        await reply(
            update, f"{filename} was already received. Still missing: {', '.join(result.missing)}."
        )
    elif not result.complete:
        await reply(update, texts.received(filename, result.missing))
    else:
        await process_and_report(update, context, lesson_id)
