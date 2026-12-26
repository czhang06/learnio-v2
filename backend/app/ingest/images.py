"""Render each question as an image cropped from its original PDF.

Extracted text loses what makes many exam questions readable: matrices and
fractions come out as scrambled rows of numbers, and figures disappear. The
question's region of the page keeps both. For each question this finds the
parts of its pages that carry ink (text, drawings, embedded images), drops
running headers, footers and page numbers, collapses the blank space left for
answers, and stacks what remains, across page breaks, into one image.

The API runs in 512 MB, so each question is rendered, encoded and let go
before the next, very tall questions are rendered at a lower resolution, and
PyMuPDF's cache is emptied once a document is done.
"""

import io
import re
from collections import Counter
from dataclasses import dataclass

import fitz  # PyMuPDF
from PIL import Image, ImageChops

from .pdf_extract import Line

_DPI = 216  # 3x the PDF's 72 points per inch: sharp when shown enlarged on high-density screens
# How large to show a question, in CSS px per PDF point. Every question is
# shown at the same scale, so exams with small and large type keep their
# relative sizes instead of each being stretched to the column width.
DISPLAY_SCALE = 1.35
_PAD = 6.0  # points kept around the ink
_GAP = 10.0  # points between bands that were apart on the page
_MIN_GAP = 24.0  # blank space taller than this is collapsed
_EDGE = 0.12  # top and bottom share of a page where running headers and footers live
_MAX_HEIGHT = 2400.0  # points; a very long question is cut off at this height
# Pixels per rendered question at most (about 24 MB in colour while encoding).
# A typical question is 2-4 million at _DPI; only very tall ones are scaled down.
_MAX_PIXELS = 8_000_000


@dataclass
class _Band:
    page: int
    top: float
    bottom: float


def _running_lines(lines: list[Line], heights: list[float]) -> set[tuple[int, float]]:
    """(page, top) of header and footer lines: near the top or bottom edge of
    their page and repeated, digits aside, on other pages; or page numbers."""
    def key(line: Line) -> str:
        return re.sub(r"\d+", "#", line.text.strip().lower())

    def at_edge(line: Line) -> bool:
        h = heights[line.page]
        return line.top < h * _EDGE or line.bottom > h * (1 - _EDGE)

    pages_with = Counter()
    for k, pages in _group(lines, key, at_edge).items():
        pages_with[k] = len(pages)
    running = set()
    for line in lines:
        if not at_edge(line) or not line.text.strip():
            continue
        if line.text.strip().isdigit() or pages_with[key(line)] >= 2:
            running.add((line.page, line.top))
    return running


def _group(lines, key, keep) -> dict[str, set[int]]:
    out: dict[str, set[int]] = {}
    for line in lines:
        if line.text.strip() and keep(line):
            out.setdefault(key(line), set()).add(line.page)
    return out


def _page_ink(page) -> list[tuple[float, float]]:
    """Vertical extents of drawings and images, minus page-sized frames."""
    area = page.rect
    spans = []
    for d in page.get_drawings():
        r = d["rect"]
        if r.width > area.width * 0.9 and r.height > area.height * 0.8:
            continue
        spans.append((r.y0, r.y1))
    for info in page.get_image_info():
        x0, y0, x1, y1 = info["bbox"]
        spans.append((y0, y1))
    return spans


def _bands(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    merged: list[list[float]] = []
    for top, bottom in sorted(spans):
        if merged and top - merged[-1][1] < _MIN_GAP:
            merged[-1][1] = max(merged[-1][1], bottom)
        else:
            merged.append([top, bottom])
    return [(t, b) for t, b in merged]


def render_questions(
    data: bytes,
    lines: list[Line],
    ranges: list[tuple[int, int]],
    contexts: list[tuple[tuple[int, int], ...]] | None = None,
) -> list["WebImage | None"]:
    """An image for each (first line, end line) range of `lines`, or None where
    nothing could be cropped.

    On each page a question covers, its crop runs from its first line (or,
    on later pages, the bottom of the running header) to the next question's
    first line (or the top of the running footer).

    `contexts` gives, for each question, the line ranges of setup printed
    before an earlier question that it depends on too (the code its question
    asks about). Those are cropped the same way and stacked above the
    question, under a thin rule, so the image can be read on its own.
    """
    try:
        return _render(data, lines, ranges, contexts)
    finally:
        fitz.TOOLS.store_shrink(100)  # PyMuPDF's cache of fonts and images: up to 256 MB


def _render(
    data: bytes, lines: list[Line], ranges: list[tuple[int, int]], contexts=None
) -> list["WebImage | None"]:
    with fitz.open(stream=data, filetype="pdf") as doc:
        heights = [p.rect.height for p in doc]
        running = _running_lines(lines, heights)
        is_content = lambda ln: bool(ln.text.strip()) and (ln.page, ln.top) not in running  # noqa: E731
        content = [ln for ln in lines if is_content(ln)]
        if not content:
            return [None] * len(ranges)
        left = max(0.0, min(ln.left for ln in content) - _PAD)
        right = max(ln.right for ln in content) + _PAD

        header_bottom = [0.0] * len(heights)
        footer_top = list(heights)
        for ln in lines:
            if (ln.page, ln.top) in running:
                if ln.top < heights[ln.page] / 2:
                    header_bottom[ln.page] = max(header_bottom[ln.page], ln.bottom)
                else:
                    footer_top[ln.page] = min(footer_top[ln.page], ln.top)

        ink: dict[int, list[tuple[float, float]]] = {}

        def crop(first: int, end: int, following: Line | None) -> list[_Band]:
            own = [ln for ln in lines[first:end] if is_content(ln)]
            bands: list[_Band] = []
            for page_no in sorted({ln.page for ln in own}):
                on_page = [ln for ln in own if ln.page == page_no]
                top = on_page[0].top if page_no == own[0].page else header_bottom[page_no]
                limit = footer_top[page_no]
                if following is not None and following.page == page_no:
                    limit = following.top
                if page_no not in ink:
                    ink[page_no] = _page_ink(doc[page_no])
                spans = [(ln.top, ln.bottom) for ln in on_page]
                spans += [(t, b) for t, b in ink[page_no] if b > top and t < limit]
                for t, b in _bands(spans):
                    t, b = max(t, top) - _PAD, min(b, limit) + _PAD
                    if b > t:
                        bands.append(_Band(page_no, t, b))
            return bands

        starts = [next((ln for ln in lines[a:b] if is_content(ln)), None) for a, b in ranges]
        images: list[WebImage | None] = []
        for i, (first, end) in enumerate(ranges):
            if not any(is_content(ln) for ln in lines[first:end]):
                images.append(None)
                continue
            following = next((s for s in starts[i + 1 :] if s is not None), None)
            shared: list[_Band] = []
            for a, b in (contexts[i] if contexts else ()):
                # A setup runs up to the heading of the question printed after it.
                shared += crop(a, b, next((ln for ln in lines[b:] if is_content(ln)), None))
            images.append(_compose(doc, crop(first, end, following), left, right, shared))
        return images


def _fit(bands: list[_Band], budget: float) -> tuple[list[_Band], float]:
    """The bands that fit in `budget` points stacked with gaps, the last one
    cut short if need be, and the height they take."""
    height, kept = 0.0, []
    for band in bands:
        h = band.bottom - band.top
        if height + h > budget:
            h = budget - height
            if h <= _PAD * 2:
                break
            band = _Band(band.page, band.top, band.top + h)
        kept.append(band)
        height += h + _GAP
    return kept, max(0.0, height - _GAP)


_RULE_GAP = 18.0  # points between shared setup and the question, with a rule across the middle
_CONTEXT_SHARE = 0.4  # of _MAX_HEIGHT that shared setup may always take, however long the question


def _compose(
    doc, bands: list[_Band], left: float, right: float, context: list[_Band] = ()
) -> "WebImage | None":
    if not bands:
        return None
    width = right - left
    # The question's own region comes first in the height budget; shared setup
    # gets what is left, and at least a share of it.
    need = sum(b.bottom - b.top + _GAP for b in bands)
    shared, shared_height = _fit(list(context), max(_MAX_HEIGHT - need - _RULE_GAP, _MAX_HEIGHT * _CONTEXT_SHARE))
    offset = shared_height + _RULE_GAP if shared else 0.0
    kept, own_height = _fit(bands, _MAX_HEIGHT - offset)
    if not kept:
        return None
    height = offset + own_height
    with fitz.open() as out:
        page = out.new_page(width=width, height=height)
        y = 0.0
        for band in shared:
            h = band.bottom - band.top
            page.show_pdf_page(fitz.Rect(0, y, width, y + h), doc, band.page, clip=fitz.Rect(left, band.top, right, band.bottom))
            y += h + _GAP
        if shared:
            rule = shared_height + _RULE_GAP / 2
            page.draw_line((_PAD, rule), (width - _PAD, rule), color=(0.6, 0.6, 0.6), width=0.75)
        y = offset
        for band in kept:
            h = band.bottom - band.top
            clip = fitz.Rect(left, band.top, right, band.bottom)
            page.show_pdf_page(fitz.Rect(0, y, width, y + h), doc, band.page, clip=clip)
            y += h + _GAP
        dpi = min(_DPI, int(72 * (_MAX_PIXELS / (width * height)) ** 0.5))
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        return to_web(pix, (width, height))


@dataclass
class WebImage:
    data: bytes
    width: int  # pixels
    height: int
    display_width: int  # CSS px to show it at: its size in PDF points times DISPLAY_SCALE
    display_height: int
    media_type: str = "image/webp"
    extension: str = "webp"


def to_web(pix: "fitz.Pixmap", points: tuple[float, float]) -> WebImage:
    """Encode a rendered question for the browser: lossless WebP, so text
    stays exactly as sharp, and greyscale unless the question has colour (a
    coloured figure). `points` is its size on the PDF page."""
    rgb = Image.frombuffer("RGB", (pix.width, pix.height), pix.samples_mv, "raw", "RGB", pix.stride, 1)
    r, g, b = rgb.split()
    colourful = max(ImageChops.difference(r, g).getextrema()[1], ImageChops.difference(g, b).getextrema()[1]) > 48
    del r, g, b
    image = rgb if colourful else rgb.convert("L")
    out = io.BytesIO()
    image.save(out, "WEBP", lossless=True, method=4)
    return WebImage(
        out.getvalue(),
        image.width,
        image.height,
        round(points[0] * DISPLAY_SCALE),
        round(points[1] * DISPLAY_SCALE),
    )
