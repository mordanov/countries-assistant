"""Real PostgreSQL only (D-12). Set TEST_DATABASE_URL to a database whose name ends with _test."""

import os
from collections.abc import AsyncIterator, Iterator

import httpx
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import get_session
from app.main import create_app
from app.models import Country, Lesson
from app.services import lesson_service

URL = os.environ.get("TEST_DATABASE_URL", "")


@pytest.fixture(scope="session")
def alembic_cfg() -> Config:
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", URL.replace("%", "%%"))
    return cfg


@pytest.fixture(scope="session")
def migrated_db(alembic_cfg: Config) -> Iterator[str]:
    if not URL.rsplit("/", 1)[-1].endswith("_test"):
        pytest.skip("TEST_DATABASE_URL is unset or its database name does not end with _test")
    command.upgrade(alembic_cfg, "head")
    yield URL
    command.downgrade(alembic_cfg, "base")


@pytest.fixture
async def session(migrated_db: str) -> AsyncIterator[AsyncSession]:
    engine = create_async_engine(migrated_db)
    async with async_sessionmaker(engine, expire_on_commit=False)() as s:
        yield s
        await s.rollback()
        # Keep the seeded countries; remove everything a test created.
        await s.execute(text("DELETE FROM lessons"))
        await s.commit()
    await engine.dispose()


@pytest.fixture
async def db_client(session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app()

    async def _session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = _session
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def lesson(session: AsyncSession) -> Lesson:
    country_id = await session.scalar(select(Country.id).order_by(Country.iso_code).limit(1))
    assert country_id is not None
    return await lesson_service.create_lesson(session, country_id)
