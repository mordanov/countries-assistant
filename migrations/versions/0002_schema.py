"""countries, lessons, lesson_artifacts (replaces the template notes table).

Revision ID: 0002
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = "'CONTENT_PENDING', 'PROCESSING', 'READY', 'COMPLETED', 'FAILED'"
ACTIVE = "'CONTENT_PENDING', 'PROCESSING', 'READY'"


def _now() -> sa.sql.elements.TextClause:
    return sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "countries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("iso_code", sa.String(2), nullable=False, unique=True),
        sa.Column("name_ru", sa.String(200), nullable=False),
        sa.Column("name_en", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
    )
    op.create_table(
        "lessons",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("country_id", sa.Uuid(), sa.ForeignKey("countries.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.Column("archive_folder_id", sa.String(64)),
        sa.CheckConstraint(f"status IN ({STATUSES})", name="ck_lessons_status"),
    )
    op.create_index("ix_lessons_country_id", "lessons", ["country_id"])
    op.create_index(
        "uq_lessons_one_active",
        "lessons",
        [sa.text("(true)")],
        unique=True,
        postgresql_where=sa.text(f"status IN ({ACTIVE})"),
    )
    op.create_table(
        "lesson_artifacts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("lesson_id", sa.Uuid(), sa.ForeignKey("lessons.id"), nullable=False),
        sa.Column("artifact_type", sa.String(20), nullable=False),
        sa.Column("bucket", sa.String(100), nullable=False),
        sa.Column("object_key", sa.String(300), nullable=False),
        sa.Column("filename", sa.String(100), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_now(), nullable=False),
        sa.UniqueConstraint("lesson_id", "artifact_type"),
    )


def downgrade() -> None:
    op.drop_table("lesson_artifacts")
    op.drop_table("lessons")
    op.drop_table("countries")
