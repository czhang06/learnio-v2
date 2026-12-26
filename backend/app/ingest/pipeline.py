"""The ingestion steps a worker runs on one document: extract → segment → tag → stage.

Results land in draft_questions; nothing touches `questions` until the
document is published (see service.publish_document).
"""

import hashlib
import logging
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Course, Document, DocumentStatus, DraftQuestion, Question
from . import segmenter
from .images import WebImage, render_questions
from .ocr import OcrFailed, ocr_layout
from .pdf_extract import Layout, Ocr, extract_layout, find_tessdata, page_count
from .segmenter import looks_unreadable
from .storage import get_storage

log = logging.getLogger(__name__)

NO_QUESTIONS = (
    "No questions found in this PDF. Questions must start on their own line with a heading "
    'like "1.", "2)", "Question 3" or "4 (10 marks)".'
)


UNREADABLE = (
    "The text in this PDF can't be read: its fonts don't map to real characters, "
    "so it would need OCR. Try another copy of the exam."
)


OCR_UNREADABLE = (
    "The text in this PDF can't be read: its fonts don't map to real characters, "
    "and reading the pages by OCR didn't produce readable text either. Try another copy of the exam."
)

SCAN_OCR_FAILED = "This PDF has no text to read (it looks like a scan), and reading it by OCR failed."

# A text layer with less than this much text per page, on average, is taken
# for a scan and read by OCR. Every text PDF in data/ocw/ has far more.
_SCAN_CHARS_PER_PAGE = 20


class IngestError(Exception):
    """A failure worth showing to the uploader as the document's error message."""


def ocr_options() -> Ocr | None:
    """How to OCR pages here, or None when OCR is switched off or not installed."""
    if settings.ocr_enabled is False:
        return None
    tessdata = find_tessdata(settings.ocr_language)
    if tessdata is None:
        if settings.ocr_enabled:
            log.warning("OCR_ENABLED is set but no Tesseract data for %r was found", settings.ocr_language)
        return None
    return Ocr(tessdata, settings.ocr_dpi, settings.ocr_language)


def read_layout(data: bytes) -> tuple[Layout, bool]:
    """The PDF's text and line positions, and whether they came from OCR.

    The text layer is used when it reads as language. When it is gibberish
    (fonts with no character map) or nearly empty (a scan), the pages are read
    by OCR instead, if OCR is available. Gibberish without OCR fails with
    UNREADABLE, as before; a scan without OCR goes on to segmentation, which
    finds nothing and says so.
    """
    try:
        layout = extract_layout(data)
        pages = page_count(data)
    except Exception as exc:  # corrupt or encrypted PDF
        raise IngestError(f"Could not read PDF: {exc}") from exc
    gibberish = looks_unreadable(layout.text)
    scan = len(re.sub(r"\s", "", layout.text)) < _SCAN_CHARS_PER_PAGE * pages
    if not (gibberish or scan):
        return layout, False
    ocr = ocr_options()
    if ocr is None:
        if gibberish:
            raise IngestError(UNREADABLE)
        return layout, False
    if pages > settings.ocr_max_pages:
        raise IngestError(
            f"The text in this PDF can't be read without OCR, and at {pages} pages it is over the "
            f"{settings.ocr_max_pages}-page limit for OCR. Try another copy, or split the PDF."
        )
    started = time.monotonic()
    try:
        layout = ocr_layout(data, ocr, settings.ocr_timeout_seconds)
    except OcrFailed as exc:
        log.warning("OCR fallback failed: %s", exc)
        raise IngestError(OCR_UNREADABLE if gibberish else SCAN_OCR_FAILED) from exc
    log.info(
        "Read %d pages by OCR (%s) in %.1fs at %d dpi",
        pages,
        "unreadable fonts" if gibberish else "no text layer",
        time.monotonic() - started,
        ocr.dpi,
    )
    if looks_unreadable(layout.text):
        raise IngestError(OCR_UNREADABLE)
    return layout, True


def stage_questions(session: Session, doc: Document, data: bytes) -> None:
    """Replace the document's drafts with freshly segmented questions and mark it for review."""
    layout, used_ocr = read_layout(data)

    found = segmenter.segment_questions(layout.text, [line.page for line in layout.lines])
    if not found:
        raise IngestError(NO_QUESTIONS)
    pieces = [q.text for q in found]
    images = _images(data, layout, found)

    course = session.get(Course, doc.course_id)
    # A question's shared setup names its subject as often as the question does.
    labels = segmenter.tag_topics_with_llm(
        [q.context + "\n\n" + q.text if q.context else q.text for q in found], [t.name for t in course.topics]
    )

    doc.drafts.clear()
    session.flush()
    hashes = []
    storage = get_storage()
    for position, (q, names, image) in enumerate(zip(found, labels, images, strict=True)):
        piece = q.text
        # Shared setup is part of what makes a question itself: "What is the
        # minimum number of bytes...?" under two different listings is two questions.
        digest = segmenter.text_hash(q.context + "\n\n" + piece if q.context else piece)
        hashes.append(digest)
        image_key, size = None, (None, None)
        if image is not None:
            # The content hash in the name means a re-rendered image gets a new
            # URL, so browsers never show a stale copy of an immutable URL.
            image_key = f"images/{doc.id}-{position}-{hashlib.sha256(image.data).hexdigest()[:10]}.{image.extension}"
            storage.put(image_key, image.data, image.media_type)
            size = (image.display_width, image.display_height)
        doc.drafts.append(
            DraftQuestion(
                position=position,
                text=piece,
                context=q.context or None,
                text_hash=digest,
                topic_names=list(names),
                image_key=image_key,
                image_width=size[0],
                image_height=size[1],
            )
        )

    existing = set(
        session.scalars(select(Question.text_hash).where(Question.course_id == doc.course_id, Question.text_hash.in_(hashes)))
    )
    doc.question_count = len(set(hashes) - existing)
    doc.ocr_used = used_ocr
    doc.status = DocumentStatus.NEEDS_REVIEW
    doc.error = None


def _images(data: bytes, layout, found) -> list[WebImage | None]:
    """An image cropped from the PDF for each question; without them the
    questions still have text."""
    try:
        return render_questions(data, layout.lines, [(q.first, q.end) for q in found], [q.context_lines for q in found])
    except Exception:
        log.exception("Rendering question images failed")
        return [None] * len(found)
