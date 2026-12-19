import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.schemas.country import CountryOut
from app.services import country_service

router = APIRouter(prefix="/api/v1/countries", tags=["countries"])


@router.get("", response_model=list[CountryOut])
async def list_countries(session: AsyncSession = Depends(get_session)) -> list[CountryOut]:
    return [CountryOut.model_validate(c) for c in await country_service.list_countries(session)]


@router.get("/{country_id}", response_model=CountryOut)
async def get_country(
    country_id: uuid.UUID, session: AsyncSession = Depends(get_session)
) -> CountryOut:
    return CountryOut.model_validate(await country_service.get_country(session, country_id))
