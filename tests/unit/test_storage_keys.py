import uuid

import pytest

from app.models import ArtifactType
from app.services.storage_service import object_key, pdf_filename

pytestmark = pytest.mark.unit


def test_object_keys() -> None:
    lesson_id = uuid.UUID("12345678-1234-5678-1234-567812345678")
    assert (
        object_key(lesson_id, ArtifactType.PRESENTATION) == f"lessons/{lesson_id}/presentation.pdf"
    )
    assert object_key(lesson_id, ArtifactType.SPEECH) == f"lessons/{lesson_id}/speech.pdf"
    assert pdf_filename(ArtifactType.SPEECH) == "speech.pdf"
