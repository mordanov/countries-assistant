"""Inline keyboards. callback_data is `prefix:value` and stays under 64 bytes."""

import uuid

from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup as Markup

from app.models import Country, Lesson

PAGE_SIZE = 10
HISTORY_PAGE_SIZE = 8
_ICON = {"COMPLETED": "✅", "READY": "📄", "FAILED": "⚠️"}


def new_menu() -> Markup:
    return Markup(
        [
            [Button("Next available country", callback_data="nn")],
            [Button("Pick from list", callback_data="cp:0")],
        ]
    )


def countries_page(countries: list[Country], page: int, total: int) -> Markup:
    rows = [
        [Button(c.name_ru, callback_data=f"nc:{c.id}") for c in countries[i : i + 2]]
        for i in range(0, len(countries), 2)
    ]
    rows.append(_pager("cp", page, total, PAGE_SIZE))
    return Markup([r for r in rows if r])


def choose_country(countries: list[Country]) -> Markup:
    return Markup(
        [[Button(f"{c.name_ru} ({c.name_en})", callback_data=f"nc:{c.id}")] for c in countries]
    )


def history_page(lessons: list[Lesson], page: int, has_next: bool) -> Markup:
    rows = [
        [Button(f"{_ICON.get(x.status, '•')} {x.country.name_ru}", callback_data=f"lesson:{x.id}")]
        for x in lessons
    ]
    pager = []
    if page > 0:
        pager.append(Button("< Newer", callback_data=f"hp:{page - 1}"))
    if has_next:
        pager.append(Button("Older >", callback_data=f"hp:{page + 1}"))
    return Markup(rows + ([pager] if pager else []))


def lesson_actions(
    lesson_id: uuid.UUID, *, has_documents: bool, can_complete: bool, can_process: bool
) -> Markup | None:
    rows = []
    if can_process:
        rows.append([Button("Process files", callback_data=f"proc:{lesson_id}")])
    if has_documents:
        rows.append([Button("Download PDFs", callback_data=f"dl:{lesson_id}")])
    if can_complete:
        rows.append([Button("Complete lesson", callback_data=f"done:{lesson_id}")])
    return Markup(rows) if rows else None


def download_links(urls: dict[str, str]) -> Markup:
    return Markup([[Button(label, url=url)] for label, url in urls.items()])


def retry(lesson_id: uuid.UUID) -> Markup:
    return Markup([[Button("Try again", callback_data=f"proc:{lesson_id}")]])


def _pager(prefix: str, page: int, total: int, size: int) -> list[Button]:
    row = []
    if page > 0:
        row.append(Button("< Back", callback_data=f"{prefix}:{page - 1}"))
    if (page + 1) * size < total:
        row.append(Button("Next >", callback_data=f"{prefix}:{page + 1}"))
    return row
