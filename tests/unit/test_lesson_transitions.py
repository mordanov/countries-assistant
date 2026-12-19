import pytest

from app.models import LessonStatus
from app.services.lesson_service import TRANSITIONS, can_transition

pytestmark = pytest.mark.unit

S = LessonStatus


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (S.CONTENT_PENDING, S.PROCESSING),
        (S.PROCESSING, S.READY),
        (S.PROCESSING, S.FAILED),
        (S.FAILED, S.PROCESSING),
        (S.READY, S.COMPLETED),
    ],
)
def test_allowed(old: S, new: S) -> None:
    assert can_transition(old, new)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (S.CONTENT_PENDING, S.READY),
        (S.CONTENT_PENDING, S.COMPLETED),
        (S.PROCESSING, S.COMPLETED),
        (S.FAILED, S.READY),
        (S.READY, S.PROCESSING),
        (S.COMPLETED, S.PROCESSING),
        (S.COMPLETED, S.COMPLETED),
    ],
)
def test_refused(old: S, new: S) -> None:
    assert not can_transition(old, new)


def test_every_status_has_an_entry() -> None:
    assert set(TRANSITIONS) == set(S)
