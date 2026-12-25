"""Speech Markdown to PDF with markdown-it-py (HTML) and WeasyPrint (layout, no browser).

Limits: raw HTML in the Markdown is ignored; only https and data: images load, from public hosts
only. The slide PDF is built in presentation_service.
"""

import asyncio
from typing import Any
from urllib.parse import urlparse

from markdown_it import MarkdownIt
from weasyprint import CSS, HTML, URLFetcher

from app.errors import AppError
from app.logging import get_logger
from app.services.image_service import ImageProblem, public_host
from app.services.presentation_service import render_presentation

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

_md = MarkdownIt("commonmark", {"html": False})  # no raw HTML from user files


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
            if not host or not public_host(host):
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


async def render_pdfs(
    presentation_md: str, speech_md: str
) -> tuple[bytes, bytes, list[ImageProblem]]:
    """Render both documents in worker threads (WeasyPrint blocks)."""
    presentation, speech = await asyncio.gather(
        asyncio.to_thread(render_presentation, presentation_md),
        asyncio.to_thread(render_speech, speech_md),
    )
    log.info(
        "pdf generated",
        extra={
            "presentation_bytes": len(presentation.pdf),
            "speech_bytes": len(speech),
            "missing_images": len(presentation.problems),
        },
    )
    return presentation.pdf, speech, presentation.problems
