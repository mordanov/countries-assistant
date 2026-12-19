import httpx
import pytest

pytestmark = pytest.mark.unit


async def test_live(client: httpx.AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_ready_ok(client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    async def ok() -> bool:
        return True

    monkeypatch.setattr("app.api.health.dependencies_ok", ok)
    assert (await client.get("/health/ready")).status_code == 200
    assert (await client.get("/health")).status_code == 200


async def test_ready_unavailable(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def down() -> bool:
        return False

    monkeypatch.setattr("app.api.health.dependencies_ok", down)
    assert (await client.get("/health/ready")).status_code == 503
