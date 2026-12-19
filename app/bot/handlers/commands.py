"""Commands and button presses. Business rules live in app.services."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession
from telegram import Update

from app.bot import keyboards, texts, views
from app.bot.handlers.common import Context, get_deps, guarded, reply
from app.errors import AppError
from app.logging import get_logger
from app.models import Lesson
from app.services import country_service, lesson_service, processing_service

log = get_logger(__name__)


def _arg(update: Update, index: int) -> str:
    data = update.callback_query.data if update.callback_query else ""
    return (data or "").split(":", 1)[index] if ":" in (data or "") else ""


@guarded
async def start(update: Update, context: Context) -> None:
    await reply(update, texts.HELP)


@guarded
async def new(update: Update, context: Context) -> None:
    name = " ".join(context.args or []).strip()
    if not name:
        await reply(update, texts.NEW_MENU, keyboards.new_menu())
        return
    async with get_deps(context).sessionmaker() as session:
        found = await country_service.search_countries(session, name)
        if len(found) == 1:
            lesson = await lesson_service.create_lesson(session, found[0].id)
            await _show(update, session, lesson)
        elif found:
            await reply(update, texts.PICK_COUNTRY, keyboards.choose_country(found))
        else:
            await reply(update, texts.NOT_FOUND_COUNTRY)


@guarded
async def new_next(update: Update, context: Context) -> None:
    async with get_deps(context).sessionmaker() as session:
        lesson = await lesson_service.create_next_lesson(session)
        if lesson is None:
            await reply(update, texts.NO_ELIGIBLE)
        else:
            await _show(update, session, lesson)


@guarded
async def new_for_country(update: Update, context: Context) -> None:
    async with get_deps(context).sessionmaker() as session:
        lesson = await lesson_service.create_lesson(session, uuid.UUID(_arg(update, 1)))
        await _show(update, session, lesson)


@guarded
async def current(update: Update, context: Context) -> None:
    async with get_deps(context).sessionmaker() as session:
        lesson = await lesson_service.get_current_lesson(session)
        if lesson is None:
            raise AppError(lesson_service.NO_ACTIVE_LESSON)
        await _show(update, session, lesson)


@guarded
async def countries(update: Update, context: Context) -> None:
    await _countries_page(update, context, 0)


@guarded
async def countries_page(update: Update, context: Context) -> None:
    await _countries_page(update, context, int(_arg(update, 1)))


async def _countries_page(update: Update, context: Context, page: int) -> None:
    async with get_deps(context).sessionmaker() as session:
        items, total = await country_service.available_countries(
            session, offset=page * keyboards.PAGE_SIZE, limit=keyboards.PAGE_SIZE
        )
    text = f"Countries without a completed lesson: {total}. Tap one to create its lesson."
    markup = keyboards.countries_page(items, page, total)
    query = update.callback_query
    if query is not None and query.message is not None:
        await query.edit_message_text(text, reply_markup=markup)
    else:
        await reply(update, text, markup)


@guarded
async def history(update: Update, context: Context) -> None:
    await _history_page(update, context, 0)


@guarded
async def history_page(update: Update, context: Context) -> None:
    await _history_page(update, context, int(_arg(update, 1)))


async def _history_page(update: Update, context: Context, page: int) -> None:
    size = keyboards.HISTORY_PAGE_SIZE
    async with get_deps(context).sessionmaker() as session:
        lessons = await lesson_service.list_lessons(
            session, status=None, limit=size + 1, offset=page * size
        )
    if not lessons and page == 0:
        await reply(update, "No lessons yet. Use /new to create one.")
        return
    text = "Lessons, newest first. Tap one to open it."
    markup = keyboards.history_page(lessons[:size], page, has_next=len(lessons) > size)
    query = update.callback_query
    if query is not None and query.message is not None:
        await query.edit_message_text(text, reply_markup=markup)
    else:
        await reply(update, text, markup)


@guarded
async def open_lesson(update: Update, context: Context) -> None:
    async with get_deps(context).sessionmaker() as session:
        lesson = await lesson_service.get_lesson(session, uuid.UUID(_arg(update, 1)))
        await _show(update, session, lesson)


@guarded
async def download(update: Update, context: Context) -> None:
    deps = get_deps(context)
    async with deps.sessionmaker() as session:
        lesson = await lesson_service.get_lesson(session, uuid.UUID(_arg(update, 1)))
        markup = await views.download_markup(session, deps.storage, lesson)
    await reply(update, texts.LINKS_VALID, markup)


@guarded
async def complete(update: Update, context: Context) -> None:
    async with get_deps(context).sessionmaker() as session:
        lesson = await lesson_service.complete_lesson(session, uuid.UUID(_arg(update, 1)))
        await _show(update, session, lesson)


@guarded
async def process(update: Update, context: Context) -> None:
    await process_and_report(update, context, uuid.UUID(_arg(update, 1)))


async def process_and_report(update: Update, context: Context, lesson_id: uuid.UUID) -> None:
    """Run the pipeline and tell the user the result. Shared with the document handler."""
    deps = get_deps(context)
    await reply(update, texts.PROCESSING)
    async with deps.sessionmaker() as session:
        try:
            lesson = await processing_service.process_lesson(
                session, deps.settings, deps.storage, lesson_id, archive_client=deps.archive_client
            )
        except AppError as exc:
            if exc.code in ("FILES_MISSING", "LESSON_NOT_ACCEPTING_FILES", "NOT_FOUND"):
                raise
            await reply(update, texts.error_text(exc.code), keyboards.retry(lesson_id))
            return
        markup = await views.download_markup(session, deps.storage, lesson)
    await reply(
        update,
        f"<b>{texts.country_name(lesson)}</b>\nStatus: <b>{lesson.status}</b>\n{texts.LINKS_VALID}",
        markup,
    )


async def _show(update: Update, session: AsyncSession, lesson: Lesson) -> None:
    text, markup = await views.lesson_view(session, lesson)
    await reply(update, text, markup)
