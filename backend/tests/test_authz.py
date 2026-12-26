"""Who may call what: admin-only endpoints, signed-in-only endpoints, and the
session tokens the frontend mints.

The route inventory test is the backstop: a new write endpoint added without
an admin or sign-in guard fails it until someone decides which it needs.
"""

import time
import warnings

import jwt
import pytest
from fastapi.routing import APIRoute
from sqlalchemy import select

from app.config import settings
from app.deps import require_admin, require_user
from app.main import app
from app.models import Document, User
from tests.test_api_documents import make_pdf, upload

SECRET = "test-secret-0123456789abcdef-0123456789"

# Write endpoints that anyone may call. Everything else that is not a GET must
# be guarded by require_admin or require_user.
PUBLIC_WRITES = {("POST", "/api/exams")}
# GET endpoints that must not be public.
ADMIN_READS = {("GET", "/api/documents/{document_id}/drafts")}


def _dependency_calls(dependant):
    for dep in dependant.dependencies:
        yield dep.call
        yield from _dependency_calls(dep)


def _api_routes(routes):
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        # Newer FastAPI wraps included routers instead of copying their routes.
        inner = getattr(route, "original_router", None) or getattr(route, "router", None)
        if inner is not None and inner is not app.router:
            yield from _api_routes(inner.routes)


def _routes():
    found = []
    for route in _api_routes(app.routes):
        for method in route.methods:
            found.append((method, route.path, set(_dependency_calls(route.dependant))))
    # Guard against the walk silently finding nothing (and every check passing).
    assert len(found) > 20, found
    return found


def test_every_write_endpoint_is_guarded():
    unguarded = [
        (method, path)
        for method, path, calls in _routes()
        if method != "GET"
        and (method, path) not in PUBLIC_WRITES
        and require_admin not in calls
        and require_user not in calls
    ]
    assert unguarded == [], "new write endpoint without require_admin/require_user; add a guard or list it"


def test_review_drafts_are_admin_only():
    calls = {(m, p): c for m, p, c in _routes()}
    for key in ADMIN_READS:
        assert require_admin in calls[key]


@pytest.fixture
def locked(monkeypatch):
    monkeypatch.setattr(settings, "admin_key", "s3cret")
    monkeypatch.setattr(settings, "admin_emails", "boss@example.com")


@pytest.fixture
def doc(client, make_course):
    """A published document (uploaded before the demo is locked)."""
    make_course()
    return upload(client, make_pdf()).json()


def _admin_calls(doc_id):
    pdf = {"file": ("exam.pdf", make_pdf(), "application/pdf")}
    return [
        ("POST", "/api/courses", {"json": {"code": "NEW1"}}),
        ("POST", "/api/documents", {"data": {"course_code": "CS101"}, "files": pdf}),
        ("GET", f"/api/documents/{doc_id}/drafts", {}),
        ("POST", f"/api/documents/{doc_id}/publish", {}),
        ("POST", f"/api/documents/{doc_id}/retry", {}),
        ("POST", f"/api/documents/{doc_id}/reprocess", {}),
        ("POST", "/api/admin/check", {}),
    ]


def test_locked_demo_refuses_every_admin_endpoint_to_guests_and_plain_users(client, doc, locked, token, db_session):
    for headers in ({}, {"X-Admin-Key": "wrong"}, {"X-Admin-Key": ""}, token("u", "user@example.com")):
        for method, path, kwargs in _admin_calls(doc["id"]):
            r = client.request(method, path, headers=headers, **kwargs)
            assert r.status_code == 403, (method, path, headers, r.text)
    # Nothing was written by the refused calls.
    assert [c["code"] for c in client.get("/api/courses").json()] == ["CS101"]
    assert db_session.scalars(select(Document)).one().status == "published"


def test_locked_demo_lets_the_key_and_admin_accounts_through(client, doc, locked, token):
    for headers in ({"X-Admin-Key": "s3cret"}, token("b", "boss@example.com")):
        for method, path, kwargs in _admin_calls(doc["id"]):
            r = client.request(method, path, headers=headers, **kwargs)
            assert r.status_code != 403, (method, path, headers, r.text)


def test_admin_emails_match_case_insensitively(client, locked, token):
    r = client.post("/api/courses", json={"code": "CS9"}, headers=token("b", "Boss@Example.COM"))
    assert r.status_code == 201
    assert client.get("/api/me", headers=token("b", "Boss@Example.COM")).json()["is_admin"] is True


def test_removing_an_admin_email_revokes_the_role_on_the_next_request(client, locked, token, monkeypatch, db_session):
    boss = token("b", "boss@example.com")
    assert client.get("/api/me", headers=boss).json()["is_admin"] is True
    monkeypatch.setattr(settings, "admin_emails", "")
    assert client.get("/api/me", headers=boss).json()["is_admin"] is False
    assert client.post("/api/courses", json={"code": "CS9"}, headers=boss).status_code == 403
    assert db_session.scalars(select(User.role).where(User.sub == "b")).one() == "user"


def test_a_role_claim_in_the_token_does_not_make_an_admin(client, locked, token):
    # Only ADMIN_EMAILS grants the role; a forged-looking claim is ignored.
    headers = token("u", "user@example.com", role="admin", is_admin=True)
    assert client.get("/api/me", headers=headers).json()["is_admin"] is False
    assert client.post("/api/courses", json={"code": "CS9"}, headers=headers).status_code == 403


USER_ENDPOINTS = [
    ("GET", "/api/me"),
    ("PUT", "/api/me/courses/CS101"),
    ("DELETE", "/api/me/courses/CS101"),
    ("GET", "/api/me/saved"),
    ("PUT", "/api/me/saved/1"),
    ("DELETE", "/api/me/saved/1"),
    ("GET", "/api/attempts"),
    ("GET", "/api/study-plan"),
    ("GET", "/api/attempts/1"),
    ("PUT", "/api/attempts/1/answers/1"),
    ("POST", "/api/attempts/1/submit"),
    ("POST", "/api/attempts/1/retry"),
]


@pytest.mark.parametrize("method,path", USER_ENDPOINTS)
def test_signed_in_endpoints_need_a_session(client, make_course, method, path):
    make_course()
    kwargs = {"json": {"result": "right"}} if "answers" in path else {}
    r = client.request(method, path, **kwargs)
    assert r.status_code == 401
    assert r.json()["detail"] == "Sign in to do this"


def test_every_signed_in_endpoint_is_in_the_list():
    guarded = {(m, p) for m, p, calls in _routes() if require_user in calls}
    listed = {(m, p) for m, p in USER_ENDPOINTS}
    # Compare by route shape, not concrete ids.
    shapes = {(m, p.replace("{code}", "CS101").replace("{question_id}", "1").replace("{attempt_id}", "1")) for m, p in guarded}
    assert shapes == listed


def _raw(payload, secret=SECRET, algorithm="HS256"):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # the test secret is short for HS512, which is the point
        return {"Authorization": "Bearer " + jwt.encode(payload, secret, algorithm=algorithm)}


def _claims(**overrides):
    claims = {"sub": "u1", "email": "a@example.com", "iss": "learnio-web", "aud": "learnio-api", "exp": int(time.time()) + 300}
    claims.update(overrides)
    return {k: v for k, v in claims.items() if v is not None}


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({"Authorization": "Basic dXNlcjpwYXNz"}, id="basic-scheme"),
        pytest.param({"Authorization": "Bearer"}, id="bearer-without-token"),
        pytest.param({"Authorization": "Bearer "}, id="bearer-blank-token"),
        pytest.param({"Authorization": "Token abc"}, id="other-scheme"),
    ],
)
def test_authorization_header_must_be_a_bearer_token(client, headers):
    assert client.get("/api/me", headers=headers).status_code == 401


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param(_raw(_claims(iss="someone-else")), id="wrong-issuer"),
        pytest.param(_raw(_claims(aud="other-api")), id="wrong-audience"),
        pytest.param(_raw(_claims(iss=None)), id="no-issuer"),
        pytest.param(_raw(_claims(aud=None)), id="no-audience"),
        pytest.param(_raw(_claims(sub=None)), id="no-subject"),
        pytest.param(_raw(_claims(exp=None)), id="no-expiry"),
        pytest.param(_raw(_claims(), algorithm="HS512"), id="other-hmac-algorithm"),
        pytest.param(_raw(_claims(), secret="x" * 40), id="wrong-secret"),
        pytest.param(_raw(_claims(nbf=int(time.time()) + 3600)), id="not-yet-valid"),
    ],
)
def test_tokens_with_bad_claims_are_rejected(client, headers, db_session):
    r = client.get("/api/me", headers=headers)
    assert r.status_code == 401, r.text
    assert db_session.scalars(select(User)).all() == []  # no account created


def test_unsigned_tokens_are_rejected(client, db_session):
    unsigned = jwt.encode(_claims(), key=None, algorithm="none")
    assert client.get("/api/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401
    assert db_session.scalars(select(User)).all() == []


def test_a_bad_token_is_refused_even_on_public_endpoints(client, make_course):
    # A broken session should surface (so the frontend signs in again) rather
    # than silently giving a guest exam.
    make_course()
    r = client.post("/api/exams", json={"course_code": "CS101"}, headers={"Authorization": "Bearer junk"})
    assert r.status_code == 401
