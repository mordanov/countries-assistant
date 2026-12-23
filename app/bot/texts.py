"""All user-visible bot text in one place. Error codes come from the services."""

import html

from app.models import Lesson

HELP = (
    "<b>Countries of the World Assistant</b>\n\n"
    "/new - create a lesson (next country, or /new Spain)\n"
    "/current - show the current lesson\n"
    "/history - previous lessons and their documents\n"
    "/countries - countries without a completed lesson\n"
    "/help - this message\n\n"
    "When a lesson is waiting for content, send two files: "
    "<code>presentation.md</code> and <code>speech.md</code>."
)
NO_CURRENT = "There is no active lesson. Use /new to create one."
NO_ELIGIBLE = "Every country already has a completed lesson. Nothing to create."
NOT_FOUND_COUNTRY = "No country matches that name. Try /countries."
PICK_COUNTRY = "Several countries match. Pick one:"
NEW_MENU = "Create a lesson for the next available country, or pick one."
ONLY_MD = "Only Markdown files (.md) are accepted. Send presentation.md and speech.md."
DOWNLOAD_FAILED = "Telegram did not let me download that file. Please send it again."
PROCESSING = "Both files received. Creating the PDF documents..."
GENERIC_ERROR = "Something went wrong. The details are in the log. Please try again."

_ERRORS = {
    "UNEXPECTED_FILENAME": "Unexpected file name. Send exactly presentation.md and speech.md.",
    "FILE_TOO_LARGE": "That file is too large (the limit is 1 MB).",
    "FILE_NOT_UTF8": "That file is not UTF-8 text. Save it as UTF-8 and send it again.",
    "FILE_EMPTY": "That file is empty. Send a file with content.",
    "LESSON_NOT_ACCEPTING_FILES": "The current lesson does not accept files now (see /current).",
    "NO_ACTIVE_LESSON": NO_CURRENT,
    "ACTIVE_LESSON_EXISTS": "A lesson is already active. Finish it first (see /current).",
    "FILES_MISSING": "Both files are needed first: presentation.md and speech.md.",
    "INVALID_STATUS_TRANSITION": "That action is not possible in the current lesson status.",
    "ARCHIVE_UNAVAILABLE": "The archive did not answer. Press the button to try again.",
    "ARCHIVE_AUTH_FAILED": "The archive rejected the API key. The administrator must fix it.",
    "ARCHIVE_BLOCKED": "The archive blocked this server for a while. Try again later.",
    "ARCHIVE_INVALID_FILES": "The archive rejected the files.",
    "ARCHIVE_INVALID_BUNDLE_ID": "The archive rejected the lesson identifier.",
    "PDF_RENDER_FAILED": "The Markdown cannot be turned into a PDF. Fix the files and resend them.",
    "PROCESSING_FAILED": "Processing failed unexpectedly. Press the button to try again.",
    "NOT_FOUND": "Not found.",
    "COUNTRY_NOT_FOUND": NOT_FOUND_COUNTRY,
}


def error_text(code: str) -> str:
    return _ERRORS.get(code, GENERIC_ERROR)


def country_name(lesson: Lesson) -> str:
    c = lesson.country
    return f"{html.escape(c.name_ru)} ({html.escape(c.name_en)})"


def lesson_text(lesson: Lesson, stored: set[str]) -> str:
    lines = [
        f"<b>{country_name(lesson)}</b>",
        f"Status: <b>{lesson.status}</b>",
        f"Lesson ID: <code>{lesson.id}</code>",
    ]
    if lesson.status == "CONTENT_PENDING":
        missing = [f for f in ("presentation.md", "speech.md") if f not in stored]
        lines.append("Waiting for: " + ", ".join(missing) if missing else "Both files are stored.")
    elif lesson.status == "FAILED":
        lines.append(
            "Processing failed. Press Process files to try again, or send the files again."
        )
    elif lesson.status == "PROCESSING":
        lines.append("The documents are being created.")
    elif lesson.status == "READY":
        lines.append("The documents are ready. Complete the lesson when you are done.")
    if lesson.status in ("READY", "COMPLETED"):
        lines.append(archive_line(lesson))
    if lesson.status == "COMPLETED":
        lines.append(
            "Completed " + (lesson.completed_at.strftime("%Y-%m-%d") if lesson.completed_at else "")
        )
    return "\n".join(lines)


def archive_line(lesson: Lesson) -> str:
    """Where the files are. The bundle folder is named after the lesson ID."""
    if lesson.archive_folder_id is None:
        return "The archive is disabled, so the files were not stored."
    return (
        f"PDF and Markdown files are in the archive, folder <code>{lesson.id}</code> "
        f"(folder ID {html.escape(lesson.archive_folder_id)})."
    )


def received(filename: str, missing: tuple[str, ...]) -> str:
    return f"Received {filename}. Still missing: {', '.join(missing)}."
