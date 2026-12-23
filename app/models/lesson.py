import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.country import Country


class LessonStatus(StrEnum):
    CONTENT_PENDING = "CONTENT_PENDING"  # waiting for the Markdown files
    PROCESSING = "PROCESSING"  # files received, documents are being generated
    READY = "READY"  # both PDF documents are stored in the archive
    COMPLETED = "COMPLETED"  # the parent finished the lesson
    FAILED = "FAILED"  # processing failed; sending the files again retries


# A lesson in one of these statuses is "active". Only one may exist at a time.
ACTIVE_STATUSES = (LessonStatus.CONTENT_PENDING, LessonStatus.PROCESSING, LessonStatus.READY)


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(str(v)) for v in values)})"


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        CheckConstraint(_in_list("status", tuple(LessonStatus)), name="ck_lessons_status"),
        # D-lesson: at most one active lesson overall (the bot's "current lesson").
        # The constant expression makes every active row collide with every other.
        Index(
            "uq_lessons_one_active",
            text("(true)"),
            unique=True,
            postgresql_where=text(_in_list("status", ACTIVE_STATUSES)),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    country_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("countries.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default=LessonStatus.CONTENT_PENDING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archive_folder_id: Mapped[str | None] = mapped_column(String(64))

    country: Mapped[Country] = relationship(lazy="joined")
