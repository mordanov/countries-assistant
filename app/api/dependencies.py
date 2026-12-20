import secrets

from fastapi import Header

from app.config import get_settings
from app.errors import AppError
from app.services.storage_service import Storage, get_storage


async def require_planner_key(x_api_key: str = Header(default="")) -> None:
    expected = get_settings().planner_api_key.get_secret_value()
    if not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise AppError("UNAUTHORIZED", 401)


def storage_dependency() -> Storage:
    return get_storage()
