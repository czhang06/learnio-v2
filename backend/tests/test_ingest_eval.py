"""Keep the hand-labelled ingestion test set (data/golden/) and its scorer honest.

Slicing each exam's text exactly at its labelled questions must score 100%,
and merging, cutting or repeating a question must be caught. This fails when a
label drifts from the PDF text (a typo, or a start phrase that also appears
inside another question) or when a scorer change stops detecting mistakes.
"""

import importlib.util
import json
import warnings
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("ingest_eval", REPO / "bench" / "ingest_eval.py")
ingest_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ingest_eval)
norm = ingest_eval.norm

GOLDEN_FILES = sorted(ingest_eval.GOLDEN.glob("*.json"))


def test_there_is_a_test_set():
    assert len(GOLDEN_FILES) >= 15


def context_phrases(question: dict) -> list[str]:
    context = question.get("context", [])
    return [context] if isinstance(context, str) else context


@pytest.fixture(params=GOLDEN_FILES, ids=lambda p: p.stem)
def labelled(request):
    """(questions, the exam's text cut exactly at the labelled questions).

    The setup each question lists as `context` must be printed before it; it
    is kept on the request as the context shown with each piece."""
    doc = json.loads(request.param.read_text())
    if ingest_eval.needs_missing_ocr(doc):
        pytest.skip(f"needs OCR: {ingest_eval.OCR_MISSING}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        text = norm(ingest_eval.document_text(doc["pdf"], bool(doc.get("ocr"))))
    pieces, contexts, pos = [], [], 0
    for q in doc["questions"]:
        start = text.find(norm(q["start"]), pos)
        assert start >= 0, f"question {q['number']}: start phrase not found after the previous question"
        for phrase in context_phrases(q):
            assert 0 <= text.find(norm(phrase)) < start, f"question {q['number']}: context not printed before it"
        contexts.append(" ".join(norm(phrase) for phrase in context_phrases(q)))
        end = text.find(norm(q["end"]), start)
        assert end >= 0, f"question {q['number']}: end phrase not found after its start"
        pos = end + len(norm(q["end"]))
        pieces.append(text[start:pos])
    request.node.running_headers = doc.get("running_headers", [])
    request.node.contexts = contexts
    return doc["questions"], pieces


def test_exact_labels_score_perfectly(labelled, request):
    questions, pieces = labelled
    r = ingest_eval.score("doc", questions, pieces, contexts=request.node.contexts)
    assert (r.correct, r.predicted, r.extra) == (len(questions), len(questions), 0), r


def test_missing_setup_is_caught(labelled, request):
    questions, pieces = labelled
    needy = [i for i, q in enumerate(questions) if context_phrases(q)]
    if not needy:
        pytest.skip("no question needs earlier setup")
    r = ingest_eval.score("doc", questions, pieces)  # no context shown with any question
    assert r.correct == len(questions) - len(needy)
    assert r.no_context == [questions[i]["number"] for i in needy]


def test_a_running_header_left_in_a_question_is_caught(labelled, request):
    questions, pieces = labelled
    contexts = request.node.contexts
    headers = request.node.running_headers
    if not headers:
        pytest.skip("no running headers listed")
    for header in headers:  # the raw slices still hold the headers printed mid-question
        pieces = [p.replace(norm(header), "") for p in pieces]
    r = ingest_eval.score("doc", questions, pieces, headers=headers, contexts=contexts)
    assert (r.correct, r.header) == (len(questions), []), "a label phrase includes a running header"
    r = ingest_eval.score(
        "doc", questions, [pieces[0] + " " + headers[0] + " 2", *pieces[1:]], headers=headers, contexts=contexts
    )
    assert (r.correct, r.header, r.extra) == (len(questions) - 1, [questions[0]["number"]], 0)


def test_merged_questions_are_caught(labelled, request):
    questions, pieces = labelled
    if len(pieces) < 2:
        pytest.skip("one question")
    contexts = request.node.contexts
    r = ingest_eval.score("doc", questions, [pieces[0] + " " + pieces[1], *pieces[2:]], contexts=contexts[1:])
    assert r.correct == len(questions) - 2
    assert r.merged == [questions[0]["number"], questions[1]["number"]]


def test_a_question_cut_in_two_is_caught(labelled, request):
    questions, pieces = labelled
    contexts = request.node.contexts
    first = pieces[0]
    after_start = len(norm(questions[0]["start"]))
    before_end = len(first) - len(norm(questions[0]["end"]))
    if before_end <= after_start:
        pytest.skip("start and end phrases overlap")
    middle = (after_start + before_end) // 2
    r = ingest_eval.score(
        "doc", questions, [first[:middle], first[middle:], *pieces[1:]], contexts=[contexts[0], *contexts]
    )
    assert (r.correct, r.cut, r.extra) == (len(questions) - 1, [questions[0]["number"]], 2)


def test_a_repeated_copy_counts_against_precision(labelled, request):
    questions, pieces = labelled
    contexts = request.node.contexts
    r = ingest_eval.score("doc", questions, [*pieces, pieces[0]], contexts=[*contexts, contexts[0]])
    assert (r.correct, r.extra) == (len(questions), 1)


def test_totals():
    r = ingest_eval.DocResult(name="d", split="dev", gold=4, predicted=5, correct=3)
    t = ingest_eval.totals([r])
    assert (t["precision"], t["recall"], t["f1"]) == (0.6, 0.75, 0.667)
    assert ingest_eval.totals([]) == {
        "documents": 0, "gold": 0, "predicted": 0, "correct": 0,
        "precision": 0.0, "recall": 0.0, "f1": 0.0, "documents_all_correct": 0,
    }
