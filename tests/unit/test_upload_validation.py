import pytest

from app.errors import AppError
from app.services.upload_service import (
    MAX_BYTES,
    normalize_filename,
    split_slides,
    validate_markdown,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("name", ["presentation.md", "Speech.MD", " speech.md "])
def test_known_filenames(name: str) -> None:
    assert normalize_filename(name) in {"presentation.md", "speech.md"}


@pytest.mark.parametrize("name", ["notes.md", "presentation.txt", "presentation.pdf", ""])
def test_unknown_filenames(name: str) -> None:
    with pytest.raises(AppError) as err:
        normalize_filename(name)
    assert err.value.code == "UNEXPECTED_FILENAME"


def test_valid_markdown_is_decoded_and_bom_removed() -> None:
    assert validate_markdown("\ufeff# Привет".encode()) == "# Привет"


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"\xff\xfe\x00bad", "FILE_NOT_UTF8"),
        (b"", "FILE_EMPTY"),
        (b"  \n\n", "FILE_EMPTY"),
        (b"---\n---\n", "FILE_EMPTY"),
        (b"text\x00more", "FILE_EMPTY"),
        (b"a" * (MAX_BYTES + 1), "FILE_TOO_LARGE"),
    ],
)
def test_invalid_markdown(data: bytes, code: str) -> None:
    with pytest.raises(AppError) as err:
        validate_markdown(data)
    assert err.value.code == code


def test_split_slides_drops_empty_slides() -> None:
    assert split_slides("# A\n\n---\n\n# B\n---\n\n---\n# C\n") == ["# A", "# B", "# C"]


def test_dashes_inside_a_line_are_not_separators() -> None:
    assert split_slides("a --- b\n---\nc") == ["a --- b", "c"]
