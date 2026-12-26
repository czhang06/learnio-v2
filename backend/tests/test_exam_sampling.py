"""Edge cases of exam sampling (guest and adaptive) and of attempts."""

from types import SimpleNamespace

import pytest

from app.exams import service


def _exam(client, headers=None, **body):
    r = client.post("/api/exams", json={"course_code": "CS101", "num_questions": 5, **body}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()


def _ids(exam):
    return [q["id"] for q in exam["questions"]]


@pytest.mark.parametrize("threshold", [0.0, 0.5, 0.999999999])
@pytest.mark.parametrize("signed_in", [False, True])
def test_sampling_wraps_around_without_duplicates(client, token, make_course, add_questions, monkeypatch, threshold, signed_in):
    # The guest sampler starts at a random point in `rand` order and wraps to
    # the start; at the extremes, all of one side comes from the wrap.
    ids = add_questions(make_course(), 8)
    real = service.random.random
    calls = {"n": 0}

    def first_fixed():
        calls["n"] += 1
        return threshold if calls["n"] == 1 else real()

    monkeypatch.setattr(service.random, "random", first_fixed)
    exam = _exam(client, token() if signed_in else None, num_questions=6)
    assert len(_ids(exam)) == 6 == len(set(_ids(exam)))
    assert set(_ids(exam)) <= set(ids)


@pytest.mark.parametrize("signed_in", [False, True])
def test_asking_for_more_than_the_course_has_returns_each_once(client, token, make_course, add_questions, signed_in):
    ids = add_questions(make_course(), 4)
    exam = _exam(client, token() if signed_in else None, num_questions=50)
    assert sorted(_ids(exam)) == ids


def test_adaptive_sampling_never_exceeds_the_pool(client, token, make_course, add_questions, monkeypatch):
    monkeypatch.setattr(service, "POOL", 5)
    add_questions(make_course(), 20)
    exam = _exam(client, token(), num_questions=3)
    assert len(set(_ids(exam))) == 3


def test_an_empty_topics_list_means_the_whole_course(client, make_course, add_questions):
    ids = add_questions(make_course(), 3)
    assert sorted(_ids(_exam(client, topics=[], num_questions=10))) == ids


def test_unknown_topics_give_an_empty_exam(client, token, make_course, add_questions):
    add_questions(make_course(), 3, topics=["arrays"])
    assert _exam(client, topics=["no-such-topic"])["questions"] == []


def test_a_signed_in_exam_with_nothing_to_ask_is_still_a_usable_attempt(client, token, make_course):
    make_course()
    me = token()
    exam = _exam(client, me, topics=["graphs"])
    assert exam["questions"] == [] and exam["attempt_id"] is not None
    aid = exam["attempt_id"]
    done = client.post(f"/api/attempts/{aid}/submit", headers=me).json()
    assert done["tally"] == {"right": 0, "wrong": 0, "skipped": 0, "unmarked": 0}
    assert client.post(f"/api/attempts/{aid}/retry", headers=me).status_code == 409


def test_topics_of_another_course_do_not_filter_this_one(client, make_course, add_questions):
    cs = make_course("CS101", topics=("arrays",))
    math = make_course("MATH200", topics=("matrices",))
    add_questions(cs, 3, topics=["arrays"])
    add_questions(math, 3, topics=["matrices"])
    assert _exam(client, topics=["matrices"])["questions"] == []


def test_weights_are_bounded_and_use_the_weakest_topic():
    t1, t2 = SimpleNamespace(id=1), SimpleNamespace(id=2)
    q = SimpleNamespace(id=9, topics=[t1, t2])
    assert service._weight(q, {1: 1.0, 2: 0.0}, set()) == pytest.approx(3.0)  # weakest of its topics wins
    assert service._weight(SimpleNamespace(id=9, topics=[t2]), {2: 0.0}, set()) == pytest.approx(0.2)  # floor
    assert service._weight(SimpleNamespace(id=9, topics=[]), {}, set()) == pytest.approx(1.0)
    assert service._weight(q, {1: 1.0}, {9}) == pytest.approx(3.0 * service.SEEN_WEIGHT)
    # Every weight is positive, so u ** (1 / w) is always defined.
    for weak in (0.0, 0.1, 0.25, 0.5, 0.9, 1.0):
        assert service._weight(SimpleNamespace(id=1, topics=[t1]), {1: weak}, set()) > 0


def test_weakness_ignores_skipped_and_unmarked_answers_and_other_users(client, token, make_course, add_questions, db_session):
    course = make_course(topics=("arrays", "graphs"))
    add_questions(course, 2, topics=["arrays"])
    add_questions(course, 2, topics=["graphs"])
    ada, bob = token("ada"), token("bob")
    exam = _exam(client, ada, num_questions=4)
    by_topic = {}
    for q in exam["questions"]:
        by_topic.setdefault(q["topics"][0], []).append(q["id"])
    aid = exam["attempt_id"]
    client.put(f"/api/attempts/{aid}/answers/{by_topic['arrays'][0]}", json={"result": "wrong"}, headers=ada)
    client.put(f"/api/attempts/{aid}/answers/{by_topic['arrays'][1]}", json={"result": "skipped"}, headers=ada)
    # graphs: left unmarked
    bob_exam = _exam(client, bob, num_questions=4)
    for qid in _ids(bob_exam):
        client.put(f"/api/attempts/{bob_exam['attempt_id']}/answers/{qid}", json={"result": "right"}, headers=bob)

    from app.models import Topic, User

    ada_user = db_session.query(User).filter_by(sub="ada").one()
    arrays = db_session.query(Topic).filter_by(name="arrays").one()
    weakness = service.topic_weakness(db_session, ada_user, course.id)
    assert weakness == {arrays.id: pytest.approx((1 + 1) / (1 + 2))}


def test_clearing_a_mark_removes_it_from_the_results(client, token, make_course, add_questions):
    add_questions(make_course(), 2, topics=["arrays"])
    me = token()
    exam = _exam(client, me, num_questions=2)
    aid, qid = exam["attempt_id"], _ids(exam)[0]
    client.put(f"/api/attempts/{aid}/answers/{qid}", json={"result": "wrong"}, headers=me)
    client.put(f"/api/attempts/{aid}/answers/{qid}", json={"result": None}, headers=me)
    attempt = client.get(f"/api/attempts/{aid}", headers=me).json()
    assert attempt["by_topic"] == []
    assert attempt["tally"]["unmarked"] == 2


def test_mark_body_is_required(client, token, make_course, add_questions):
    add_questions(make_course(), 1)
    me = token()
    exam = _exam(client, me, num_questions=1)
    url = f"/api/attempts/{exam['attempt_id']}/answers/{_ids(exam)[0]}"
    assert client.put(url, json={}, headers=me).status_code == 422
    assert client.put(url, headers=me).status_code == 422


def test_unknown_attempts_are_404(client, token):
    me = token()
    assert client.get("/api/attempts/999", headers=me).status_code == 404
    assert client.post("/api/attempts/999/submit", headers=me).status_code == 404
    assert client.post("/api/attempts/999/retry", headers=me).status_code == 404
    assert client.put("/api/attempts/999/answers/1", json={"result": "right"}, headers=me).status_code == 404


def test_another_users_attempt_cannot_be_submitted_or_retried(client, token, make_course, add_questions):
    add_questions(make_course(), 2)
    ada, bob = token("ada"), token("bob")
    exam = _exam(client, ada, num_questions=2)
    aid = exam["attempt_id"]
    client.put(f"/api/attempts/{aid}/answers/{_ids(exam)[0]}", json={"result": "wrong"}, headers=ada)
    assert client.post(f"/api/attempts/{aid}/submit", headers=bob).status_code == 404
    assert client.post(f"/api/attempts/{aid}/retry", headers=bob).status_code == 404
    assert client.get(f"/api/attempts/{aid}", headers=ada).json()["submitted_at"] is None


def test_history_limit_and_unknown_course(client, token, make_course, add_questions):
    add_questions(make_course(), 2)
    me = token()
    made = [_exam(client, me, num_questions=1)["attempt_id"] for _ in range(3)]
    assert [a["id"] for a in client.get("/api/attempts", params={"limit": 2}, headers=me).json()] == made[::-1][:2]
    assert client.get("/api/attempts", params={"limit": 0}, headers=me).status_code == 422
    assert client.get("/api/attempts", params={"limit": 101}, headers=me).status_code == 422
    assert client.get("/api/attempts", params={"course_code": "NOPE"}, headers=me).status_code == 404


def test_retry_keeps_the_original_topics_and_order(client, token, make_course, add_questions):
    add_questions(make_course(), 4, topics=["arrays"])
    me = token()
    exam = _exam(client, me, topics=["arrays"], num_questions=4)
    aid, ids = exam["attempt_id"], _ids(exam)
    for qid in ids:
        client.put(f"/api/attempts/{aid}/answers/{qid}", json={"result": "wrong"}, headers=me)
    again = client.post(f"/api/attempts/{aid}/retry", headers=me).json()
    assert _ids(again) == ids
    assert client.get(f"/api/attempts/{again['attempt_id']}", headers=me).json()["topics"] == ["arrays"]


def test_study_plan_counts_attempts_without_marks(client, token, make_course, add_questions):
    add_questions(make_course(), 2)
    me = token()
    _exam(client, me, num_questions=2)
    _exam(client, me, num_questions=2)
    assert client.get("/api/study-plan", headers=me).json() == [{"course_code": "CS101", "attempts": 2, "topics": []}]
