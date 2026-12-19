from collections.abc import AsyncIterator, Iterator

import httpx
import pytest

from app.config import get_settings
from app.main import create_app


@pytest.fixture(autouse=True)
def _env(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("SECRET_KEY", "test-only-key-0123456789abcdef0123456789")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5432/x_test")
    monkeypatch.setenv("PLANNER_API_KEY", "test-planner-key")
    monkeypatch.setenv("ARCHIVE_ENABLED", "true")
    monkeypatch.setenv("ARCHIVE_BUNDLE_API_KEY", "test-archive-key")
    monkeypatch.setenv("S3_ENDPOINT_URL", "https://s3.test.invalid")
    monkeypatch.setenv("S3_REGION", "us-east-1")
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "test-secret-key")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
