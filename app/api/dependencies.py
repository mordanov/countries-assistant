import secrets

from fastapi import Header

from app.config import get_settings
from app.errors import AppError


async def require_planner_key(x_api_key: str = Header(default="")) -> None:
    expected = get_settings().planner_api_key.get_secret_value()
    if not secrets.compare_digest(x_api_key.encode(), expected.encode()):
        raise AppError("UNAUTHORIZED", 401)
