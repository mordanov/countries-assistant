import uuid

import httpx
import pytest

pytestmark = pytest.mark.integration


async def test_list_countries(db_client: httpx.AsyncClient) -> None:
    response = await db_client.get("/api/v1/countries")
    assert response.status_code == 200
    body = response.json()
    assert len(body) == 249
    assert {"id", "iso_code", "name_ru", "name_en"} == set(body[0])


async def test_get_country(db_client: httpx.AsyncClient) -> None:
    country = (await db_client.get("/api/v1/countries")).json()[0]
    response = await db_client.get(f"/api/v1/countries/{country['id']}")
    assert response.status_code == 200
    assert response.json() == country


async def test_unknown_country_returns_error_code(db_client: httpx.AsyncClient) -> None:
    response = await db_client.get(f"/api/v1/countries/{uuid.uuid4()}")
    assert response.status_code == 404
    assert response.json() == {"error": "NOT_FOUND"}
