"""Score question segmentation against the hand-labelled exams in data/golden/.

Each golden file names a PDF under data/ocw/ and lists its questions, each by a
phrase from its first lines (`start`) and one from its last lines (`end`).
Text is compared after Unicode normalization, lower-casing and collapsing
whitespace, so layout and ligatures do not matter.

A predicted question is correct when it contains one golden question's start
and end and no other golden question's start. Each golden question can be
matched once; anything else the segmenter returns counts against precision.
So a merged pair, a question cut in two, a repeated copy, or a cover page
taken for a question all lower the score.

A golden file may also list `running_headers`: text printed at the top or
bottom of its pages ("Recitation 15"). A question whose text includes one is
not counted as right, so a header left inside a question shows up.

A golden question may list `context`: one or more phrases from setup printed
before an earlier question that this one needs ("Consider the following loop
nest for Questions 8 - 14"). Questions are shown one at a time, so a question
counts as right only if each phrase is in its text or in the context shown
above it.

Files marked `"ocr": true` have an unreadable text layer and go through the
worker's OCR fallback. Without Tesseract's English model installed
(tesseract-ocr-eng) they are skipped, and the run says so.

    python bench/ingest_eval.py              # table + totals
    python bench/ingest_eval.py --json out   # also write results as JSON
    python bench/ingest_eval.py -v 6041      # show mistakes for matching files
"""

import argparse
import functools
import json
import re
import sys
import unicodedata
import warnings
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
warnings.filterwarnings("ignore", category=FutureWarning)  # PyMuPDF's fitz alias

from app.ingest.pdf_extract import extract_layout, extract_text  # noqa: E402,F401
from app.ingest.pipeline import IngestError, ocr_options, read_layout  # noqa: E402
from app.ingest.segmenter import segment_questions  # noqa: E402

GOLDEN = ROOT / "data" / "golden"
PDFS = ROOT / "data" / "ocw"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).strip().lower()


def segment(pdf: bytes) -> list[tuple[str, str]]:
    """The segmentation under test, the same steps the ingestion worker runs,
    OCR fallback included: (text, context shown above it) for each question.
    A PDF the worker would reject yields nothing."""
    try:
        layout, _ = read_layout(pdf)
    except IngestError:
        return []
    return [(q.text, q.context) for q in segment_questions(layout.text, [line.page for line in layout.lines])]


OCR_MISSING = "Tesseract's English model is not installed (apt install tesseract-ocr-eng, or set TESSDATA_PREFIX)"


def needs_missing_ocr(doc: dict) -> bool:
    """A golden file that can only be read by OCR, on a machine without it."""
    return bool(doc.get("ocr")) and ocr_options() is None


@functools.cache
def document_text(pdf: str, ocr: bool = False) -> str:
    """A golden file's PDF text, as labels are matched against: by OCR for
    files marked `"ocr": true`, from the text layer otherwise."""
    data = (PDFS / pdf).read_bytes()
    if not ocr:
        return extract_text(data)
    return extract_layout(data, ocr_options()).text


@dataclass
class DocResult:
    name: str
    split: str  # "dev": used while developing the segmenter; "heldout": only ever scored
    gold: int
    predicted: int
    correct: int
    merged: list[str] = field(default_factory=list)  # gold numbers sharing a piece with another start
    cut: list[str] = field(default_factory=list)  # start found but its end is not in that piece
    missed: list[str] = field(default_factory=list)  # start in no piece at all
    header: list[str] = field(default_factory=list)  # matched, but carries a running header
    no_context: list[str] = field(default_factory=list)  # matched, but without setup it needs from earlier
    extra: int = 0  # pieces that matched nothing

    @property
    def precision(self) -> float:
        return self.correct / self.predicted if self.predicted else 0.0

    @property
    def recall(self) -> float:
        return self.correct / self.gold if self.gold else 0.0


def score(
    name: str,
    gold: list[dict],
    pieces: list[str],
    split: str = "dev",
    headers: list[str] = (),
    contexts: list[str] | None = None,
) -> DocResult:
    starts = [norm(q["start"]) for q in gold]
    ends = [norm(q["end"]) for q in gold]
    texts = [norm(p) for p in pieces]
    shown = [norm(c) for c in contexts] if contexts is not None else [""] * len(pieces)
    needs = [
        [norm(c) for c in ([q["context"]] if isinstance(q.get("context"), str) else q.get("context", []))]
        for q in gold
    ]
    headers = [norm(h) for h in headers]
    result = DocResult(name=name, split=split, gold=len(gold), predicted=len(pieces), correct=0)
    matched_piece: set[int] = set()
    for i, q in enumerate(gold):
        holders = [j for j, t in enumerate(texts) if starts[i] in t]
        if not holders:
            result.missed.append(q["number"])
            continue
        hit = next(
            (
                j
                for j in holders
                if j not in matched_piece
                and ends[i] in texts[j][texts[j].index(starts[i]) :]
                and not any(starts[k] in texts[j] for k in range(len(gold)) if k != i)
            ),
            None,
        )
        if hit is not None and any(h in texts[hit] for h in headers):
            matched_piece.add(hit)
            result.header.append(q["number"])
        elif hit is not None and not all(c in shown[hit] + " " + texts[hit] for c in needs[i]):
            matched_piece.add(hit)
            result.no_context.append(q["number"])
        elif hit is not None:
            matched_piece.add(hit)
            result.correct += 1
        elif any(any(starts[k] in texts[j] for k in range(len(gold)) if k != i) for j in holders):
            result.merged.append(q["number"])
        else:
            result.cut.append(q["number"])
    result.extra = len(pieces) - len(matched_piece)
    return result


def run(pattern: str = "", skipped: list[str] | None = None) -> list[DocResult]:
    """Score every golden file whose name contains `pattern`. Files that need
    OCR on a machine without it are left out and named in `skipped`."""
    results = []
    for path in sorted(GOLDEN.glob("*.json")):
        if pattern not in path.stem:
            continue
        doc = json.loads(path.read_text())
        if needs_missing_ocr(doc):
            if skipped is not None:
                skipped.append(path.stem)
            continue
        found = segment((PDFS / doc["pdf"]).read_bytes())
        pieces, contexts = [text for text, _ in found], [context for _, context in found]
        results.append(
            score(
                path.stem,
                doc["questions"],
                pieces,
                doc.get("split", "dev"),
                doc.get("running_headers", []),
                contexts,
            )
        )
    return results


def totals(results: list[DocResult]) -> dict:
    gold = sum(r.gold for r in results)
    predicted = sum(r.predicted for r in results)
    correct = sum(r.correct for r in results)
    precision = correct / predicted if predicted else 0.0
    recall = correct / gold if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "documents": len(results),
        "gold": gold,
        "predicted": predicted,
        "correct": correct,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "documents_all_correct": sum(r.correct == r.gold == r.predicted for r in results),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pattern", nargs="?", default="", help="only golden files whose name contains this")
    parser.add_argument("--json", metavar="PATH", help="write per-document results and totals as JSON")
    parser.add_argument("-v", "--verbose", action="store_true", help="list merged, cut and missed questions")
    args = parser.parse_args()

    skipped: list[str] = []
    results = run(args.pattern, skipped)
    print(f"{'document':<20} {'gold':>4} {'found':>5} {'right':>5} {'prec':>5} {'recall':>6}  problems")
    for r in sorted(results, key=lambda r: (r.split != "dev", r.name)):
        problems = []
        if r.merged:
            problems.append(f"merged {','.join(r.merged)}")
        if r.cut:
            problems.append(f"cut {','.join(r.cut)}")
        if r.missed:
            problems.append(f"missed {','.join(r.missed)}")
        if r.header:
            problems.append(f"running header in {','.join(r.header)}")
        if r.no_context:
            problems.append(f"setup missing in {','.join(r.no_context)}")
        if r.extra:
            problems.append(f"{r.extra} extra")
        line = f"{r.name:<20} {r.gold:>4} {r.predicted:>5} {r.correct:>5} {r.precision:>5.0%} {r.recall:>6.0%}"
        print(line + ("  " + "; ".join(problems) if args.verbose or len(problems) <= 2 else f"  {len(problems)} kinds"))
    by_split = {"all": totals(results)}
    for split in ("dev", "heldout"):
        part = [r for r in results if r.split == split]
        if part:
            by_split[split] = totals(part)
    print()
    for name, t in by_split.items():
        print(
            f"{name:<8} {t['documents']:>2} documents, {t['gold']:>3} questions: found {t['predicted']}, "
            f"{t['correct']} right. precision {t['precision']:.1%}, recall {t['recall']:.1%}, F1 {t['f1']:.1%}; "
            f"{t['documents_all_correct']} documents fully right."
        )
    if skipped:
        print(f"\nskipped {len(skipped)} documents that need OCR ({', '.join(skipped)}): {OCR_MISSING}.")
    if args.json:
        Path(args.json).write_text(
            json.dumps({"totals": by_split, "documents": [asdict(r) for r in results]}, indent=2) + "\n"
        )


if __name__ == "__main__":
    main()
