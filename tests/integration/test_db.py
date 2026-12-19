import asyncio

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Country, Lesson, LessonStatus

pytestmark = pytest.mark.integration


async def test_models_match_migrations(migrated_db: str, alembic_cfg: Config) -> None:
    await asyncio.to_thread(command.check, alembic_cfg)  # model drift check (D-14)


async def test_catalogue_is_complete_and_unique(session: AsyncSession) -> None:
    total = await session.scalar(select(func.count()).select_from(Country))
    distinct = await session.scalar(select(func.count(func.distinct(Country.iso_code))))
    assert total == distinct == 249
    spain = await session.scalar(select(Country).where(Country.iso_code == "ES"))
    assert spain is not None
    assert (spain.name_ru, spain.name_en) == ("Испания", "Spain")


async def test_only_one_active_lesson(session: AsyncSession) -> None:
    a, b, c = (await session.scalars(select(Country.id).limit(3))).all()
    session.add(Lesson(country_id=a))
    await session.commit()
    session.add(Lesson(country_id=b))
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()
    # A finished lesson does not block a new one.
    first = (await session.scalars(select(Lesson))).one()
    first.status = LessonStatus.COMPLETED
    await session.commit()
    session.add(Lesson(country_id=c))
    await session.commit()
