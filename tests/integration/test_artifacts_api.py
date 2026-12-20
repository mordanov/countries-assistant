import uuid

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Lesson
from app.services import processing_service, upload_service
from app.services.storage_service import Storage

pytestmark = pytest.mark.integration


async def _ready(session: AsyncSession, storage: Storage, lesson: Lesson) -> None:
    for name, data in (("speech.md", b"# Speech"), ("presentation.md", b"# Slide")):
        await upload_service.receive_markdown(session, lesson, filename=name, data=data)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))
    ) as archive:
        await processing_service.process_lesson(
            session, get_settings(), storage, lesson.id, archive_client=archive
        )


async def test_list_and_download(
    db_client: httpx.AsyncClient, session: AsyncSession, storage: Storage, lesson: Lesson
) -> None:
    await _ready(session, storage, lesson)

    listing = await db_client.get(f"/api/v1/lessons/{lesson.id}/artifacts")
    assert listing.status_code == 200
    assert [a["artifact_type"] for a in listing.json()] == ["PRESENTATION", "SPEECH"]
    assert {a["filename"] for a in listing.json()} == {"presentation.pdf", "speech.pdf"}

    response = await db_client.get(f"/api/v1/lessons/{lesson.id}/artifacts/SPEECH/download")
    assert response.status_code == 200
    body = response.json()
    assert body["expires_in"] == 900
    assert f"lessons/{lesson.id}/speech.pdf" in body["url"]
    assert "X-Amz-Signature" in body["url"]
    assert "test-secret-key" not in body["url"]


async def test_download_without_artifact(db_client: httpx.AsyncClient, lesson: Lesson) -> None:
    response = await db_client.get(f"/api/v1/lessons/{lesson.id}/artifacts/SPEECH/download")
    assert (response.status_code, response.json()) == (404, {"error": "ARTIFACT_NOT_FOUND"})
    assert (await db_client.get(f"/api/v1/lessons/{lesson.id}/artifacts")).json() == []


async def test_unknown_lesson_and_type(db_client: httpx.AsyncClient, lesson: Lesson) -> None:
    assert (await db_client.get(f"/api/v1/lessons/{uuid.uuid4()}/artifacts")).status_code == 404
    bad = await db_client.get(f"/api/v1/lessons/{lesson.id}/artifacts/VIDEO/download")
    assert bad.status_code == 422
