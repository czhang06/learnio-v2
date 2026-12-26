"""Edges of GET /api/questions paging that the basic tests do not reach."""

import pytest
from sqlalchemy import delete

from app.models import Question


def _get(client, **params):
    r = client.get("/api/questions", params={"course_code": "CS101", **params})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize(
    "params",
    [
        {"after": -1},
        {"after": "abc"},
        {"after": "1.5"},
        {"offset": -1},
        {"limit": 0},
        {"limit": -5},
        {"limit": "many"},
    ],
)
def test_invalid_paging_parameters_are_422_not_500(client, make_course, params):
    make_course()
    r = client.get("/api/questions", params={"course_code": "CS101", **params})
    assert r.status_code == 422


def test_course_code_is_required(client):
    assert client.get("/api/questions").status_code == 422


def test_cursor_on_an_empty_course(client, make_course):
    make_course()
    assert _get(client, after=0) == {"items": [], "next_cursor": None}


def test_cursor_past_the_last_question(client, make_course, add_questions):
    ids = add_questions(make_course(), 3)
    assert _get(client, after=ids[-1] + 1000) == {"items": [], "next_cursor": None}


def test_exact_page_boundary(client, make_course, add_questions):
    # 2 full pages: the second still reports a cursor (the API cannot know it
    # was the last without reading ahead), and following it gives an empty
    # page with no cursor, so a client's "load more" loop always ends.
    ids = add_questions(make_course(), 6)
    first = _get(client, limit=3)
    assert [q["id"] for q in first["items"]] == ids[:3]
    second = _get(client, limit=3, after=first["next_cursor"])
    assert [q["id"] for q in second["items"]] == ids[3:]
    assert second["next_cursor"] == ids[-1]
    assert _get(client, limit=3, after=second["next_cursor"]) == {"items": [], "next_cursor": None}


def test_exact_page_boundary_with_a_topic(client, make_course, add_questions):
    course = make_course(topics=("arrays", "graphs"))
    arrays = []
    for _ in range(4):  # interleave so topic ids are not contiguous
        arrays += add_questions(course, 1, topics=["arrays"])
        add_questions(course, 1, topics=["graphs"])
    first = _get(client, topic="arrays", limit=2)
    second = _get(client, topic="arrays", limit=2, after=first["next_cursor"])
    third = _get(client, topic="arrays", limit=2, after=second["next_cursor"])
    assert [q["id"] for q in first["items"] + second["items"]] == arrays
    assert third == {"items": [], "next_cursor": None}


def test_after_wins_over_offset(client, make_course, add_questions):
    ids = add_questions(make_course(), 6)
    page = _get(client, after=ids[1], offset=4, limit=2)
    assert [q["id"] for q in page["items"]] == ids[2:4]


def test_a_cursor_whose_question_was_deleted_still_resumes(client, make_course, add_questions, db_session):
    ids = add_questions(make_course(), 6)
    first = _get(client, limit=3)
    db_session.execute(delete(Question).where(Question.id == first["next_cursor"]))
    db_session.commit()
    assert [q["id"] for q in _get(client, limit=3, after=first["next_cursor"])["items"]] == ids[3:]


def test_a_topic_of_the_same_name_in_another_course_does_not_leak(client, make_course, add_questions):
    cs = make_course("CS101", topics=("graphs",))
    math = make_course("MATH200", topics=("graphs",))
    mine = add_questions(cs, 2, topics=["graphs"])
    add_questions(math, 3, topics=["graphs"])
    assert [q["id"] for q in _get(client, topic="graphs")["items"]] == mine
    assert [q["id"] for q in _get(client, topic="graphs", after=0)["items"]] == mine


def test_empty_topic_parameter_means_no_filter(client, make_course, add_questions):
    ids = add_questions(make_course(), 3)
    assert [q["id"] for q in _get(client, topic="")["items"]] == ids


def test_cursor_from_another_course_does_not_leak(client, make_course, add_questions):
    cs = make_course("CS101")
    math = make_course("MATH200")
    math_ids = add_questions(math, 3)
    cs_ids = add_questions(cs, 3)
    # A cursor below every CS id (a MATH question's id) gives CS questions only.
    assert [q["id"] for q in _get(client, after=math_ids[0])["items"]] == cs_ids
