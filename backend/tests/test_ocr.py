"""The OCR fallback for PDFs whose text layer is gibberish or missing.

The decision logic is tested with OCR stubbed out, so it runs everywhere.
Tests that really run Tesseract are skipped when its English model is not
installed (CI installs tesseract-ocr-eng; see .github/workflows/ci.yml).
"""

from pathlib import Path

import fitz  # PyMuPDF
import pytest

from app.config import settings
from app.ingest import ocr, pdf_extract, pipeline
from app.ingest.pdf_extract import Layout, Line, Ocr
from app.ingest.segmenter import split_questions
from tests.test_api_documents import make_pdf, upload

GIBBERISH = " ".join(["Q~¤ ¥§~} yG9<QyHE ­y{ ~{98:8¤"] * 30)
READABLE = [
    "What is the time complexity of binary search on a sorted array of n items?",
    "Explain why a hash table lookup is constant time on average, and when it is not.",
    "Describe how depth-first search finds the connected components of a graph.",
]
OCW = Path(__file__).resolve().parents[2] / "data" / "ocw"
TESSDATA = pdf_extract.find_tessdata()
needs_tesseract = pytest.mark.skipif(TESSDATA is None, reason="Tesseract's English model (tesseract-ocr-eng) is not installed")


def scanned_pdf(questions=READABLE, dpi=150) -> bytes:
    """A PDF whose pages are only images of text, like a scan: no text layer."""
    text_pdf = fitz.open(stream=make_pdf(questions), filetype="pdf")
    scan = fitz.open()
    for page in text_pdf:
        pix = page.get_pixmap(dpi=dpi)
        scan.new_page(width=page.rect.width, height=page.rect.height).insert_image(page.rect, pixmap=pix)
    data = scan.tobytes()
    scan.close()
    text_pdf.close()
    return data


def readable_layout(questions=READABLE) -> Layout:
    lines = [Line(0, 72 + 30 * i, 82 + 30 * i, 50, 500, f"{i + 1}. {q}") for i, q in enumerate(questions)]
    return Layout("\n".join(line.text for line in lines), lines)


@pytest.fixture
def gibberish_text_layer(monkeypatch):
    """Every PDF's own text layer reads as symbol soup."""
    monkeypatch.setattr(pipeline, "extract_layout", lambda data: Layout("1. " + GIBBERISH, []))


@pytest.fixture
def fake_ocr(monkeypatch):
    """OCR is available and reads `calls["result"]`; records what it was asked."""
    calls = {"n": 0, "result": readable_layout()}

    def run(data, options, timeout):
        calls["n"] += 1
        calls["options"] = options
        if isinstance(calls["result"], Exception):
            raise calls["result"]
        return calls["result"]

    monkeypatch.setattr(pipeline, "ocr_options", lambda: Ocr("/tessdata", 200))
    monkeypatch.setattr(pipeline, "ocr_layout", run)
    return calls


def test_gibberish_text_is_read_by_ocr(client, make_course, gibberish_text_layer, fake_ocr):
    make_course()
    body = upload(client, make_pdf()).json()
    assert fake_ocr["n"] == 1
    assert (body["status"], body["question_count"], body["ocr_used"]) == ("published", 3, True)


def test_readable_text_is_not_read_by_ocr(client, make_course, fake_ocr):
    make_course()
    body = upload(client, make_pdf()).json()
    assert fake_ocr["n"] == 0
    assert (body["status"], body["ocr_used"]) == ("published", False)


def test_a_pdf_without_a_text_layer_is_read_by_ocr(client, make_course, fake_ocr):
    make_course()
    body = upload(client, scanned_pdf()).json()
    assert fake_ocr["n"] == 1
    assert (body["status"], body["ocr_used"]) == ("published", True)


def test_without_ocr_unreadable_text_keeps_its_error(client, make_course, gibberish_text_layer, monkeypatch):
    monkeypatch.setattr(pdf_extract, "find_tessdata", lambda language="eng": None)
    monkeypatch.setattr(pipeline, "find_tessdata", lambda language="eng": None)
    make_course()
    body = upload(client, make_pdf()).json()
    assert (body["status"], body["error"]) == ("failed", pipeline.UNREADABLE)


def test_ocr_switched_off_keeps_the_error_even_when_installed(client, make_course, gibberish_text_layer, monkeypatch):
    monkeypatch.setattr(settings, "ocr_enabled", False)
    monkeypatch.setattr(pipeline, "find_tessdata", lambda language="eng": "/tessdata")
    make_course()
    body = upload(client, make_pdf()).json()
    assert (body["status"], body["error"]) == ("failed", pipeline.UNREADABLE)


def test_without_ocr_a_scan_fails_as_before(client, make_course, monkeypatch):
    monkeypatch.setattr(settings, "ocr_enabled", False)
    make_course()
    body = upload(client, scanned_pdf()).json()
    assert (body["status"], body["error"]) == ("failed", pipeline.NO_QUESTIONS)


def test_ocr_that_is_still_gibberish_fails_with_an_explanation(client, make_course, gibberish_text_layer, fake_ocr):
    fake_ocr["result"] = Layout(GIBBERISH, [])
    make_course()
    body = upload(client, make_pdf()).json()
    assert (body["status"], body["error"]) == ("failed", pipeline.OCR_UNREADABLE)


def test_a_failed_ocr_run_fails_with_an_explanation(client, make_course, gibberish_text_layer, fake_ocr):
    fake_ocr["result"] = ocr.OcrFailed("OCR took longer than 420s")
    make_course()
    body = upload(client, make_pdf()).json()
    assert (body["status"], body["error"]) == ("failed", pipeline.OCR_UNREADABLE)


def test_long_pdfs_are_not_ocrd(client, make_course, gibberish_text_layer, fake_ocr, monkeypatch):
    monkeypatch.setattr(settings, "ocr_max_pages", 0)
    make_course()
    body = upload(client, make_pdf()).json()
    assert fake_ocr["n"] == 0
    assert body["status"] == "failed"
    assert "page limit for OCR" in body["error"]


def test_ocr_options_follow_the_settings(monkeypatch):
    monkeypatch.setattr(pipeline, "find_tessdata", lambda language="eng": f"/data/{language}")
    monkeypatch.setattr(settings, "ocr_dpi", 300)
    assert pipeline.ocr_options() == Ocr("/data/eng", 300, "eng")
    monkeypatch.setattr(settings, "ocr_enabled", False)
    assert pipeline.ocr_options() is None
    monkeypatch.setattr(settings, "ocr_enabled", True)
    monkeypatch.setattr(pipeline, "find_tessdata", lambda language="eng": None)
    assert pipeline.ocr_options() is None  # asked for but not installed: logged, not fatal


def test_a_crashing_ocr_process_is_reported(monkeypatch):
    with pytest.raises(ocr.OcrFailed, match="OCR failed"):
        ocr.ocr_layout(b"not a pdf", Ocr("/nonexistent"), timeout=60)


# Real OCR, through the same child process the worker uses.


@needs_tesseract
def test_ocr_reads_a_scan_and_keeps_line_positions():
    layout = ocr.ocr_layout(scanned_pdf(), Ocr(TESSDATA), timeout=120)
    found = split_questions(layout.text, [line.page for line in layout.lines])
    assert len(found) == 3
    assert "binary search" in found[0] and "hash table" in found[1] and "depth-first" in found[2]
    # Positions are in PDF points, where make_pdf drew the text, so question
    # images are cropped from the right place.
    first = next(line for line in layout.lines if "binary search" in line.text)
    assert first.page == 0 and 50 <= first.top <= 75 and 45 <= first.left <= 60


@needs_tesseract
def test_a_scan_uploads_with_questions_and_images(client, make_course):
    make_course()
    body = upload(client, scanned_pdf()).json()
    assert (body["status"], body["question_count"], body["ocr_used"]) == ("published", 3, True)
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    assert len(items) == 3
    assert all(item["image_url"] for item in items)


@needs_tesseract
def test_the_unreadable_1806_exam_is_read_by_ocr():
    """Fonts with no character map: the text layer is gibberish, OCR finds its 3 problems."""
    data = (OCW / "18-06sc-linear-algebra-fall-2011" / "exam3.pdf").read_bytes()
    assert pipeline.looks_unreadable(pdf_extract.extract_layout(data).text)
    layout, used_ocr = pipeline.read_layout(data)
    assert used_ocr
    found = split_questions(layout.text, [line.page for line in layout.lines])
    assert len(found) == 3
    assert "singular values" in found[0]
