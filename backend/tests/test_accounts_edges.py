"""Follow/unfollow, saved questions and the first-sign-in race, beyond the
happy paths in test_users.py."""

import threading

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import User, enrollments, saved_questions
from app.users.service import user_from_token
from tests.test_api_documents import make_pdf, upload


def _codes(client, headers):
    return [c["code"] for c in client.get("/api/me", headers=headers).json()["courses"]]


def test_unfollowing_a_course_you_do_not_follow_is_harmless(client, token, make_course):
    make_course("CS101")
    make_course("MATH200")
    me = token()
    client.put("/api/me/courses/MATH200", headers=me)
    assert client.delete("/api/me/courses/CS101", headers=me).status_code == 204
    assert client.delete("/api/me/courses/CS101", headers=me).status_code == 204
    assert _codes(client, me) == ["MATH200"]


def test_unfollowing_an_unknown_course_is_404(client, token):
    assert client.delete("/api/me/courses/NOPE", headers=token()).status_code == 404


def test_unfollowing_only_affects_the_caller(client, token, make_course):
    make_course("CS101")
    ada, bob = token("ada"), token("bob")
    client.put("/api/me/courses/CS101", headers=ada)
    client.put("/api/me/courses/CS101", headers=bob)
    client.delete("/api/me/courses/CS101", headers=ada)
    assert _codes(client, ada) == []
    assert _codes(client, bob) == ["CS101"]


def test_saved_list_is_newest_first(client, token, make_course, add_questions):
    q1, q2, q3 = add_questions(make_course(), 3)
    me = token()
    for q in (q2, q3, q1):
        client.put(f"/api/me/saved/{q}", headers=me)
    assert [q["id"] for q in client.get("/api/me/saved", headers=me).json()] == [q1, q3, q2]


def test_saving_again_keeps_the_original_position(client, token, make_course, add_questions):
    q1, q2 = add_questions(make_course(), 2)
    me = token()
    client.put(f"/api/me/saved/{q1}", headers=me)
    client.put(f"/api/me/saved/{q2}", headers=me)
    client.put(f"/api/me/saved/{q1}", headers=me)  # no-op, not a bump to the top
    assert [q["id"] for q in client.get("/api/me/saved", headers=me).json()] == [q2, q1]


def test_unsaving_something_never_saved_is_harmless(client, token):
    assert client.delete("/api/me/saved/12345", headers=token()).status_code == 204


def test_saved_filter_by_unknown_course_is_404(client, token):
    assert client.get("/api/me/saved", params={"course_code": "NOPE"}, headers=token()).status_code == 404


def test_saved_questions_carry_topics_and_images(client, token, make_course):
    make_course(topics=("recursion",))
    upload(client, make_pdf())
    first = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"][0]
    me = token()
    client.put(f"/api/me/saved/{first['id']}", headers=me)
    (saved,) = client.get("/api/me/saved", headers=me).json()
    assert saved == first


def test_a_question_retired_by_reprocessing_drops_out_of_saved_lists_and_attempts(client, token, make_course, db_session):
    # Reprocessing deletes questions the new split no longer produces. Users
    # may have saved them or have them in attempts: the delete must not fail on
    # those references, and their lists must not point at missing questions.
    from app.models import Question

    course = make_course()
    doc = upload(client, make_pdf()).json()
    stale = Question(course_id=course.id, document_id=doc["id"], text="2. An old fragment.", text_hash="stale")
    db_session.add(stale)
    db_session.commit()
    me = token()
    client.put(f"/api/me/saved/{stale.id}", headers=me)
    exam = client.post("/api/exams", json={"course_code": "CS101", "num_questions": 10}, headers=me).json()
    assert stale.id in {q["id"] for q in exam["questions"]}
    client.put(f"/api/attempts/{exam['attempt_id']}/answers/{stale.id}", json={"result": "wrong"}, headers=me)

    r = client.post(f"/api/documents/{doc['id']}/reprocess")
    assert r.status_code == 200 and r.json()["status"] == "published", r.text
    assert client.get("/api/me/saved", headers=me).json() == []
    attempt = client.get(f"/api/attempts/{exam['attempt_id']}", headers=me).json()
    assert stale.id not in {q["id"] for q in attempt["questions"]}
    assert len(attempt["questions"]) == len(exam["questions"]) - 1


def _run_together(n, fn):
    """Run fn(i) in n threads released at the same moment; re-raise any error."""
    barrier = threading.Barrier(n)
    results, errors = [None] * n, []

    def run(i):
        try:
            barrier.wait(timeout=10)
            results[i] = fn(i)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads), "a thread hung"
    assert errors == [], errors
    return results


def test_concurrent_first_sign_ins_create_one_user(engine, token, db_session):
    # Real threads and real transactions, unlike the patched race in
    # test_users.py: several first requests for a new account land together.
    bearer = token("swarm", "swarm@example.com")["Authorization"].split(" ", 1)[1]

    def sign_in(_):
        with Session(engine, expire_on_commit=False) as s:
            return user_from_token(s, bearer).id

    for _ in range(3):  # repeat to give the race several chances to interleave
        db_session.execute(text("DELETE FROM users"))
        db_session.commit()
        ids = _run_together(8, sign_in)
        assert len(set(ids)) == 1
        assert db_session.scalar(select(func.count()).select_from(User)) == 1


def test_concurrent_follows_and_saves_do_not_fail_or_duplicate(client, engine, token, make_course, add_questions, db_session):
    (q,) = add_questions(make_course(), 1)
    me = token()
    client.get("/api/me", headers=me)  # create the account first

    from fastapi.testclient import TestClient

    from app.main import app

    def follow_and_save(_):
        c = TestClient(app)
        return (c.put("/api/me/courses/CS101", headers=me).status_code, c.put(f"/api/me/saved/{q}", headers=me).status_code)

    assert set(_run_together(6, follow_and_save)) == {(204, 204)}
    assert db_session.scalar(select(func.count()).select_from(enrollments)) == 1
    assert db_session.scalar(select(func.count()).select_from(saved_questions)) == 1
