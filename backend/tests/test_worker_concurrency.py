"""Several workers claiming jobs at once (SELECT ... FOR UPDATE SKIP LOCKED),
and job failures the lifecycle tests do not reach."""

import threading

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.ingest import worker
from app.models import Document, DocumentStatus
from tests.test_api_documents import QUESTIONS, make_pdf, upload


@pytest.fixture
def factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture
def queued(monkeypatch):
    monkeypatch.setattr(settings, "ingest_inline", False)


def _queue(client, n):
    return [upload(client, make_pdf([f"{q} Variant {i}." for q in QUESTIONS])).json()["id"] for i in range(n)]


def _held_claim(factory):
    """Start claim_next in a thread and stop it just before it commits, while
    it holds its row lock. Returns (thread, result holder, release event)."""
    flushed, release, result = threading.Event(), threading.Event(), {}

    def run():
        with factory() as session:
            real_commit = session.commit
            first = {"done": False}

            def paused_commit():
                if not first["done"] and session.new | session.dirty:
                    first["done"] = True
                    session.flush()  # the row is updated and locked, not yet committed
                    flushed.set()
                    assert release.wait(timeout=15)
                real_commit()

            session.commit = paused_commit
            doc = worker.claim_next(session)
            result["id"] = doc.id if doc else None

    t = threading.Thread(target=run)
    t.start()
    assert flushed.wait(timeout=15), "first worker never reached its commit"
    return t, result, release


def test_two_workers_claiming_at_once_get_different_jobs(client, make_course, queued, factory):
    make_course()
    first_id, second_id = _queue(client, 2)
    t, held, release = _held_claim(factory)
    try:
        with factory() as other:
            doc = worker.claim_next(other)
            other_id = doc.id if doc else None
    finally:
        release.set()
        t.join(timeout=15)
    assert held["id"] == first_id  # oldest first
    assert other_id == second_id


def test_a_job_being_claimed_is_not_claimed_twice(client, make_course, queued, factory, db_session):
    make_course()
    (only,) = _queue(client, 1)
    t, held, release = _held_claim(factory)
    try:
        with factory() as other:
            assert worker.claim_next(other) is None
    finally:
        release.set()
        t.join(timeout=15)
    assert held["id"] == only
    doc = db_session.get(Document, only)
    db_session.refresh(doc)
    assert (doc.status, doc.attempts) == (DocumentStatus.PROCESSING, 1)


def test_many_workers_process_every_job_exactly_once(client, make_course, queued, factory, db_session):
    make_course()
    ids = _queue(client, 6)
    barrier = threading.Barrier(4)
    processed, errors = [], []

    def loop():
        try:
            barrier.wait(timeout=10)
            while True:
                with factory() as session:
                    doc = worker.claim_next(session)
                    if doc is None:
                        return
                    processed.append(doc.id)
                    worker.process_document(session, doc)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=loop) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert errors == []
    assert sorted(processed) == ids
    docs = db_session.scalars(select(Document).order_by(Document.id)).all()
    for d in docs:
        db_session.refresh(d)
    assert [(d.status, d.attempts) for d in docs] == [(DocumentStatus.PUBLISHED, 1)] * 6


def test_jobs_are_claimed_oldest_first(client, make_course, queued, factory):
    make_course()
    ids = _queue(client, 3)
    order = []
    with factory() as session:
        while (doc := worker.claim_next(session)) is not None:
            order.append(doc.id)
    assert order == ids


def test_a_missing_stored_pdf_fails_the_job_with_a_message(client, make_course, queued, factory, db_session):
    make_course()
    (doc_id,) = _queue(client, 1)
    doc = db_session.get(Document, doc_id)
    doc.storage_key = "documents/does-not-exist.pdf"
    db_session.commit()
    assert worker.run_once(factory) is True
    db_session.refresh(doc)
    assert doc.status == DocumentStatus.FAILED
    assert doc.error and "does-not-exist" in doc.error
    assert doc.locked_at is None


def test_publishing_twice_is_refused(client, make_course, monkeypatch):
    monkeypatch.setattr(settings, "auto_publish", False)
    make_course()
    doc_id = upload(client, make_pdf()).json()["id"]
    assert client.post(f"/api/documents/{doc_id}/publish").status_code == 200
    assert client.post(f"/api/documents/{doc_id}/publish").status_code == 409


@pytest.mark.parametrize("path", ["publish", "retry", "reprocess", "drafts"])
def test_document_actions_on_an_unknown_document_are_404(client, path):
    method = "GET" if path == "drafts" else "POST"
    assert client.request(method, f"/api/documents/424242/{path}").status_code == 404


def test_reprocessing_a_document_in_review_discards_its_old_drafts(client, make_course, monkeypatch):
    monkeypatch.setattr(settings, "auto_publish", False)
    make_course()
    doc_id = upload(client, make_pdf()).json()["id"]
    assert len(client.get(f"/api/documents/{doc_id}/drafts").json()) == 3
    again = client.post(f"/api/documents/{doc_id}/reprocess").json()
    assert again["status"] == "needs_review"
    drafts = client.get(f"/api/documents/{doc_id}/drafts").json()
    assert [d["position"] for d in drafts] == [0, 1, 2]  # replaced, not appended


def test_a_queued_reprocess_is_not_reprocessed_again(client, make_course, queued):
    make_course()
    (doc_id,) = _queue(client, 1)
    assert client.post(f"/api/documents/{doc_id}/reprocess").status_code == 409
