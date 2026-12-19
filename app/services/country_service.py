import uuid

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models import Country, Lesson, LessonStatus


async def list_countries(session: AsyncSession) -> list[Country]:
    return list((await session.scalars(select(Country).order_by(Country.name_ru))).all())


async def get_country(session: AsyncSession, country_id: uuid.UUID) -> Country:
    country = await session.get(Country, country_id)
    if country is None:
        raise AppError(ErrorCode.NOT_FOUND, 404)
    return country


async def available_countries(
    session: AsyncSession, *, offset: int, limit: int
) -> tuple[list[Country], int]:
    """Countries without a completed lesson, by Russian name, and their total count."""
    done = exists().where(Lesson.country_id == Country.id, Lesson.status == LessonStatus.COMPLETED)
    base = select(Country).where(~done)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = await session.scalars(base.order_by(Country.name_ru).offset(offset).limit(limit))
    return list(rows.all()), total or 0


async def search_countries(session: AsyncSession, text: str, limit: int = 8) -> list[Country]:
    rows = await session.scalars(
        select(Country)
        .where(
            Country.name_ru.icontains(text, autoescape=True)
            | Country.name_en.icontains(text, autoescape=True)
        )
        .order_by(Country.name_ru)
        .limit(limit)
    )
    return list(rows.all())
