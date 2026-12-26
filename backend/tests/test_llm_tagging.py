"""Topic tagging through Gemini, with the client faked (no network)."""

from types import SimpleNamespace

import pytest

from app.config import settings
from app.ingest import segmenter
from tests.test_api_documents import QUESTIONS, make_pdf, upload


@pytest.fixture
def gemini(monkeypatch):
    """gemini(reply) makes the fake model answer `reply` (a string) or raise it
    (an exception). Returns the list of prompts it was sent."""
    from google import genai

    monkeypatch.setattr(settings, "gemini_api_key", "fake-key")
    prompts = []

    def configure(reply):
        class FakeModels:
            def generate_content(self, model, contents):
                prompts.append(contents)
                if isinstance(reply, Exception):
                    raise reply
                return SimpleNamespace(text=reply)

        monkeypatch.setattr(genai, "Client", lambda api_key: SimpleNamespace(models=FakeModels()))
        return prompts

    return configure


def test_labels_are_limited_to_the_course_topics(gemini):
    prompts = gemini('[["graphs", "made-up"], []]')
    labels = segmenter.tag_topics_with_llm(["BFS on a graph", "Something"], ["graphs", "arrays"])
    assert labels == [["graphs"], []]
    assert '["graphs", "arrays"]' in prompts[0]


def test_a_reply_in_a_code_fence_is_understood(gemini):
    gemini('```json\n[["graphs"]]\n```')  # differs from what keywords would give
    assert segmenter.tag_topics_with_llm(["Reverse an array"], ["arrays", "graphs"]) == [["graphs"]]


@pytest.mark.parametrize("reply", ["Sorry, I can't help with that.", "", "42", "[1, 2]"])
def test_an_unusable_reply_falls_back_to_keywords(gemini, reply):
    gemini(reply)
    questions, topics = ["Sort these arrays", "Search the graphs"], ["arrays", "graphs"]
    expected = [segmenter.tag_topics_by_keyword(q, topics) for q in questions]
    assert expected == [["arrays"], ["graphs"]]
    assert segmenter.tag_topics_with_llm(questions, topics) == expected


def test_extra_rows_in_the_reply_are_dropped(gemini):
    gemini('[["arrays"], ["arrays"], ["arrays"]]')
    assert segmenter.tag_topics_with_llm(["Reverse an array"], ["arrays"]) == [["arrays"]]


@pytest.mark.xfail(
    strict=True,
    reason="BUG: if Gemini returns fewer label rows than questions, pipeline.stage_questions "
    "zips questions with labels and silently drops the unlabelled questions from the document.",
)
def test_a_short_reply_does_not_lose_questions(client, make_course, gemini):
    make_course(topics=("recursion", "graphs"))
    gemini('[["recursion"]]')  # one row for three questions
    body = upload(client, make_pdf()).json()
    assert body["status"] == "published"
    texts = [q["text"] for q in client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]]
    assert texts == QUESTIONS


@pytest.mark.xfail(
    strict=True,
    reason="BUG: an error from the Gemini call itself (quota, network, bad key) is not caught in "
    "tag_topics_with_llm, so the whole upload fails instead of falling back to keyword tagging.",
)
def test_a_gemini_outage_does_not_fail_the_upload(client, make_course, gemini):
    make_course(topics=("recursion", "graphs"))
    gemini(RuntimeError("429 RESOURCE_EXHAUSTED"))
    body = upload(client, make_pdf()).json()
    assert body["status"] == "published", body
    assert body["question_count"] == 3
