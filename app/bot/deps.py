from dataclasses import dataclass

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.services.storage_service import Storage


@dataclass
class Deps:
    """Everything handlers need, kept in `application.bot_data["deps"]` (swapped in tests)."""

    sessionmaker: async_sessionmaker[AsyncSession]
    settings: Settings
    storage: Storage
    archive_client: httpx.AsyncClient | None = None
