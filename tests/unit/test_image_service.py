import base64
from io import BytesIO

import httpx
import pytest
from PIL import Image

from app.services import image_service
from app.services.image_service import ImageLoader, ImageProblem

pytestmark = pytest.mark.unit


def _image(fmt: str = "PNG", size: tuple[int, int] = (64, 32)) -> bytes:
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, fmt)
    return out.getvalue()


def _loader(handler: httpx.MockTransport | None = None, **kw: object) -> ImageLoader:
    return ImageLoader(client=httpx.Client(transport=handler or httpx.MockTransport(_ok)))


def _ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=_image(), headers={"content-type": "image/png"})


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_service, "public_host", lambda host: host != "internal.test")


def _size(data_uri: str) -> tuple[int, int]:
    assert data_uri.startswith("data:image/jpeg;base64,")
    return Image.open(BytesIO(base64.b64decode(data_uri.split(",", 1)[1]))).size


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_supported_formats_become_jpeg_with_same_proportions(fmt: str) -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(
            200, content=_image(fmt), headers={"content-type": f"image/{fmt.lower()}"}
        )
    )
    result = _loader(transport).load("https://photos.test/a")
    assert isinstance(result, str)
    assert _size(result) == (64, 32)


def test_large_image_is_scaled_down_without_distortion() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(
            200, content=_image(size=(4000, 2000)), headers={"content-type": "image/png"}
        )
    )
    result = _loader(transport).load("https://photos.test/big")
    assert isinstance(result, str)
    assert _size(result) == (1920, 960)


def test_same_url_is_downloaded_once() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return _ok(request)

    loader = _loader(httpx.MockTransport(handler))
    assert loader.load("https://photos.test/a") == loader.load("https://photos.test/a")
    assert len(calls) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://photos.test/a.png",
        "https://internal.test/a.png",
        "https://photos.test:8443/a.png",
        "https://user:pw@photos.test/a.png",
        "file:///etc/passwd",
        "ftp://photos.test/a.png",
    ],
)
def test_unsafe_addresses_are_rejected_without_a_request(url: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("no request expected")

    result = _loader(httpx.MockTransport(handler)).load(url)
    assert isinstance(result, ImageProblem)


def test_real_private_addresses_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()  # use the real host check
    for url in ("https://127.0.0.1/a.png", "https://10.0.0.5/a.png", "https://localhost/a.png"):
        assert isinstance(_loader().load(url), ImageProblem)


def test_redirect_to_internal_host_is_rejected() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(302, headers={"location": "https://internal.test/x.png"})
    )
    result = _loader(transport).load("https://photos.test/a")
    assert isinstance(result, ImageProblem)
    assert "public" in result.reason


def test_redirect_to_public_host_is_followed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "photos.test":
            return httpx.Response(302, headers={"location": "https://cdn.test/a.png"})
        return _ok(request)

    assert isinstance(_loader(httpx.MockTransport(handler)).load("https://photos.test/a"), str)


@pytest.mark.parametrize(
    ("content", "ctype"),
    [
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"),
        (b"<html><script>alert(1)</script></html>", "text/html"),
        (b"not an image at all", "image/png"),  # right header, wrong bytes
        (_image("GIF"), "image/png"),  # right header, format not allowed
    ],
)
def test_bad_content_is_rejected(content: bytes, ctype: str) -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, content=content, headers={"content-type": ctype})
    )
    assert isinstance(_loader(transport).load("https://photos.test/a"), ImageProblem)


def test_download_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(image_service, "MAX_DOWNLOAD_BYTES", 100)
    result = _loader().load("https://photos.test/a")
    assert isinstance(result, ImageProblem)
    assert "large" in result.reason


def test_http_error_is_reported() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(404))
    result = _loader(transport).load("https://photos.test/a")
    assert isinstance(result, ImageProblem)
    assert "404" in result.reason


def test_network_error_is_reported() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    assert isinstance(
        _loader(httpx.MockTransport(handler)).load("https://photos.test/a"), ImageProblem
    )


def test_data_uri_is_cleaned_and_bad_one_rejected() -> None:
    good = "data:image/png;base64," + base64.b64encode(_image()).decode()
    assert isinstance(_loader().load(good), str)
    assert isinstance(_loader().load("data:image/svg+xml;base64,PHN2Zy8+"), ImageProblem)
    assert isinstance(_loader().load("data:image/png;base64,@@@"), ImageProblem)
