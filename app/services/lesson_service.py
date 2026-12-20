"""Lesson rules. One active lesson at a time; statuses move only along TRANSITIONS."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import AppError
from app.logging import get_logger
from app.models import ACTIVE_STATUSES, Country, Lesson, LessonStatus

log = get_logger(__name__)

S = LessonStatus
TRANSITIONS: dict[str, frozenset[str]] = {
    S.CONTENT_PENDING: frozenset({S.PROCESSING}),
    S.PROCESSING: frozenset({S.READY, S.FAILED}),
    S.READY: frozenset({S.COMPLETED}),
    S.FAILED: frozenset({S.PROCESSING}),  # sending the files again retries
    S.COMPLETED: frozenset(),
}

ACTIVE_LESSON_EXISTS = "ACTIVE_LESSON_EXISTS"
INVALID_STATUS_TRANSITION = "INVALID_STATUS_TRANSITION"
NO_ACTIVE_LESSON = "NO_ACTIVE_LESSON"
NO_ELIGIBLE_COUNTRY = "NO_ELIGIBLE_COUNTRY"


def can_transition(old: str, new: str) -> bool:
    return new in TRANSITIONS.get(old, frozenset())


async def change_status(session: AsyncSession, lesson: Lesson, new: LessonStatus) -> None:
    """Move a lesson to `new`, or raise. The caller commits."""
    old = lesson.status
    if not can_transition(old, new):
        raise AppError(INVALID_STATUS_TRANSITION, 409)
    lesson.status = new
    if new is S.COMPLETED:
        lesson.completed_at = datetime.now(UTC)
    await session.flush()
    log.info("lesson status changed", extra={"lesson_id": str(lesson.id), "from": old, "to": new})


async def _insert(session: AsyncSession, country_id: uuid.UUID) -> Lesson:
    lesson = Lesson(country_id=country_id)
    session.add(lesson)
    try:
        await session.commit()
    except IntegrityError:  # uq_lessons_one_active: also covers two concurrent requests
        await session.rollback()
        raise AppError(ACTIVE_LESSON_EXISTS, 409) from None
    await session.refresh(lesson)
    log.info("lesson created", extra={"lesson_id": str(lesson.id), "country_id": str(country_id)})
    return lesson


async def create_lesson(session: AsyncSession, country_id: uuid.UUID) -> Lesson:
    if await session.get(Country, country_id) is None:
        raise AppError("COUNTRY_NOT_FOUND", 404)
    return await _insert(session, country_id)


async def create_next_lesson(session: AsyncSession) -> Lesson | None:
    """Pick a random country without a completed lesson. None when all are done."""
    if await get_active_lesson(session) is not None:
        raise AppError(ACTIVE_LESSON_EXISTS, 409)
    done = exists().where(Lesson.country_id == Country.id, Lesson.status == S.COMPLETED)
    country_id = await session.scalar(
        select(Country.id).where(~done).order_by(func.random()).limit(1)
    )
    if country_id is None:
        log.info("no eligible country")
        return None
    log.info("country selected", extra={"country_id": str(country_id)})
    return await _insert(session, country_id)


async def get_active_lesson(session: AsyncSession) -> Lesson | None:
    """The lesson that blocks creating a new one."""
    return await session.scalar(select(Lesson).where(Lesson.status.in_(ACTIVE_STATUSES)))


async def get_current_lesson(session: AsyncSession) -> Lesson | None:
    """The lesson being worked on: the newest lesson, unless it is completed.

    A FAILED lesson stays current until a newer lesson replaces it, so that sending
    the files again (or pressing retry) works.
    """
    newest = await session.scalar(select(Lesson).order_by(Lesson.created_at.desc()).limit(1))
    return newest if newest is not None and newest.status != S.COMPLETED else None


async def get_lesson(session: AsyncSession, lesson_id: uuid.UUID) -> Lesson:
    lesson = await session.get(Lesson, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", 404)
    return lesson


async def list_lessons(
    session: AsyncSession, *, status: str | None, limit: int, offset: int
) -> list[Lesson]:
    query = select(Lesson).order_by(Lesson.created_at.desc()).limit(limit).offset(offset)
    if status is not None:
        query = query.where(Lesson.status == status)
    return list((await session.scalars(query)).all())


async def complete_lesson(session: AsyncSession, lesson_id: uuid.UUID) -> Lesson:
    lesson = await get_lesson(session, lesson_id)
    await change_status(session, lesson, S.COMPLETED)
    await session.commit()
    await session.refresh(lesson)  # updated_at is set by the database
    return lesson
