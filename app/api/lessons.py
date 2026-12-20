import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import require_planner_key
from app.db import get_session
from app.errors import AppError
from app.models import LessonStatus
from app.schemas.lesson import LessonCreate, LessonOut, NextLessonOut
from app.services import lesson_service

router = APIRouter(prefix="/api/v1/lessons", tags=["lessons"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.post("", response_model=LessonOut, status_code=201)
async def create_lesson(body: LessonCreate, session: Session) -> LessonOut:
    lesson = await lesson_service.create_lesson(session, body.country_id)
    return LessonOut.model_validate(lesson)


@router.post("/next", response_model=NextLessonOut, dependencies=[Depends(require_planner_key)])
async def create_next_lesson(session: Session) -> NextLessonOut:
    lesson = await lesson_service.create_next_lesson(session)
    if lesson is None:
        return NextLessonOut(lesson=None, reason=lesson_service.NO_ELIGIBLE_COUNTRY)
    return NextLessonOut(lesson=LessonOut.model_validate(lesson))


@router.get("", response_model=list[LessonOut])
async def list_lessons(
    session: Session,
    status: LessonStatus | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[LessonOut]:
    lessons = await lesson_service.list_lessons(session, status=status, limit=limit, offset=offset)
    return [LessonOut.model_validate(x) for x in lessons]


@router.get("/current", response_model=LessonOut)
async def current_lesson(session: Session) -> LessonOut:
    lesson = await lesson_service.get_current_lesson(session)
    if lesson is None:
        raise AppError(lesson_service.NO_ACTIVE_LESSON, 404)
    return LessonOut.model_validate(lesson)


@router.get("/{lesson_id}", response_model=LessonOut)
async def get_lesson(lesson_id: uuid.UUID, session: Session) -> LessonOut:
    return LessonOut.model_validate(await lesson_service.get_lesson(session, lesson_id))


@router.post("/{lesson_id}/complete", response_model=LessonOut)
async def complete_lesson(lesson_id: uuid.UUID, session: Session) -> LessonOut:
    return LessonOut.model_validate(await lesson_service.complete_lesson(session, lesson_id))
