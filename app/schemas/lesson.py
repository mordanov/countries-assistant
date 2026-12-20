import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.country import CountryOut


class LessonCreate(BaseModel):
    country_id: uuid.UUID


class LessonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    country: CountryOut
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    archive_folder_id: str | None


class NextLessonOut(BaseModel):
    """`lesson` is null and `reason` is set when no country is eligible."""

    lesson: LessonOut | None
    reason: str | None = None
