"""Markdown to PDF with markdown-it-py (HTML) and WeasyPrint (layout, no browser).

Limits: raw HTML in the Markdown is ignored; only https and data: images load, from public hosts
only; a slide taller than its page continues on the next page.
"""

import asyncio
import ipaddress
import socket
from typing import Any
from urllib.parse import urlparse

from markdown_it import MarkdownIt
from weasyprint import CSS, HTML, URLFetcher

from app.errors import AppError
from app.logging import get_logger
from app.services.upload_service import split_slides

log = get_logger(__name__)

PDF_RENDER_FAILED = "PDF_RENDER_FAILED"
IMAGE_TIMEOUT_SECONDS = 10

_BASE_CSS = """
body { font-family: "DejaVu Sans", sans-serif; font-size: 12pt; line-height: 1.45; color: #222; }
h1, h2, h3 { line-height: 1.2; }
img { max-width: 100%; max-height: 60%; }
a { color: #1a5fb4; }
"""
_SPEECH_CSS = "@page { size: A4; margin: 20mm; }\nh1, h2, h3 { break-after: avoid; }"
_SLIDES_CSS = """
@page { size: A4 landscape; margin: 15mm; }
section.slide { break-after: page; break-inside: avoid; }
section.slide:last-child { break-after: auto; }
section.slide h1 { font-size: 30pt; } section.slide h2 { font-size: 24pt; }
section.slide { font-size: 16pt; }
"""

_md = MarkdownIt("commonmark", {"html": False})  # no raw HTML from user files


def _public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError:
        return False
    # shortcut: the name is resolved again when fetching (DNS rebinding); fine for a one-parent bot.
    return all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


class _ImageFetcher(URLFetcher):  # type: ignore[misc]
    """Only data: URIs and https images from public hosts. No redirects (they could lead inside).

    shortcut: no size limit on downloaded images, only the timeout; add one if images get large.
    """

    def __init__(self) -> None:
        super().__init__(
            timeout=IMAGE_TIMEOUT_SECONDS,
            allowed_protocols={"https", "data"},
            allow_redirects=False,
        )

    def fetch(self, url: str, headers: dict[str, str] | None = None) -> Any:
        if not url.startswith("data:"):
            host = urlparse(url).hostname
            if not host or not _public_host(host):
                log.warning("image skipped: host not allowed", extra={"host": host})
                raise ValueError("image host not allowed")
        return super().fetch(url, headers)


def _pdf(body_html: str, css: str) -> bytes:
    html = f"<!doctype html><html lang='ru'><meta charset='utf-8'><body>{body_html}</body></html>"
    try:
        data = HTML(string=html, url_fetcher=_ImageFetcher()).write_pdf(
            stylesheets=[CSS(string=_BASE_CSS + css)]
        )
    except Exception as exc:
        log.exception("pdf rendering failed")
        raise AppError(PDF_RENDER_FAILED, 422) from exc
    if not data:
        raise AppError(PDF_RENDER_FAILED, 422)
    return bytes(data)


def render_speech(markdown: str) -> bytes:
    return _pdf(_md.render(markdown), _SPEECH_CSS)


def render_presentation(markdown: str) -> bytes:
    slides = split_slides(markdown)
    if not slides:
        raise AppError(PDF_RENDER_FAILED, 422)
    body = "".join(f'<section class="slide">{_md.render(s)}</section>' for s in slides)
    return _pdf(body, _SLIDES_CSS)


async def render_pdfs(presentation_md: str, speech_md: str) -> tuple[bytes, bytes]:
    """Render both documents in worker threads (WeasyPrint blocks)."""
    presentation, speech = await asyncio.gather(
        asyncio.to_thread(render_presentation, presentation_md),
        asyncio.to_thread(render_speech, speech_md),
    )
    log.info(
        "pdf generated",
        extra={"presentation_bytes": len(presentation), "speech_bytes": len(speech)},
    )
    return presentation, speech
