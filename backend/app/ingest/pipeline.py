"""The ingestion steps a worker runs on one document: extract → segment → tag → stage.

Results land in draft_questions; nothing touches `questions` until the
document is published (see service.publish_document).
"""

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Course, Document, DocumentStatus, DraftQuestion, Question
import hashlib
import logging

from . import segmenter
from .images import WebImage, render_questions
from .pdf_extract import extract_layout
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


class IngestError(Exception):
    """A failure worth showing to the uploader as the document's error message."""


def stage_questions(session: Session, doc: Document, data: bytes) -> None:
    """Replace the document's drafts with freshly segmented questions and mark it for review."""
    try:
        layout = extract_layout(data)
    except Exception as exc:  # corrupt or encrypted PDF
        raise IngestError(f"Could not read PDF: {exc}") from exc
    if looks_unreadable(layout.text):
        raise IngestError(UNREADABLE)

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
