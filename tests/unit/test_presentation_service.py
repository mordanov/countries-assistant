import base64
import re
from io import BytesIO
from pathlib import Path

import httpx
import pytest
from PIL import Image
from pypdf import PageObject, PdfReader

from app.errors import AppError
from app.services import image_service
from app.services.image_service import ImageLoader
from app.services.presentation_service import _choose_layout, _parse, render_presentation

pytestmark = pytest.mark.unit

SAMPLE = Path(__file__).parent.parent / "fixtures" / "sample_presentation.md"


def _photo(name: str) -> bytes:
    out = BytesIO()
    # a different colour per name: identical images would share one PDF object
    Image.new("RGB", (1600, 900), (hash(name) % 256, 90, 160)).save(out, "JPEG")
    return out.getvalue()


def _loader() -> ImageLoader:
    def handler(request: httpx.Request) -> httpx.Response:
        name = request.url.path.rsplit("/", 1)[-1]
        if name == "missing.jpg":
            return httpx.Response(404)
        return httpx.Response(200, content=_photo(name), headers={"content-type": "image/jpeg"})

    return ImageLoader(client=httpx.Client(transport=httpx.MockTransport(handler)))


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_service, "public_host", lambda host: True)


def _drawn_images(page: PageObject) -> int:
    """Images painted on this page (the resource list is shared by all pages)."""
    contents = page.get_contents()
    assert contents is not None
    return len(re.findall(rb"/i[0-9a-f]+\s+Do", contents.get_data()))


def _deck(*slides: str) -> str:
    return "\n---\n".join(slides)


def _img(name: str) -> str:
    return f"![{name} caption](https://photos.test/{name})"


def test_each_slide_is_one_16_9_page_with_cyrillic_text_and_embedded_font() -> None:
    result = render_presentation(
        _deck("# Испания\n\n- Мадрид", "# Еда\n\n**Паэлья**", "# Конец"), _loader()
    )
    reader = PdfReader(BytesIO(result.pdf))
    assert len(reader.pages) == 3
    box = reader.pages[0].mediabox
    assert round(box.width / box.height, 3) == round(16 / 9, 3)
    assert "Испания" in reader.pages[0].extract_text()
    fonts = reader.pages[0]["/Resources"]["/Font"]  # type: ignore[index]
    assert all("Nunito" in str(f.get_object()["/BaseFont"]) for f in fonts.values())


def test_sample_deck_has_every_picture_on_its_page() -> None:
    markdown = SAMPLE.read_text()
    urls = sorted(
        {m.split("](")[1].rstrip(")") for m in markdown.splitlines() if m.startswith("![")}
    )
    for n, url in enumerate(urls):
        markdown = markdown.replace(url, f"https://photos.test/{n}.jpg")
    result = render_presentation(markdown, _loader())
    reader = PdfReader(BytesIO(result.pdf))
    counts = [_drawn_images(p) for p in reader.pages]
    assert result.problems == []
    assert counts == [1, 1, 1, 2, 1, 1]


def test_missing_image_is_reported_and_slide_still_renders() -> None:
    result = render_presentation(
        _deck(_img("paella") + "\n" + _img("missing.jpg") + "\n\n# Еда\n\nВкусно"), _loader()
    )
    reader = PdfReader(BytesIO(result.pdf))
    assert [p.url for p in result.problems] == ["https://photos.test/missing.jpg"]
    assert _drawn_images(reader.pages[0]) == 1
    assert "missing" not in reader.pages[0].extract_text()  # no text placeholder


def test_slide_without_any_image_is_a_text_slide() -> None:
    result = render_presentation(_deck("<!-- layout: gallery -->\n# Факты\n\nКороткий текст"))
    reader = PdfReader(BytesIO(result.pdf))
    assert "Факты" in reader.pages[0].extract_text()
    assert _drawn_images(reader.pages[0]) == 0


def test_long_text_never_adds_pages() -> None:
    long = "# Много\n\n" + "\n\n".join("слово " * 40 for _ in range(30))
    reader = PdfReader(BytesIO(render_presentation(_deck(long, "# Две")).pdf))
    assert len(reader.pages) == 2


def test_raw_html_and_script_are_not_rendered() -> None:
    reader = PdfReader(BytesIO(render_presentation("# Тест\n\n<script>alert(1)</script>").pdf))
    assert "<script>" in reader.pages[0].extract_text()  # shown as text, never executed


def test_explicit_layout_and_guesses() -> None:
    directive, title, body, pics, _ = _parse(
        "<!-- layout: Food -->\n# Т\n\n![a](https://x/y)\n\nтекст"
    )
    assert (directive, title, [p.caption for p in pics]) == ("food", "Т", ["a"])
    assert "<img" not in body
    assert "текст" in body
    two = pics * 2
    assert _choose_layout("map", "", [], False, False) == "map"
    assert _choose_layout("", "Привет", two, True, False) == "hero"
    assert _choose_layout("", "Пока", two, False, True) == "closing"
    assert _choose_layout("", "Карта мира", pics, False, False) == "map"
    assert _choose_layout("", "Национальная еда", two, False, False) == "food"
    assert _choose_layout("", "Города", two, False, False) == "gallery"
    assert _choose_layout("", "Город", pics, False, False) == "image-text"
    assert _choose_layout("nonsense", "Город", pics, False, False) == "image-text"


def test_data_uri_image_is_embedded() -> None:
    uri = "data:image/png;base64," + base64.b64encode(_photo("lynx")).decode()
    reader = PdfReader(BytesIO(render_presentation(f"# Рысь\n\n![рысь]({uri})").pdf))
    assert _drawn_images(reader.pages[0]) == 1


def test_presentation_without_slides_fails_clearly() -> None:
    with pytest.raises(AppError) as err:
        render_presentation("---\n---")
    assert err.value.code == "PDF_RENDER_FAILED"
