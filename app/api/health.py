"""Liveness has no dependencies. Readiness checks the database when it is enabled (D-22)."""

from fastapi import APIRouter, Response, status

router = APIRouter(tags=["health"])


async def dependencies_ok() -> bool:
    checks: list[bool] = []
    from app.db import ping

    checks.append(await ping())
    return all(checks)


@router.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/ready")
async def ready(response: Response) -> dict[str, str]:
    if not await dependencies_ok():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    return {"status": "ok"}


@router.get("/health")
async def health(response: Response) -> dict[str, str]:
    """Alias of /health/ready for the infra manifest health_path."""
    return await ready(response)
