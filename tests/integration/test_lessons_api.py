import uuid

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Country, Lesson, LessonStatus

pytestmark = pytest.mark.integration

PLANNER = {"X-API-Key": "test-planner-key"}


async def _country_id(client: httpx.AsyncClient, index: int = 0) -> str:
    return str((await client.get("/api/v1/countries")).json()[index]["id"])


async def _create(client: httpx.AsyncClient, index: int = 0) -> dict[str, object]:
    response = await client.post(
        "/api/v1/lessons", json={"country_id": await _country_id(client, index)}
    )
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


async def _set_status(session: AsyncSession, lesson_id: object, status: LessonStatus) -> None:
    await session.execute(update(Lesson).where(Lesson.id == lesson_id).values(status=status))
    await session.commit()


async def test_create_lesson(db_client: httpx.AsyncClient) -> None:
    lesson = await _create(db_client)
    assert lesson["status"] == "CONTENT_PENDING"
    assert lesson["completed_at"] is None
    assert isinstance(lesson["country"], dict)


async def test_create_lesson_unknown_country(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post("/api/v1/lessons", json={"country_id": str(uuid.uuid4())})
    assert (response.status_code, response.json()) == (404, {"error": "COUNTRY_NOT_FOUND"})


async def test_second_active_lesson_is_refused(db_client: httpx.AsyncClient) -> None:
    await _create(db_client, 0)
    response = await db_client.post(
        "/api/v1/lessons", json={"country_id": await _country_id(db_client, 1)}
    )
    assert (response.status_code, response.json()) == (409, {"error": "ACTIVE_LESSON_EXISTS"})


async def test_current_lesson(db_client: httpx.AsyncClient) -> None:
    missing = await db_client.get("/api/v1/lessons/current")
    assert (missing.status_code, missing.json()) == (404, {"error": "NO_ACTIVE_LESSON"})
    lesson = await _create(db_client)
    current = await db_client.get("/api/v1/lessons/current")
    assert current.json()["id"] == lesson["id"]


async def test_get_lesson_and_unknown(db_client: httpx.AsyncClient) -> None:
    lesson = await _create(db_client)
    assert (await db_client.get(f"/api/v1/lessons/{lesson['id']}")).json() == lesson
    assert (await db_client.get(f"/api/v1/lessons/{uuid.uuid4()}")).status_code == 404


async def test_next_requires_planner_key(db_client: httpx.AsyncClient) -> None:
    for headers in ({}, {"X-API-Key": "wrong"}):
        response = await db_client.post("/api/v1/lessons/next", headers=headers)
        assert (response.status_code, response.json()) == (401, {"error": "UNAUTHORIZED"})
    assert (await db_client.get("/api/v1/lessons/current")).status_code == 404  # nothing created


async def test_next_creates_lesson_then_refuses_while_active(db_client: httpx.AsyncClient) -> None:
    response = await db_client.post("/api/v1/lessons/next", headers=PLANNER)
    body = response.json()
    assert response.status_code == 200
    assert body["lesson"]["status"] == "CONTENT_PENDING"
    assert body["reason"] is None
    again = await db_client.post("/api/v1/lessons/next", headers=PLANNER)
    assert (again.status_code, again.json()) == (409, {"error": "ACTIVE_LESSON_EXISTS"})


async def test_next_skips_completed_countries_and_allows_failed(
    db_client: httpx.AsyncClient, session: AsyncSession
) -> None:
    ids = list((await session.scalars(select(Country.id))).all())
    done, failed, free = ids[0], ids[1], ids[2]
    session.add_all(
        [
            Lesson(country_id=done, status=LessonStatus.COMPLETED),
            Lesson(country_id=failed, status=LessonStatus.FAILED),
        ]
    )
    await session.commit()
    # Leave exactly two countries eligible: the failed one and a free one.
    session.add_all([Lesson(country_id=c, status=LessonStatus.COMPLETED) for c in ids[3:]])
    await session.commit()

    picked = set()
    for _ in range(2):
        body = (await db_client.post("/api/v1/lessons/next", headers=PLANNER)).json()
        picked.add(body["lesson"]["country"]["id"])
        await session.execute(
            update(Lesson).where(Lesson.id == body["lesson"]["id"]).values(status="COMPLETED")
        )
        await session.commit()
    assert picked == {str(failed), str(free)}
    assert str(done) not in picked


async def test_next_without_eligible_country_creates_nothing(
    db_client: httpx.AsyncClient, session: AsyncSession
) -> None:
    ids = (await session.scalars(select(Country.id))).all()
    session.add_all([Lesson(country_id=c, status=LessonStatus.COMPLETED) for c in ids])
    await session.commit()
    response = await db_client.post("/api/v1/lessons/next", headers=PLANNER)
    assert response.status_code == 200
    assert response.json() == {"lesson": None, "reason": "NO_ELIGIBLE_COUNTRY"}


async def test_complete_only_from_ready(
    db_client: httpx.AsyncClient, session: AsyncSession
) -> None:
    lesson = await _create(db_client)
    refused = await db_client.post(f"/api/v1/lessons/{lesson['id']}/complete")
    assert (refused.status_code, refused.json()) == (409, {"error": "INVALID_STATUS_TRANSITION"})

    await _set_status(session, lesson["id"], LessonStatus.READY)
    done = await db_client.post(f"/api/v1/lessons/{lesson['id']}/complete")
    assert done.status_code == 200
    assert done.json()["status"] == "COMPLETED"
    assert done.json()["completed_at"] is not None
    assert (await db_client.get("/api/v1/lessons/current")).status_code == 404
    assert (await db_client.post(f"/api/v1/lessons/{lesson['id']}/complete")).status_code == 409


async def test_history_is_newest_first_and_filterable(
    db_client: httpx.AsyncClient, session: AsyncSession
) -> None:
    first = await _create(db_client, 0)
    await _set_status(session, first["id"], LessonStatus.COMPLETED)
    second = await _create(db_client, 1)

    history = (await db_client.get("/api/v1/lessons")).json()
    assert [x["id"] for x in history] == [second["id"], first["id"]]
    completed = (await db_client.get("/api/v1/lessons", params={"status": "COMPLETED"})).json()
    assert [x["id"] for x in completed] == [first["id"]]
    assert (await db_client.get("/api/v1/lessons", params={"status": "BOGUS"})).status_code == 422


async def test_failed_lesson_stays_current_until_replaced(
    db_client: httpx.AsyncClient, session: AsyncSession
) -> None:
    failed = await _create(db_client, 0)
    await _set_status(session, failed["id"], LessonStatus.FAILED)
    assert (await db_client.get("/api/v1/lessons/current")).json()["id"] == failed["id"]

    newer = await _create(db_client, 1)  # a failed lesson does not block a new one
    assert (await db_client.get("/api/v1/lessons/current")).json()["id"] == newer["id"]

    await _set_status(session, newer["id"], LessonStatus.COMPLETED)
    assert (await db_client.get("/api/v1/lessons/current")).status_code == 404
