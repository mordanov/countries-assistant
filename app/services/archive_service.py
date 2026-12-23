"""Client of the existing Archive Bundle API. The archive replaces the whole bundle, so all
files (two Markdown and two PDF) are always sent together. Server errors are retried; auth and
validation errors are not."""

import asyncio
import uuid

import httpx

from app.config import Settings
from app.errors import AppError
from app.logging import get_logger

log = get_logger(__name__)

ATTEMPTS = 3
BACKOFF_SECONDS = 1.0
# Status code -> (stable error code). Everything else below 500 is treated as a bad request.
_FATAL = {
    400: "ARCHIVE_INVALID_FILES",
    401: "ARCHIVE_AUTH_FAILED",
    422: "ARCHIVE_INVALID_BUNDLE_ID",
    429: "ARCHIVE_BLOCKED",
}


async def upload_bundle(
    settings: Settings,
    lesson_id: uuid.UUID,
    files: dict[str, tuple[bytes, str]],
    *,
    client: httpx.AsyncClient | None = None,
    backoff: float = BACKOFF_SECONDS,
) -> str | None:
    """PUT the bundle. Returns the archive folder id, or None when the archive is disabled."""
    if not settings.archive_enabled:
        log.warning("archive disabled: skipping bundle upload", extra={"lesson_id": str(lesson_id)})
        return None
    if settings.archive_bundle_api_key is None:  # Settings validation makes this unreachable
        raise AppError("ARCHIVE_AUTH_FAILED", 502)
    url = f"{settings.archive_bundle_api_url.rstrip('/')}/api/v1/uploads/bundle/{lesson_id}"
    headers = {"X-API-Key": settings.archive_bundle_api_key.get_secret_value()}
    multipart = [("files", (name, data, ctype)) for name, (data, ctype) in files.items()]

    own = client is None
    http = client or httpx.AsyncClient(timeout=30)
    try:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                response = await http.put(url, headers=headers, files=multipart)
            except httpx.TransportError as exc:
                log.warning(
                    "archive request failed",
                    extra={"attempt": attempt, "error": type(exc).__name__},
                )
            else:
                if response.status_code < 400:
                    log.info("archive bundle stored", extra={"lesson_id": str(lesson_id)})
                    return _folder_id(response, lesson_id)
                log.warning(
                    "archive request rejected",
                    extra={"attempt": attempt, "status": response.status_code},
                )
                if response.status_code < 500:
                    raise AppError(_FATAL.get(response.status_code, "ARCHIVE_INVALID_FILES"), 502)
            if attempt < ATTEMPTS:
                await asyncio.sleep(backoff * 2 ** (attempt - 1))
    finally:
        if own:
            await http.aclose()
    raise AppError("ARCHIVE_UNAVAILABLE", 502)


def _folder_id(response: httpx.Response, lesson_id: uuid.UUID) -> str:
    # The response body is not specified. Use an id field if there is one; the folder is named
    # after the bundle id, so that is the fallback.
    try:
        body = response.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        for key in ("folder_id", "id"):
            if isinstance(body.get(key), str):
                return str(body[key])
    return str(lesson_id)
