"""Secure download of presentation images, before rendering.

Rules: https only, port 443, public hosts only (checked again on every redirect), timeouts, a size
limit, JPEG/PNG/WebP only (content type and real file format). Every image is decoded and
re-encoded as JPEG with Pillow, so the PDF never contains the untrusted original bytes.
Results (also failures) are cached for the life of one ImageLoader.
"""

import base64
import binascii
import ipaddress
import socket
import time
from dataclasses import dataclass
from io import BytesIO
from urllib.parse import urljoin, urlparse

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError

from app.logging import get_logger

log = get_logger(__name__)

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_DOWNLOAD_BYTES = 10_000_000
MAX_PIXELS = 40_000_000
MAX_SIDE = 1920  # enough for a 16:9 screen, keeps the PDF small
MAX_REDIRECTS = 3
MAX_RETRY_WAIT = 10  # seconds; one retry when a server says "slow down" (429/503)
TIMEOUT_SECONDS = 10
USER_AGENT = "countries-assistant-pdf/1.0"
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class ImageError(Exception):
    """The image cannot be used. The message is a short reason for the report."""


@dataclass(frozen=True)
class ImageProblem:
    url: str
    reason: str


def public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    # shortcut: the name is resolved again when connecting (DNS rebinding); fine for a one-parent
    # bot, upgrade by connecting to the checked IP address.
    return all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


def _check_url(url: str) -> None:
    parts = urlparse(url)
    if parts.scheme != "https":
        raise ImageError("only https addresses are allowed")
    if parts.username or parts.password or parts.port not in (None, 443):
        raise ImageError("address with credentials or a custom port")
    if not parts.hostname or not public_host(parts.hostname):
        raise ImageError("host is not a public server")


def _download(client: httpx.Client, url: str) -> bytes:
    retried = False
    for _ in range(MAX_REDIRECTS + 2):
        _check_url(url)
        with client.stream("GET", url, headers={"Accept": ", ".join(ALLOWED_TYPES)}) as resp:
            wait = resp.headers.get("retry-after", "")
            if resp.status_code in (429, 503) and not retried and wait.isdigit():
                if int(wait) > MAX_RETRY_WAIT:
                    raise ImageError(f"server answered {resp.status_code}, retry in {wait}s")
                retried = True
                time.sleep(int(wait))
                continue
            if resp.is_redirect:
                location = resp.headers.get("location")
                if not location:
                    raise ImageError("redirect without a location")
                url = urljoin(url, location)
                continue
            if resp.status_code != 200:
                raise ImageError(f"server answered {resp.status_code}")
            kind = resp.headers.get("content-type", "").split(";")[0].strip().lower()
            if kind not in ALLOWED_TYPES:
                raise ImageError(f"content type {kind or 'unknown'} is not allowed")
            if int(resp.headers.get("content-length") or 0) > MAX_DOWNLOAD_BYTES:
                raise ImageError("file is too large")
            body = bytearray()
            for chunk in resp.iter_bytes():
                body += chunk
                if len(body) > MAX_DOWNLOAD_BYTES:
                    raise ImageError("file is too large")
            return bytes(body)
    raise ImageError("too many redirects")


def _from_data_uri(uri: str) -> bytes:
    head, _, payload = uri.partition(",")
    meta = head[5:].split(";")
    if meta[0].lower() not in ALLOWED_TYPES or "base64" not in meta[1:]:
        raise ImageError("data address must be a base64 JPEG, PNG or WebP")
    try:
        data = base64.b64decode(payload, validate=True)
    except binascii.Error:
        raise ImageError("data address is not valid base64") from None
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise ImageError("file is too large")
    return data


def _to_jpeg_data_uri(data: bytes) -> str:
    try:
        with Image.open(BytesIO(data)) as source:
            if source.format not in ALLOWED_FORMATS:
                raise ImageError(f"format {source.format} is not allowed")
            source.load()
            img: Image.Image = ImageOps.exif_transpose(source)
        if img.mode in ("RGBA", "LA", "P"):
            rgba = img.convert("RGBA")
            img = Image.new("RGB", rgba.size, "white")
            img.paste(rgba, mask=rgba.getchannel("A"))
        else:
            img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        out = BytesIO()
        img.save(out, "JPEG", quality=85)
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError):
        raise ImageError("file is not a readable image") from None
    return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()


class ImageLoader:
    """Download and clean images; one instance per rendering run (it is the cache)."""

    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=TIMEOUT_SECONDS, follow_redirects=False, headers={"User-Agent": USER_AGENT}
        )
        self._cache: dict[str, str | ImageProblem] = {}

    def load(self, url: str) -> str | ImageProblem:
        """Return a JPEG data URI, or the reason the image is unavailable."""
        if url not in self._cache:
            self._cache[url] = self._load(url)
        return self._cache[url]

    def _load(self, url: str) -> str | ImageProblem:
        try:
            data = _from_data_uri(url) if url.startswith("data:") else _download(self._client, url)
            return _to_jpeg_data_uri(data)
        except ImageError as exc:
            reason = str(exc)
        except httpx.HTTPError as exc:
            reason = f"download failed ({type(exc).__name__})"
        log.warning("image unavailable", extra={"url": url[:200], "reason": reason})
        return ImageProblem(url=url[:200], reason=reason)

    def close(self) -> None:
        self._client.close()
