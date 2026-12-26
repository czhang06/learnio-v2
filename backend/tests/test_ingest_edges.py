"""Upload validation and image serving edges."""

import pytest

from app.ingest import router as ingest_router
from app.ingest.storage import get_storage
from tests.test_api_documents import make_pdf, upload


@pytest.fixture(autouse=True)
def _fresh_image_cache():
    ingest_router._image.cache_clear()
    yield
    ingest_router._image.cache_clear()


def test_a_missing_image_is_not_remembered_as_missing(client):
    # The in-memory cache must only keep successful reads; otherwise an image
    # requested before its upload finished would 404 until the next restart.
    name = "777-1.png"
    assert client.get(f"/api/images/{name}").status_code == 404
    get_storage().put(f"images/{name}", b"\x89PNG fake", content_type="image/png")
    r = client.get(f"/api/images/{name}")
    assert r.status_code == 200
    assert r.content == b"\x89PNG fake"
    assert r.headers["content-type"] == "image/png"


@pytest.mark.parametrize(
    "name",
    ["..%2F..%2Fdocuments%2F1.pdf", "1-1.pdf", "1-1.PNG", "a-1.png", "1-1-XYZ.png", "12345678901-1.png", "1-1.png.png"],
)
def test_image_names_outside_the_pattern_are_404(client, name):
    assert client.get(f"/api/images/{name}").status_code == 404


def test_webp_images_get_their_media_type(client):
    get_storage().put("images/5-2-0123456789.webp", b"RIFFfake", content_type="image/webp")
    r = client.get("/api/images/5-2-0123456789.webp")
    assert (r.status_code, r.headers["content-type"]) == (200, "image/webp")


def test_upload_accepts_an_upper_case_extension(client, make_course):
    make_course()
    assert upload(client, make_pdf(), filename="EXAM.PDF").status_code == 202


def test_upload_needs_a_course_and_a_file(client, make_course):
    make_course()
    assert client.post("/api/documents", files={"file": ("exam.pdf", make_pdf(), "application/pdf")}).status_code == 422
    assert client.post("/api/documents", data={"course_code": "CS101"}).status_code == 422


def test_a_pdf_named_otherwise_is_refused_before_it_is_stored(client, make_course, db_session):
    from app.models import Document

    make_course()
    assert upload(client, make_pdf(), filename="exam.pdf.exe").status_code == 415
    assert db_session.query(Document).count() == 0


def test_an_empty_file_is_refused(client, make_course, db_session):
    from app.models import Document

    make_course()
    assert upload(client, b"").status_code == 422
    assert db_session.query(Document).count() == 0
