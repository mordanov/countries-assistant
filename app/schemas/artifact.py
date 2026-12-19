from datetime import datetime

from pydantic import BaseModel, ConfigDict


class ArtifactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    artifact_type: str
    filename: str
    content_type: str
    size_bytes: int
    created_at: datetime


class DownloadOut(BaseModel):
    url: str
    expires_in: int
