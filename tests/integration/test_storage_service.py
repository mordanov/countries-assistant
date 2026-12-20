import pytest

from app.errors import AppError
from app.services.storage_service import Storage

pytestmark = pytest.mark.integration


async def test_upload_and_presign(storage: Storage) -> None:
    await storage.upload_pdf("lessons/x/speech.pdf", b"%PDF-data")
    head = storage._client.head_object(Bucket="test-bucket", Key="lessons/x/speech.pdf")
    assert head["ContentType"] == "application/pdf"
    assert head["ContentLength"] == 9
    url = storage.presigned_url("lessons/x/speech.pdf", "speech.pdf")
    assert "lessons/x/speech.pdf" in url
    assert "X-Amz-Expires=900" in url
    assert "X-Amz-Signature" in url


async def test_upload_failure_is_reported_with_a_stable_code(storage: Storage) -> None:
    broken = Storage(storage._client, "no-such-bucket")
    with pytest.raises(AppError) as err:
        await broken.upload_pdf("k", b"x")
    assert err.value.code == "STORAGE_FAILED"
