import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError, ErrorCode
from app.models import Country


async def list_countries(session: AsyncSession) -> list[Country]:
    return list((await session.scalars(select(Country).order_by(Country.name_ru))).all())


async def get_country(session: AsyncSession, country_id: uuid.UUID) -> Country:
    country = await session.get(Country, country_id)
    if country is None:
        raise AppError(ErrorCode.NOT_FOUND, 404)
    return country
