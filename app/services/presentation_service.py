"""presentation.md to a 16:9 slide PDF: one slide per page, photographs first.

A slide may start with `<!-- layout: hero|map|image-text|gallery|food|closing -->`. Without it the
layout is guessed from the position, the title and the number of images. Images are downloaded
and cleaned before rendering (see image_service); an image that cannot be loaded is left out of
the slide and listed in the result, never replaced by text.
"""

import html
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from markdown_it import MarkdownIt
from markdown_it.token import Token
from weasyprint import CSS, HTML, URLFetcher
from weasyprint.text.fonts import FontConfiguration

from app.errors import AppError
from app.logging import get_logger
from app.services.image_service import ImageLoader, ImageProblem
from app.services.upload_service import split_slides

log = get_logger(__name__)

PDF_RENDER_FAILED = "PDF_RENDER_FAILED"
FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"
LAYOUTS = ("hero", "map", "image-text", "gallery", "food", "closing")
MAX_IMAGES = 6
LAYOUT_RE = re.compile(r"<!--\s*layout:\s*([\w-]+)\s*-->", re.IGNORECASE)
MAP_WORDS = re.compile(r"карт|map", re.IGNORECASE)
FOOD_WORDS = re.compile(r"еда|еды|кухн|блюд|food|cuisine|dish", re.IGNORECASE)

# (background, accent, dark text) - slides cycle through these so the deck is colourful.
PALETTES = [
    ("#FFF3B0", "#FF6B6B", "#3D2C8D"),
    ("#D6F5E3", "#2BB673", "#14532D"),
    ("#DDEBFF", "#3B82F6", "#1E3A8A"),
    ("#FFE0E9", "#EC4899", "#831843"),
    ("#E9DDFF", "#8B5CF6", "#3B0764"),
]
FOOD_PALETTE = ("#FFE3C2", "#FF8A00", "#7C2D12")

_md = MarkdownIt("commonmark", {"html": False})  # no raw HTML from user files


@dataclass(frozen=True)
class Picture:
    url: str
    caption: str


@dataclass(frozen=True)
class Slide:
    layout: str
    title: str
    body_html: str
    body_len: int
    pictures: list[Picture]


@dataclass(frozen=True)
class Presentation:
    pdf: bytes
    problems: list[ImageProblem]


def _parse(text: str) -> tuple[str, str, str, list[Picture], int]:
    """Return directive, title, body HTML, pictures, body text length."""
    found = LAYOUT_RE.search(text)
    directive = found.group(1).lower() if found else ""
    tokens = _md.parse(LAYOUT_RE.sub("", text))
    pictures: list[Picture] = []
    title = ""
    kept: list[Token] = []
    i = 0
    while i < len(tokens):
        tok = tokens[i]
        if tok.type == "heading_open" and not title and tok.tag in ("h1", "h2"):
            title = tokens[i + 1].content
            i += 3
            continue
        if tok.type == "inline" and tok.children:
            for child in tok.children:
                if child.type == "image":
                    alt = child.content or str(child.attrGet("title") or "")
                    pictures.append(Picture(str(child.attrGet("src") or ""), alt))
            tok.children = [c for c in tok.children if c.type != "image"]
            only_blank = all(
                c.type in ("softbreak", "hardbreak") or (c.type == "text" and not c.content.strip())
                for c in tok.children
            )
            if only_blank and kept and kept[-1].type == "paragraph_open":
                kept.pop()  # a paragraph that only held images
                i += 2  # skip its inline and paragraph_close
                continue
        kept.append(tok)
        i += 1
    body = _md.renderer.render(kept, _md.options, {})
    return directive, title, body, pictures, len(re.sub(r"<[^>]+>", "", body).strip())


def _choose_layout(
    directive: str, title: str, pictures: list[Picture], first: bool, last: bool
) -> str:
    if directive in LAYOUTS:
        return directive
    if directive:
        log.warning("unknown slide layout", extra={"layout": directive})
    if first and pictures:
        return "hero"
    if last and pictures:
        return "closing"
    if MAP_WORDS.search(title) or any(MAP_WORDS.search(p.caption) for p in pictures[:1]):
        return "map"
    if FOOD_WORDS.search(title):
        return "food"
    return "gallery" if len(pictures) > 1 else "image-text"


def _slides(markdown: str) -> list[Slide]:
    raw = split_slides(markdown)
    slides = []
    for n, text in enumerate(raw):
        directive, title, body, pictures, length = _parse(text)
        layout = _choose_layout(directive, title, pictures, n == 0, n == len(raw) - 1)
        slides.append(Slide(layout, title, body, length, pictures[:MAX_IMAGES]))
    return slides


def _img(src: str, fit: str, style: str) -> str:
    return f'<img src="{src}" style="object-fit:{fit};{style}" alt="">'


def _text_size(slide: Slide) -> str:
    return "t-s" if slide.body_len > 260 else ("t-m" if slide.body_len > 140 else "t-l")


def _grid(slide: Slide, images: list[tuple[str, str]], food: bool) -> str:
    n = len(images)
    cols = n if n <= 3 else (2 if n == 4 else 3)
    rows = math.ceil(n / cols)
    w = (1200 - (cols - 1) * 24) // cols
    h = (520 - (rows - 1) * 24) // rows
    figures = []
    for k, (src, caption) in enumerate(images):
        tilt = f"transform:rotate({1.2 if k % 2 else -1.2}deg);" if food and n <= 3 else ""
        figures.append(
            f'<figure style="width:{w}px;height:{h}px;{tilt}">'
            f"{_img(src, 'cover', f'width:{w}px;height:{h - 60}px')}"
            f"<figcaption>{html.escape(caption)}</figcaption></figure>"
        )
    body = f'<div class="sub {_text_size(slide)}">{slide.body_html}</div>' if slide.body_len else ""
    return (
        f'<div class="head"><h2>{html.escape(slide.title)}</h2>{body}</div>'
        f'<div class="grid">{"".join(figures)}</div>'
    )


def _slide_html(slide: Slide, index: int, images: list[tuple[str, str]]) -> str:
    layout = slide.layout
    bg, accent, dark = FOOD_PALETTE if layout == "food" else PALETTES[index % len(PALETTES)]
    title = html.escape(slide.title)
    text = f'<div class="body {_text_size(slide)}">{slide.body_html}</div>'
    if layout in ("hero", "closing"):
        photo = _img(images[0][0], "cover", "width:1280px;height:720px") if images else ""
        inner = (
            f'<div class="photo">{photo}</div><div class="shade"></div>'
            f'<div class="over"><h1>{title}</h1>{text}</div>'
        )
    elif layout == "map" and images:
        inner = (
            f'<div class="frame">{_img(images[0][0], "contain", "width:790px;height:630px")}</div>'
            f'<div class="side"><h2>{title}</h2>{text}</div>'
        )
    elif layout == "image-text" and images:
        inner = (
            '<div class="photo half">'
            f"{_img(images[0][0], 'cover', 'width:780px;height:720px')}</div>"
            f'<div class="side wide"><div class="dot"></div><h2>{title}</h2>{text}</div>'
        )
    elif layout in ("gallery", "food") and images:
        inner = _grid(slide, images, layout == "food")
    else:  # no usable photo: a colourful text slide
        inner = f'<div class="plain"><h2>{title}</h2>{text}</div>'
    style = f"--bg:{bg};--accent:{accent};--dark:{dark}"
    return f'<section class="slide {layout}" style="{style}">{inner}</section>'


_CSS = """
@font-face { font-family: Nunito; src: url("file://%FONT%"); font-weight: 200 1000; }
@page { size: 1280px 720px; margin: 0; }
html, body { margin: 0; padding: 0; }
body { font-family: Nunito, "DejaVu Sans", sans-serif; color: var(--dark); }
.slide { position: relative; width: 1280px; height: 720px; overflow: hidden;
  break-after: page; break-inside: avoid; background: var(--bg); }
.slide:last-child { break-after: auto; }
h1, h2 { margin: 0; line-height: 1.1; font-weight: 900; }
p { margin: 0 0 12px; } ul, ol { margin: 0; padding-left: 30px; } li { margin-bottom: 8px; }
.t-l { font-size: 32px; } .t-m { font-size: 28px; } .t-s { font-size: 23px; }
img { display: block; }
.photo { position: absolute; left: 0; top: 0; width: 1280px; height: 720px; overflow: hidden; }
.photo.half { width: 780px; }
.shade { position: absolute; left: 0; top: 260px; width: 1280px; height: 460px;
  background: linear-gradient(to bottom, rgba(20,10,60,0), rgba(20,10,60,0.85)); }
.over { position: absolute; left: 70px; right: 70px; bottom: 56px; color: #fff; }
.over h1 { font-size: 78px; border-left: 14px solid var(--accent); padding-left: 24px;
  margin-bottom: 14px; }
.over .body { padding-left: 38px; max-height: 150px; overflow: hidden; }
.closing .shade { top: 0; height: 720px; background: rgba(30,20,90,0.42); }
.closing .over { text-align: center; top: 190px; bottom: auto; }
.closing .over h1 { border: none; padding: 0; font-size: 84px; }
.closing .over .body { padding: 0; max-height: 260px; }
.hero:not(:has(img)), .closing:not(:has(img)) { background: var(--accent); }
.frame { position: absolute; left: 40px; top: 45px; width: 790px; height: 630px;
  background: #fff; border: 10px solid var(--accent); border-radius: 30px; overflow: hidden;
  box-sizing: content-box; }
.side { position: absolute; left: 880px; top: 45px; width: 360px; height: 630px; overflow: hidden; }
.side h2 { font-size: 48px; margin-bottom: 22px; color: var(--accent); }
.side.wide { left: 780px; top: 0; width: 500px; height: 720px; box-sizing: border-box;
  padding: 70px 50px 40px 60px; background: var(--bg); }
.side.wide h2 { color: var(--dark); }
.dot { position: absolute; right: -60px; top: -60px; width: 220px; height: 220px;
  border-radius: 110px; background: var(--accent); opacity: 0.35; }
.head { position: absolute; left: 50px; top: 24px; width: 1180px; height: 120px; overflow: hidden; }
.head h2 { font-size: 50px; color: var(--accent); }
.head .sub { margin-top: 6px; font-size: 24px; }
.head .sub p { margin: 0; }
/* grid is wider than the photos: float rounding must not wrap a row */
.grid { position: absolute; left: 40px; top: 150px; width: 1230px; height: 520px; }
figure { display: block; float: left; margin: 0 24px 24px 0; background: #fff;
  border-radius: 24px; overflow: hidden; border: 0; box-shadow: 0 6px 14px rgba(0,0,0,0.25); }
figure img { border-radius: 24px 24px 0 0; }
figcaption { height: 60px; line-height: 60px; text-align: center; font-size: 28px;
  font-weight: 800; background: var(--accent); color: #fff; white-space: nowrap;
  overflow: hidden; }
.plain { position: absolute; left: 120px; top: 120px; width: 1040px; height: 480px;
  overflow: hidden; }
.plain h2 { font-size: 72px; color: var(--accent); margin-bottom: 24px; }
"""


class _SlideFetcher(URLFetcher):  # type: ignore[misc]
    """Images are already inlined as data: URIs. The only other thing to load is the font file."""

    def __init__(self) -> None:
        super().__init__(allowed_protocols={"data", "file"})

    def fetch(self, url: str, headers: dict[str, str] | None = None) -> Any:
        if not url.startswith("data:") and not Path(url.removeprefix("file://")).is_relative_to(
            FONT_DIR
        ):
            raise ValueError("resource not allowed")
        return super().fetch(url, headers)


def render_presentation(markdown: str, loader: ImageLoader | None = None) -> Presentation:
    slides = _slides(markdown)
    if not slides:
        raise AppError(PDF_RENDER_FAILED, 422)
    own = loader is None
    loader = loader or ImageLoader()
    problems: list[ImageProblem] = []
    parts = []
    try:
        for n, slide in enumerate(slides):
            images = []
            for pic in slide.pictures:
                result = loader.load(pic.url)
                if isinstance(result, ImageProblem):
                    if result not in problems:
                        problems.append(result)
                else:
                    images.append((result, pic.caption))
            parts.append(_slide_html(slide, n, images))
    finally:
        if own:
            loader.close()
    document = (
        f"<!doctype html><html lang='ru'><meta charset='utf-8'><body>{''.join(parts)}</body></html>"
    )
    fonts = FontConfiguration()  # needed for @font-face to take effect
    try:
        pdf = HTML(string=document, url_fetcher=_SlideFetcher()).write_pdf(
            stylesheets=[
                CSS(string=_CSS.replace("%FONT%", str(FONT_DIR / "Nunito.ttf")), font_config=fonts)
            ],
            font_config=fonts,
        )
    except Exception as exc:
        log.exception("presentation rendering failed")
        raise AppError(PDF_RENDER_FAILED, 422) from exc
    if not pdf:
        raise AppError(PDF_RENDER_FAILED, 422)
    if problems:
        log.warning("presentation images missing", extra={"count": len(problems)})
    return Presentation(bytes(pdf), problems)
