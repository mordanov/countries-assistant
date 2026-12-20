from io import BytesIO

import pytest
from pypdf import PdfReader

from app.errors import AppError
from app.services.pdf_service import render_presentation, render_speech

pytestmark = pytest.mark.unit


def _reader(data: bytes) -> PdfReader:
    return PdfReader(BytesIO(data))


def test_each_slide_is_one_page_with_cyrillic_text() -> None:
    reader = _reader(
        render_presentation("# Испания\n\n- Мадрид\n\n---\n# Еда\n\n**Паэлья**\n\n---\n# Конец")
    )
    assert len(reader.pages) == 3
    assert "Испания" in reader.pages[0].extract_text()
    assert "Паэлья" in reader.pages[1].extract_text()


def test_speech_flows_over_several_pages() -> None:
    text = "# Рассказ\n\n" + "\n\n".join(f"Абзац номер {i}. " + "слово " * 80 for i in range(30))
    reader = _reader(render_speech(text))
    assert len(reader.pages) > 1
    assert "Рассказ" in reader.pages[0].extract_text()


def test_links_are_kept() -> None:
    reader = _reader(render_speech("[Карта](https://example.com/map)"))
    annotations = reader.pages[0].get("/Annots")
    assert annotations is not None
    assert "https://example.com/map" in str(annotations[0].get_object())


def test_raw_html_is_not_rendered() -> None:
    reader = _reader(render_speech("Текст <script>alert(1)</script> конец"))
    assert "<script>" in reader.pages[0].extract_text()  # shown as text, never executed


def test_blocked_images_do_not_break_the_document() -> None:
    markdown = "![a](http://example.com/a.png)\n\n![b](https://127.0.0.1/b.png)\n\nПодпись"
    assert "Подпись" in _reader(render_speech(markdown)).pages[0].extract_text()


def test_data_uri_image_is_embedded() -> None:
    pixel = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )
    reader = _reader(render_speech(f"![pixel]({pixel})"))
    assert "/XObject" in reader.pages[0]["/Resources"]  # type: ignore[operator]


def test_presentation_without_slides_fails_clearly() -> None:
    with pytest.raises(AppError) as err:
        render_presentation("---\n---")
    assert err.value.code == "PDF_RENDER_FAILED"
