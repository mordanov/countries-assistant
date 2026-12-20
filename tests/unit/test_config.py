import pytest
from pydantic import ValidationError

from app.config import Settings

pytestmark = pytest.mark.unit


def test_secret_key_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_production_rejects_weak_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "change-me")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_production_accepts_strong_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "k9Zq" * 10)
    assert Settings(_env_file=None).environment == "production"


def test_archive_key_is_required_unless_archive_is_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("ARCHIVE_BUNDLE_API_KEY")
    with pytest.raises(ValidationError, match="ARCHIVE_BUNDLE_API_KEY"):
        Settings(_env_file=None)
    monkeypatch.setenv("ARCHIVE_ENABLED", "false")
    assert Settings(_env_file=None).archive_bundle_api_key is None


def test_s3_settings_are_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("S3_BUCKET")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
