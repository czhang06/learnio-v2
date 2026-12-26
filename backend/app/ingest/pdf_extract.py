import functools
import glob
import os
import re
from dataclasses import dataclass

import fitz  # PyMuPDF

# One column of indentation, in PDF points. Roughly the width of an average
# character at 12pt, so indentation in the output reads like the page did.
_COLUMN_PT = 6.0
# Lines whose tops are within this many points share a row.
_ROW_TOLERANCE_PT = 3.0
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")
# Typographic ligatures ("ﬁ", "ﬂ") are one character in many PDFs. Spelled
# out, "overﬂow" is searchable and matches the topic "buffer overflow". Only
# these are expanded: wider Unicode normalization would also flatten maths
# such as superscripts ("n²" to "n2").
_LIGATURES = str.maketrans({"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st", "ﬆ": "st"})


@dataclass(frozen=True)
class Line:
    """Where one line of extracted text sits in the PDF, in points."""

    page: int
    top: float
    bottom: float
    left: float
    right: float
    text: str


@dataclass(frozen=True)
class Layout:
    text: str
    lines: list[Line]  # one per line of `text`, in the same order


def _page_rows(page, textpage=None) -> list[tuple[float, str, tuple[float, float, float, float]]]:
    """Return (x, text, bbox) for each visual row of a page, top to bottom.

    `x` is where the first ink of the row starts. Indentation that the PDF
    encodes as leading spaces is converted to points and added to `x`, so
    callers see one kind of indentation whichever way the author produced it.
    `textpage`, when given, is read instead of the page's own text layer
    (the OCR fallback passes one built from the page image).
    """
    chunks: list[tuple[float, float, str, float, tuple]] = []  # (y, x, text, space width, bbox)
    page_dict = page.get_text("dict") if textpage is None else page.get_text("dict", textpage=textpage)
    for block in page_dict["blocks"]:
        for line in block.get("lines", []):
            spans = line["spans"]
            text = _CONTROL_CHARS.sub("", "".join(s["text"] for s in spans)).replace("\t", "    ").translate(_LIGATURES)
            size = spans[0]["size"] if spans else 12.0
            chunks.append((line["bbox"][1], line["bbox"][0], text, size * 0.25, tuple(line["bbox"])))
    chunks.sort(key=lambda c: (c[0], c[1]))

    rows: list[list[tuple[float, float, str, float]]] = []
    for chunk in chunks:
        if rows and abs(chunk[0] - rows[-1][0][0]) <= _ROW_TOLERANCE_PT:
            rows[-1].append(chunk)
        else:
            rows.append([chunk])

    out: list[tuple[float, str, tuple[float, float, float, float]]] = []
    for row in rows:
        inked = sorted((c for c in row if c[2].strip()), key=lambda c: c[1])
        if not inked:
            out.append((0.0, "", row[0][4]))
            continue
        _, x, first, space, _ = inked[0]
        leading = len(first) - len(first.lstrip(" "))
        text = " ".join(c[2].strip() for c in inked)
        box = (
            min(c[4][0] for c in inked),
            min(c[4][1] for c in inked),
            max(c[4][2] for c in inked),
            max(c[4][3] for c in inked),
        )
        out.append((x + leading * space, text, box))
    return out


@dataclass(frozen=True)
class Ocr:
    """Read pages by OCR (Tesseract, built into PyMuPDF) instead of their text layer."""

    tessdata: str  # folder holding <language>.traineddata
    dpi: int = 200
    language: str = "eng"


def find_tessdata(language: str = "eng") -> str | None:
    """The Tesseract language folder PyMuPDF's OCR can use, or None.

    PyMuPDF has Tesseract compiled in; it only needs the trained model files.
    Looked up from TESSDATA_PREFIX, else from an installed `tesseract`.
    """
    folder = _tessdata_folder()
    if folder and os.path.isfile(os.path.join(folder, f"{language}.traineddata")):
        return folder
    return None


@functools.cache
def _tessdata_folder() -> str | None:
    try:
        return fitz.get_tessdata()
    except Exception:  # PyMuPDF raises RuntimeError when it finds none
        pass
    # Only the language data installed (Debian's tesseract-ocr-eng, as in the
    # Docker image), without the tesseract program PyMuPDF asks first.
    found = sorted(glob.glob("/usr/share/tesseract-ocr/*/tessdata"))
    return found[-1] if found else None


def page_count(data: bytes) -> int:
    with fitz.open(stream=data, filetype="pdf") as doc:
        return doc.page_count


def _ocr_page_rows(page, ocr: Ocr) -> list[tuple[float, str, tuple[float, float, float, float]]]:
    """Rows of one page read by OCR from an image of it.

    The same steps as PyMuPDF's `get_textpage_ocr(full=True)`, but with the
    intermediate PDF compressed, which lowers peak memory (measured on the
    18.06 files: 120 MB against 145 at 200 dpi, 160 against 235 at 300 dpi,
    for a process at 74 MB before OCR). The OCR result is a one-page PDF with
    an invisible text layer, read with its boxes scaled back to the original
    page, so line positions, and so the cropped question images, match the
    PDF. One page at a time; nothing of a page is kept but its rows.
    (A grayscale render would be smaller still, but MuPDF's OCR writer
    returns no text for one.)
    """
    pix = page.get_pixmap(dpi=ocr.dpi, alpha=False)
    try:
        ocr_bytes = pix.pdfocr_tobytes(compress=True, language=ocr.language, tessdata=ocr.tessdata)
    finally:
        del pix
    with fitz.open(stream=ocr_bytes, filetype="pdf") as ocr_doc:
        ocr_page = ocr_doc[0]
        unzoom = page.rect.width / ocr_page.rect.width
        textpage = ocr_page.get_textpage(matrix=fitz.Matrix(unzoom, unzoom) * page.derotation_matrix)
        return _page_rows(ocr_page, textpage)


def extract_layout(data: bytes, ocr: Ocr | None = None) -> Layout:
    """Return a PDF's text, keeping its line layout, and where each line is.

    Each visual row becomes one line, indented with spaces in proportion to
    how far it sits from the document's left margin. With `ocr`, the text is
    read from images of the pages instead of their text layer.
    """
    with fitz.open(stream=data, filetype="pdf") as doc:
        if ocr is None:
            pages = [_page_rows(page) for page in doc]
        else:
            pages = [_ocr_page_rows(page, ocr) for page in doc]
    margin = min((x for rows in pages for x, text, _ in rows if text), default=0.0)
    texts: list[str] = []
    lines: list[Line] = []
    for number, rows in enumerate(pages):
        for x, text, (left, top, right, bottom) in rows:
            indent = max(0, round((x - margin) / _COLUMN_PT)) if text else 0
            texts.append(" " * indent + text)
            lines.append(Line(number, top, bottom, left, right, text))
    return Layout("\n".join(texts), lines)


def extract_text(data: bytes) -> str:
    """Return the text of a PDF given its raw bytes, keeping its line layout."""
    return extract_layout(data).text
