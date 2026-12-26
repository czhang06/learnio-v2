import logging

import fitz  # PyMuPDF
from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import get_course
from ..models import Document, DocumentStatus, Question, Topic, UsageEvent, question_topics
from .storage import get_storage

log = logging.getLogger(__name__)


def _wake_worker() -> None:
    """A job was queued: wake the background worker instead of waiting for it to poll."""
    from .worker import notify

    notify()


def get_document(session: Session, document_id: int) -> Document:
    doc = session.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, f"Unknown document {document_id}")
    return doc


def _check_pdf(data: bytes) -> None:
    """Reject unreadable files now, so the uploader hears about them immediately."""
    try:
        with fitz.open(stream=data, filetype="pdf") as pdf:
            if pdf.needs_pass:
                raise ValueError("the PDF is password protected")
    except Exception as exc:
        raise HTTPException(422, f"Could not read PDF: {exc}") from exc


def upload_document(
    session: Session, *, course_code: str, kind: str, client_id: str, filename: str | None, data: bytes
) -> Document:
    """Validate and store the PDF, then queue it for the worker."""
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "File too large")
    if not (filename or "").lower().endswith(".pdf"):
        raise HTTPException(415, "Only PDF files are supported")
    course = get_course(session, course_code)
    _check_pdf(data)

    doc = Document(course_id=course.id, filename=filename or "upload.pdf", kind=kind, status=DocumentStatus.QUEUED)
    session.add(doc)
    session.flush()
    doc.storage_key = f"documents/{doc.id}.pdf"
    try:
        get_storage().put(doc.storage_key, data)
    except Exception as exc:  # misconfigured bucket, bad keys, storage outage
        log.exception("Storing %s failed", doc.storage_key)
        session.rollback()
        raise HTTPException(503, f"Could not save the PDF to storage ({exc.__class__.__name__}: {exc})") from exc
    session.add(UsageEvent(kind="upload", client_id=client_id))
    session.commit()
    _wake_worker()

    if settings.ingest_inline:
        from .worker import process_document

        process_document(session, doc)
    return doc


def publish_document(session: Session, doc: Document) -> Document:
    """Copy a reviewed document's drafts into the question bank.

    A draft whose text is already in the course is not stored again, but its
    text and image replace the stored ones: same words, possibly better layout,
    so re-uploading a PDF refreshes questions stored by an older ingester.

    Questions this document stored on an earlier run that its new split no
    longer produces are removed: a segmenter fix that merges three fragments
    into one problem must retire the fragments, not leave them beside it.
    Only questions first stored by this document are touched.
    """
    if doc.status != DocumentStatus.NEEDS_REVIEW:
        raise HTTPException(409, f"Only documents awaiting review can be published (this one is {doc.status})")
    topic_ids = dict(session.execute(select(Topic.name, Topic.id).where(Topic.course_id == doc.course_id)).all())
    stored = 0
    for draft in doc.drafts:
        row = session.execute(
            pg_insert(Question)
            .values(
                course_id=doc.course_id,
                document_id=doc.id,
                text=draft.text,
                context=draft.context,
                text_hash=draft.text_hash,
                image_key=draft.image_key,
                image_width=draft.image_width,
                image_height=draft.image_height,
            )
            .on_conflict_do_nothing(index_elements=["course_id", "text_hash"])
            .returning(Question.id)
        ).first()
        if row is None:  # already in this course
            session.execute(
                update(Question)
                .where(Question.course_id == doc.course_id, Question.text_hash == draft.text_hash)
                .values(
                    text=draft.text,
                    context=draft.context,
                    image_key=draft.image_key,
                    image_width=draft.image_width,
                    image_height=draft.image_height,
                )
            )
            continue
        stored += 1
        for name in draft.topic_names:
            if name in topic_ids:
                session.execute(question_topics.insert().values(question_id=row[0], topic_id=topic_ids[name]))
    current = [draft.text_hash for draft in doc.drafts]
    retired = session.execute(
        delete(Question).where(Question.document_id == doc.id, Question.text_hash.not_in(current))
    ).rowcount
    if retired:
        log.info("document %s: removed %s questions its new split no longer produces", doc.id, retired)
    doc.drafts.clear()
    doc.question_count = stored
    doc.status = DocumentStatus.PUBLISHED
    session.commit()
    return doc


def retry_document(session: Session, doc: Document) -> Document:
    """Put a failed document back in the queue, to run again on its stored PDF."""
    if doc.status != DocumentStatus.FAILED:
        raise HTTPException(409, f"Only failed documents can be retried (this one is {doc.status})")
    if doc.storage_key is None:
        raise HTTPException(409, "This document was uploaded before PDFs were stored; upload it again.")
    doc.status = DocumentStatus.QUEUED
    doc.error = None
    doc.attempts = 0
    doc.locked_at = None
    session.commit()
    _wake_worker()
    return doc


def reprocess_document(session: Session, doc: Document) -> Document:
    """Queue a finished document to run through ingestion again from its stored
    PDF, e.g. after the renderer improves. Its questions are matched by text,
    so they are refreshed in place (text, image) rather than duplicated."""
    if doc.status not in (DocumentStatus.PUBLISHED, DocumentStatus.FAILED, DocumentStatus.NEEDS_REVIEW):
        raise HTTPException(409, f"Document is {doc.status}; wait for it to finish first")
    if doc.storage_key is None:
        raise HTTPException(409, "This document was uploaded before PDFs were stored; upload it again.")
    doc.drafts.clear()
    doc.status = DocumentStatus.QUEUED
    doc.error = None
    doc.attempts = 0
    doc.locked_at = None
    session.commit()
    _wake_worker()
    if settings.ingest_inline:
        from .worker import process_document

        process_document(session, doc)
    return doc
