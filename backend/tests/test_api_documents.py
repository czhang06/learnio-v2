import fitz  # PyMuPDF
from sqlalchemy import func, select

from app.config import settings
from app.models import Document, Question, UsageEvent
from app.ingest import segmenter

QUESTIONS = [
    "Explain how recursion works using a small example.",
    "Describe the difference between a stack and a queue.",
    "Compare breadth first search with depth first search on graphs.",
]


def make_pdf(questions=QUESTIONS, style="{n}. {q}") -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    y = 72
    for n, q in enumerate(questions, start=1):
        page.insert_text((50, y), style.format(n=n, q=q), fontsize=10)
        y += 30
    data = doc.tobytes()
    doc.close()
    return data


def upload(client, data, *, filename="exam.pdf", course_code="CS101", **form):
    return client.post(
        "/api/documents",
        data={"course_code": course_code, **form},
        files={"file": (filename, data, "application/pdf")},
    )


def count(db_session, model):
    return db_session.scalar(select(func.count()).select_from(model))


def test_upload_stores_questions(client, make_course, db_session):
    make_course()
    r = upload(client, make_pdf())
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["question_count"] == 3
    assert body["status"] == "published"
    assert body["filename"] == "exam.pdf"
    assert count(db_session, Question) == 3


def test_uploaded_questions_are_listed_and_keyword_tagged(client, make_course):
    make_course(topics=("recursion", "graphs", "sorting"))
    upload(client, make_pdf())
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    assert len(items) == 3
    by_text = {q["text"]: q["topics"] for q in items}
    assert by_text[QUESTIONS[0]] == ["recursion"]
    assert by_text[QUESTIONS[1]] == []
    assert by_text[QUESTIONS[2]] == ["graphs"]


def test_question_n_style_is_parsed(client, make_course):
    make_course()
    r = upload(client, make_pdf(style="Question {n}: {q}"))
    assert r.json()["question_count"] == 3


def test_reupload_same_pdf_stores_no_new_questions(client, make_course, db_session):
    make_course()
    pdf = make_pdf()
    assert upload(client, pdf).json()["question_count"] == 3
    second = upload(client, pdf)
    assert second.status_code == 202
    assert second.json()["question_count"] == 0
    assert count(db_session, Question) == 3


def test_reupload_refreshes_layout_of_a_question_stored_flat(client, make_course, db_session):
    course = make_course()
    flat = "Consider the table below and name its key. CREATE TABLE t (a INT, b INT)"
    db_session.add(Question(course_id=course.id, text=flat, text_hash=segmenter.text_hash(flat)))
    db_session.commit()

    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((50, 72), "1. Consider the table below and name its key.", fontsize=10)
    page.insert_text((90, 90), "CREATE TABLE t", fontsize=10)
    page.insert_text((120, 104), "(a INT, b INT)", fontsize=10)
    r = upload(client, doc.tobytes())
    doc.close()

    assert r.json()["question_count"] == 0
    assert count(db_session, Question) == 1
    lines = db_session.scalar(select(Question.text)).split("\n")
    assert [line.strip() for line in lines] == [
        "Consider the table below and name its key.",
        "CREATE TABLE t",
        "(a INT, b INT)",
    ]
    indents = [len(line) - len(line.lstrip()) for line in lines]
    assert indents[0] == 0 < indents[1] < indents[2]


def test_overlapping_pdf_only_stores_new_questions(client, make_course, db_session):
    make_course()
    upload(client, make_pdf(QUESTIONS[:2]))
    r = upload(client, make_pdf(QUESTIONS))
    assert r.json()["question_count"] == 1
    assert count(db_session, Question) == 3


def test_same_questions_in_other_course_are_stored_again(client, make_course, db_session):
    make_course("A")
    make_course("B")
    pdf = make_pdf()
    assert upload(client, pdf, course_code="A").json()["question_count"] == 3
    assert upload(client, pdf, course_code="B").json()["question_count"] == 3
    assert count(db_session, Question) == 6


def test_upload_writes_document_and_usage_event(client, make_course, db_session):
    make_course()
    upload(client, make_pdf(), client_id="abc", kind="syllabus")
    doc = db_session.scalars(select(Document)).one()
    assert doc.kind == "syllabus"
    assert doc.question_count == 3
    event = db_session.scalars(select(UsageEvent)).one()
    assert (event.kind, event.client_id) == ("upload", "abc")


def test_pdf_without_questions_fails_with_a_message(client, make_course, db_session):
    make_course()
    r = upload(client, make_pdf(["just a plain sentence with no numbering"], style="{q}"))
    assert r.status_code == 202
    body = r.json()
    assert (body["status"], body["question_count"]) == ("failed", 0)
    assert "Question 3" in body["error"]
    doc = db_session.scalars(select(Document)).one()
    assert doc.status == "failed"


def test_pdf_with_one_unnumbered_problem_is_one_question(client, make_course):
    make_course()
    problem = [
        "A fair coin is tossed repeatedly until two heads in a row appear, and each toss",
        "is independent of the others. Let N be the number of tosses. Find the expected",
        "value of N, and the probability that N is even. Then find the variance of N.",
    ]
    body = upload(client, make_pdf(problem, style="{q}")).json()
    assert (body["status"], body["question_count"]) == ("published", 1)


def test_pdf_without_text_fails_with_a_message(client, make_course):
    make_course()
    body = upload(client, make_pdf([], style="{q}")).json()
    assert (body["status"], body["question_count"]) == ("failed", 0)
    assert "No questions found" in body["error"]


def test_non_pdf_filename_returns_415(client, make_course):
    make_course()
    r = upload(client, make_pdf(), filename="exam.txt")
    assert r.status_code == 415


def test_corrupt_pdf_returns_422(client, make_course, db_session):
    make_course()
    r = upload(client, b"this is definitely not a pdf", filename="broken.pdf")
    assert r.status_code == 422
    assert count(db_session, Question) == 0


def test_oversize_upload_returns_413(client, make_course, monkeypatch):
    make_course()
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    r = upload(client, make_pdf())
    assert r.status_code == 413


def test_unknown_course_returns_404(client):
    r = upload(client, make_pdf(), course_code="NOPE")
    assert r.status_code == 404
