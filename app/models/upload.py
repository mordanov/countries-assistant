import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class LessonUpload(Base):
    """A received Markdown file, kept until the whole bundle is processed (survives restarts)."""

    __tablename__ = "lesson_uploads"
    __table_args__ = (UniqueConstraint("lesson_id", "filename"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    lesson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(50))  # presentation.md or speech.md
    content: Mapped[str] = mapped_column(Text)
    telegram_file_unique_id: Mapped[str | None] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
