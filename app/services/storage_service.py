"""Hetzner Object Storage through the S3 API. Only object keys are stored, never public URLs."""

import asyncio
import uuid
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from app.config import get_settings
from app.errors import AppError
from app.logging import get_logger
from app.models import ArtifactType

log = get_logger(__name__)

PDF_CONTENT_TYPE = "application/pdf"
URL_TTL_SECONDS = 900
S3_CONFIG = Config(signature_version="s3v4", retries={"max_attempts": 3, "mode": "standard"})
STORAGE_FAILED = "STORAGE_FAILED"


def object_key(lesson_id: uuid.UUID, artifact_type: ArtifactType) -> str:
    return f"lessons/{lesson_id}/{artifact_type.lower()}.pdf"


def pdf_filename(artifact_type: ArtifactType) -> str:
    return f"{artifact_type.lower()}.pdf"


class Storage:
    def __init__(self, client: Any, bucket: str) -> None:
        self._client = client
        self.bucket = bucket

    async def upload_pdf(self, key: str, data: bytes) -> None:
        def put() -> None:
            self._client.put_object(
                Bucket=self.bucket, Key=key, Body=data, ContentType=PDF_CONTENT_TYPE
            )

        try:
            await asyncio.to_thread(put)
        except Exception:  # boto3 raises many types; the cause is logged, never shown to users
            log.exception("s3 upload failed", extra={"key": key})
            raise AppError(STORAGE_FAILED, 502) from None
        log.info("s3 object uploaded", extra={"key": key, "size_bytes": len(data)})

    def presigned_url(self, key: str, filename: str) -> str:
        url: str = self._client.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentDisposition": f'attachment; filename="{filename}"',
                "ResponseContentType": PDF_CONTENT_TYPE,
            },
            ExpiresIn=URL_TTL_SECONDS,
        )
        return url


@lru_cache
def get_storage() -> Storage:
    s = get_settings()
    client = boto3.client(
        "s3",
        endpoint_url=s.s3_endpoint_url,
        region_name=s.s3_region,
        aws_access_key_id=s.s3_access_key_id.get_secret_value(),
        aws_secret_access_key=s.s3_secret_access_key.get_secret_value(),
        config=S3_CONFIG,
    )
    return Storage(client, s.s3_bucket)
