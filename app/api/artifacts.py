import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import storage_dependency
from app.db import get_session
from app.models import ArtifactType
from app.schemas.artifact import ArtifactOut, DownloadOut
from app.services import artifact_service, lesson_service
from app.services.storage_service import URL_TTL_SECONDS, Storage

router = APIRouter(prefix="/api/v1/lessons/{lesson_id}/artifacts", tags=["artifacts"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("", response_model=list[ArtifactOut])
async def list_artifacts(lesson_id: uuid.UUID, session: Session) -> list[ArtifactOut]:
    await lesson_service.get_lesson(session, lesson_id)  # 404 for an unknown lesson
    artifacts = await artifact_service.list_artifacts(session, lesson_id)
    return [ArtifactOut.model_validate(a) for a in artifacts]


@router.get("/{artifact_type}/download", response_model=DownloadOut)
async def download_artifact(
    lesson_id: uuid.UUID,
    artifact_type: ArtifactType,
    session: Session,
    storage: Annotated[Storage, Depends(storage_dependency)],
) -> DownloadOut:
    url = await artifact_service.download_url(session, storage, lesson_id, artifact_type)
    return DownloadOut(url=url, expires_in=URL_TTL_SECONDS)
