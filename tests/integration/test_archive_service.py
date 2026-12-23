import uuid

import httpx
import pytest

from app.config import get_settings
from app.errors import AppError
from app.services.archive_service import upload_bundle

pytestmark = pytest.mark.integration

FILES = {
    "presentation.md": ("# Слайд".encode(), "text/markdown"),
    "speech.md": ("Рассказ".encode(), "text/markdown"),
    "speech.pdf": (b"%PDF-1.7", "application/pdf"),
}
LESSON = uuid.UUID("12345678-1234-5678-1234-567812345678")


class Server:
    """A mocked archive: answers with the given statuses in order and records the requests."""

    def __init__(self, *statuses: int) -> None:
        self.statuses = list(statuses)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
        return httpx.Response(status, json={"folder_id": "folder-1"} if status < 400 else {})

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))


async def _upload(server: Server) -> str | None:
    async with server.client() as client:
        return await upload_bundle(get_settings(), LESSON, FILES, client=client, backoff=0)


async def test_sends_all_files_in_one_put_with_the_key() -> None:
    server = Server(200)
    assert await _upload(server) == "folder-1"
    (request,) = server.requests
    assert request.method == "PUT"
    assert str(request.url) == f"http://archive-backend:8000/api/v1/uploads/bundle/{LESSON}"
    assert request.headers["X-API-Key"] == "test-archive-key"
    body = request.content
    assert body.count(b'name="files"') == 3
    assert b'filename="presentation.md"' in body
    assert b'filename="speech.md"' in body
    assert body.count(b"Content-Type: text/markdown") == 2
    assert body.count(b"Content-Type: application/pdf") == 1


async def test_server_errors_are_retried_with_the_same_request() -> None:
    server = Server(503, 500, 200)
    assert await _upload(server) == "folder-1"
    assert len(server.requests) == 3
    for request in server.requests:  # the boundary differs, the files do not
        assert b'filename="presentation.md"' in request.content
        assert b'filename="speech.md"' in request.content
        assert "Слайд".encode() in request.content


async def test_gives_up_after_three_server_errors() -> None:
    server = Server(500)
    with pytest.raises(AppError) as err:
        await _upload(server)
    assert err.value.code == "ARCHIVE_UNAVAILABLE"
    assert len(server.requests) == 3


async def test_network_errors_are_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        folder = await upload_bundle(get_settings(), LESSON, FILES, client=client, backoff=0)
    assert calls == 3
    assert folder == str(LESSON)  # no id in the response: the folder is named after the bundle


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "ARCHIVE_INVALID_FILES"),
        (401, "ARCHIVE_AUTH_FAILED"),
        (422, "ARCHIVE_INVALID_BUNDLE_ID"),
        (429, "ARCHIVE_BLOCKED"),
    ],
)
async def test_client_errors_are_not_retried(status: int, code: str) -> None:
    server = Server(status)
    with pytest.raises(AppError) as err:
        await _upload(server)
    assert err.value.code == code
    assert len(server.requests) == 1


async def test_disabled_archive_makes_no_request() -> None:
    server = Server(200)
    settings = get_settings().model_copy(update={"archive_enabled": False})
    async with server.client() as client:
        assert await upload_bundle(settings, LESSON, FILES, client=client) is None
    assert server.requests == []
