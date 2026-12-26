"""Split exam text into individual questions and tag topics.

Segmentation is rule-based so it is fast, free, and testable without network
access. Question bodies keep the line breaks and indentation of the source so
the frontend can lay out sub-parts and code the way the exam did; deduplication
hashes a whitespace-normalized copy, so layout never creates duplicates. Topic tagging uses Gemini when a key is configured and falls back to
keyword matching against the course's known topics otherwise.
"""

import hashlib
import json
import logging
import re
import unicodedata
from dataclasses import dataclass

from ..config import settings

log = logging.getLogger(__name__)

# A new question begins at the start of a line (or of a page: PDF extractors
# emit "\f" at page breaks, which "^" alone does not treat as a line start) with:
#   - a keyword heading: "Question 1", "Problem 2:" (separator optional)
#   - a bare number with a separator: "1." / "2)" / "3:"
#   - a bare number followed by a mark count: "4 (10 marks)"
# A plain number needs the separator or the mark count so that "2004" in a
# header line does not start a question. Any of these may be preceded by the
# question's marks, as many exams print them in the margin: "(10 points) 1.",
# "[9] 1.", "15 marks 1.". Those are captured so they stay with the question.
_LEADING_MARKS = (
    r"(?P<marks>"
    r"[\(\[][ \t]*\d{1,3}(?:[ \t]*(?:marks?|points?|pts?))?[ \t]*[\)\]]"
    r"|\d{1,3}[ \t]*(?:marks?|points?|pts?)\b"
    r")[ \t]*"
)
# A candidate heading at the start of a line (or page). Which candidates are
# real question boundaries is decided afterwards, from how they are numbered.
#   - "Quiz 2, Question 1" / "Quiz 5, Problem 3"           (two-level keyword)
#   - "Question 1", "Problem 2:", "Problem 3-1."           (keyword)
#   - "1 Team Problem:"                                     (number, then keyword)
#   - "1." / "2)" / "3:"                                    (number with separator)
#   - "4 (10 marks)", "1 (4+7=11 pts.)"                     (number, then mark count)
#   - "G1† ."                                               (dagger-marked extra problem)
#   - "2 Double Sums"                                       (number and a short title line)
# Any of these may follow a bullet ("• Question 1.").
_HEADING = re.compile(
    r"(?:^|\f)(?P<indent>[ \t\f]*)(?:[•●▪◦][ \t]*)?(?:" + _LEADING_MARKS + r")?(?:"
    r"quiz[ \t]*(?P<quiz>\d{1,2})[ \t]*,[ \t]*(?:question|problem)[ \t]*(?P<sub>\d{1,3})\b[ \t]*[\.\):,]?"
    r"|(?:question|problem)\s*(?P<kw>\d{1,3})(?:-(?P<kwsub>\d{1,3}))?\b[ \t]*[\.\):]?"
    r"|(?P<named>\d{1,3})[ \t]+(?:[a-z]+[ \t]+)?(?:question|problem)\b[ \t]*:?"
    r"|(?P<dot>\d{1,3})[\.\):](?=\s)"
    r"|(?P<pts>\d{1,3})(?=[ \t]*[\(\[][ \t]*\d+(?:[ \t]*\+[ \t]*\d+)*(?:[ \t]*=[ \t]*\d+)?[ \t]*(?:marks?|points?|pts?)\b)"
    r"|(?P<extra>[A-Z]\d{1,2})[ \t]*†[ \t]*[\.\):]"
    # A title: capitalized, short, alone on its line, not ending in a number
    # (which would make it a table row such as "1 True or False 40 10").
    r"|(?P<title>\d{1,2})[ \t]+(?=[A-Z][^\n]{2,58}$)(?![^\n]*\d[ \t]*$)"
    r")",
    re.IGNORECASE | re.MULTILINE,
)
# Credit lines: "Textbook problems are courtesy of Athena Scientific, and are
# used with permission.", figure credits such as "Image by MIT OpenCourseWare."
# and OpenCourseWare's note "This course makes use of Athena, MIT's UNIX-based
# computing environment. OCW does not provide access to this environment."
_CREDIT_LINE = re.compile(
    r"^[^\n]*\bare\s+used\s+with\s+permission\b[^\n]*$|^[ \t]*Image\s+by\s+MIT\s+OpenCourseWare\.?[ \t]*$"
    r"|^[^\n]*\bOCW\s+does\s+not\s+provide\s+access\s+to\s+this\s+environment\b[^\n]*$",
    re.IGNORECASE | re.MULTILINE,
)
_MARK_COUNT = re.compile(r"(\d{1,3})[ \t]*(marks?|points?|pts?)", re.IGNORECASE)
# Running headers and footers repeated on every page: "MATH 302 Page 3 of 12".
_PAGE_LINE = re.compile(r"^[^\n]*\bpage\s+\d+\s+of\s+\d+\b[^\n]*$", re.IGNORECASE | re.MULTILINE)
# Numbered items that are exam instructions rather than questions: the
# university's rules for formal examinations on the cover page, and the usual
# "answer all questions" notes. Only unmarked items are dropped, so a real
# question that happens to use one of these phrases survives if it has marks.
# Words are joined by \s+ because PDFs often space them with non-breaking spaces.
_INSTRUCTION = re.compile(
    r"\bcandidates?\b.{0,200}?\b(?:invigilators?|examination\s+room|examiners?|AMS\s+card|"
    r"library\s+card|examination\s+(?:material|papers?|rules)|dishonest)"
    r"|\bsmoking\s+is\s+not\s+permitted\b"
    r"|\banswer\s+all\s+(?:the\s+)?questions\b"
    r"|\bwrite\s+your\s+(?:name|student)"
    r"|\byou\s+have\s+\d+\s+minutes\b"
    r"|\bpoint\s+form\b",
    re.IGNORECASE | re.DOTALL,
)
_TEAR_OFF = re.compile(r"\btear[\s-]*off\b", re.IGNORECASE)
_NAME_ONLY = re.compile(r"\bwrite\s+your\s+name\b|^\W*(?:\w+\W+){0,3}your\s+name\s+and\b", re.IGNORECASE | re.MULTILINE)
_MARKS_ANYWHERE = re.compile(r"[\(\[\{]\s*\d{1,3}\s*(?:marks?|points?|pts?)\b", re.IGNORECASE)
# Sign-offs after the last question: "--- The End ---", "Good luck!".
_SIGN_OFF = re.compile(
    r"(?:\s*(?:-{2,}\s*(?:the\s+)?end(?:\s+of\s+\w+)?\s*-{2,}|good\s+luck[!.]*"
    r"|end\s+of\s+(?:the\s+)?(?:quiz|exam|test)(?:[ \t]+[IVX\d]{1,4})?[ \t]*[!.]*))+\s*$",
    re.IGNORECASE,
)
_MIN_CHARS = 25

# Running headers and footers: a line at the top or bottom of most pages that
# is the same on each once its numbers are ignored ("Recitation 15 4",
# "6.006 Quiz 1 Name", a bare page number). A line counts only if it has a
# word of two letters or more, or is a page number that keeps step with the
# pages, so a sum limit ("k=1") or a number in a table that happens to sit at
# the edge of several pages is never taken for a footer.
_HEADER_DEPTH = 4  # header lines stacked at one edge of a page, at most
_HEADER_WORD = re.compile(r"[a-z]{2}")
_PAGE_NUMBER = re.compile(r"^[^\w#]*(?:page[ \t]*)?#(?:[ \t]*(?:of|/)[ \t]*#)?[^\w#]*$")
_NUMBER = re.compile(r"\d+")
_LIST_ITEM = re.compile(r"^[ \t]*\d{1,3}[\.\):](?:\s|$)")
# "Problem 2" alone at the top of a page is the problem's heading, not a
# header whose number changes like a page number's: it is a header only if
# the same number is repeated ("Problem 2" again over its second page).
_KEYWORD_LINE = re.compile(r"^[ \t]*(?:Problem|Question|Exercise)[ \t]+\d+[ \t]*[:.]?[ \t]*$", re.I)


def _header_key(line: str) -> str:
    """A line's text with its numbers ignored. A page number at either end is
    dropped as well, since books put it outside: "2 Problem Set 1" on left
    pages and "Problem Set 1 3" on right ones are the same header."""
    key = _NUMBER.sub("#", normalize(line).lower())
    if re.match(r"# .*[a-z]", key):
        key = key[2:]
    else:
        key = re.sub(r"(?<=[a-z] #) #$|(?<=[a-z]:) #$", "", key)  # "Problem Set 1 3", "Your name: 3"
    if _HEADER_WORD.search(key):
        # Word order is ignored too: facing pages may print the same fields
        # the other way round ("2 Your name: Quiz 1" and "Quiz 1 Your name: 3").
        key = " ".join(sorted(key.split()))
    return key


def running_header_lines(lines: list[str], pages: list[int]) -> set[int]:
    """Indexes of the lines that are running headers or footers.

    `pages` gives the page of each line. Each page's outermost lines are
    peeled from the top and the bottom, a layer at a time: a line goes when
    its text, with numbers ignored, is at the edge of at least half the pages
    with text (and of two pages or more). A numbered item ("12. 55n") is never
    a header, since list items can run across a page break.
    """
    by_page: dict[int, list[int]] = {}
    for i, (line, page) in enumerate(zip(lines, pages)):
        if line.strip():
            by_page.setdefault(page, []).append(i)
    need = max(2, (len(by_page) + 1) // 2)
    keys = {i: _header_key(lines[i]) for ids in by_page.values() for i in ids}
    eligible = set()
    for i, k in keys.items():
        if _LIST_ITEM.match(lines[i]):
            continue
        if _KEYWORD_LINE.match(lines[i]):
            keys[i] = normalize(lines[i]).lower()
        number = _NUMBER.search(lines[i])
        if number and _PAGE_NUMBER.match(k):
            # A page number must keep step with the pages, so a stray number
            # in a table or diagram at the edge of a page never matches it.
            keys[i] = f"{k}@{int(number[0]) - pages[i]}"
            eligible.add(i)
        elif _HEADER_WORD.search(k):
            eligible.add(i)
    found: set[int] = set()
    seen: dict[str, set[int]] = {}  # pages each text has been at the edge of
    edges = {page: [0, len(ids)] for page, ids in by_page.items()}  # unpeeled range per page
    for _ in range(_HEADER_DEPTH):
        layer: dict[int, list[int]] = {}
        for page, ids in by_page.items():
            lo, hi = edges[page]
            outer = {ids[lo], ids[hi - 1]} if lo < hi else set()
            layer[page] = [i for i in outer if i in eligible]
            for i in layer[page]:
                seen.setdefault(keys[i], set()).add(page)
        peeled = False
        for page, ids in by_page.items():
            lo, hi = edges[page]
            for i in layer[page]:
                if len(seen[keys[i]]) >= need:
                    found.add(i)
                    peeled = True
                    if i == ids[lo]:
                        lo += 1
                    elif i == ids[hi - 1]:
                        hi -= 1
            edges[page] = [lo, hi]
        if not peeled:
            break
    return found | _title_headers(lines, by_page, edges, found)


_TITLE_LINES = 6  # lines at the top of the first page that may hold the document's title


def _names_title(words: list[str], title: list[str]) -> bool:
    """Whether `words` are the start or end of a title line and make up at
    least half of it: "Recitation 13" of "Problems for Recitation 13", but not
    "brief justification." of a sentence that happens to end that way."""
    n = len(words)
    return 2 * n >= len(title) and (title[:n] == words or title[-n:] == words)


def _title_headers(lines: list[str], by_page: dict[int, list[int]], edges, found: set[int]) -> set[int]:
    """Headers that appear only once because the document has a single inner
    page: a line at the edge of a later page that repeats the document's own
    title, with a page number at either end ("Recitation 13 2" under the
    title "Problems for Recitation 13", "Problem Set 7" and a "2" beside it).
    """
    if len(by_page) < 2:
        return set()
    pages = sorted(by_page)
    titles = [
        normalize(lines[i]).lower().split()
        for i in by_page[pages[0]][:_TITLE_LINES]
        if i not in found and not _HEADING.match(lines[i])
    ]
    out: set[int] = set()
    for page in pages[1:]:
        ids = by_page[page]
        lo, hi = edges[page]
        edge = [i for i in ids[lo : lo + 2] + ids[max(lo + 2, hi - 2) : hi] if not _LIST_ITEM.match(lines[i])]
        for i in edge:
            words = normalize(lines[i]).lower().split()
            if words and words[0] in (str(page), str(page + 1)):
                words = words[1:]
            elif words and words[-1] in (str(page), str(page + 1)):
                words = words[:-1]
            text = " ".join(words)
            if len(words) >= 2 and _HEADER_WORD.search(text) and any(_names_title(words, t) for t in titles):
                out.add(i)
                # The page number printed on a line of its own beside it.
                for j in (ids[ids.index(i) - 1] if ids.index(i) else None, ids[ids.index(i) + 1] if ids.index(i) + 1 < len(ids) else None):
                    if j is not None and normalize(lines[j]) in (str(page), str(page + 1)):
                        out.add(j)
    return out


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def clean_layout(text: str, hang: int | None = None) -> str:
    """Tidy a question body while keeping its line breaks and indentation.

    The first line follows the question number, so it carries no indentation
    of its own. `hang` is the column that first line started at; the remaining
    lines are shifted left by at most that much, which undoes a hanging indent
    under the number without flattening code or sub-parts that sit deeper.
    With no `hang`, they shift until the shallowest one sits at the margin.
    """
    lines = [line.rstrip() for line in text.replace("\f", "\n").expandtabs(4).split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return ""
    rest = lines[1:]
    shift = min((len(line) - len(line.lstrip()) for line in rest if line), default=0)
    if hang is not None:
        shift = min(shift, hang)
    out = [lines[0].lstrip()]
    for line in rest:
        line = line[shift:]
        if line or out[-1]:  # collapse runs of blank lines (answer space) to one
            out.append(line)
    return "\n".join(out)


def text_hash(text: str) -> str:
    return hashlib.sha256(normalize(text).lower().encode()).hexdigest()


def _join_marks_line(body: str) -> str:
    """Join a question's text to a mark count left alone on the first line.

    "7. [6 points]: Suggest a solution..." is printed on one line, but the
    extractor can put the text a little lower, as a line of its own that
    keeps the column it started at, far right of the lines that follow. The
    text goes back after the marks. A line no deeper than the rest (options
    "A. True / False", code), a part "(a) [8 pts] ..." and a stray symbol of
    a formula stay where they are.
    """
    lines = body.split("\n")
    if len(lines) < 3 or not _BODY_MARKS.fullmatch(lines[0]) or not lines[1].strip():
        return body
    rest = [len(line) - len(line.lstrip()) for line in lines[2:] if line.strip()]
    deeper = len(lines[1]) - len(lines[1].lstrip()) - min(rest, default=0)
    if not rest or deeper < _SETUP_OUTDENT or _ITEM_LABEL.match(lines[1]) or not re.search(r"[A-Za-z]{3}", lines[1]):
        return body
    return "\n".join([lines[0].rstrip() + " " + lines[1].strip(), *lines[2:]])


def _text_above_marks(raw: str, h: "_Heading", floor: int) -> int | None:
    """Where a question's first line starts when the extractor put it above
    the heading: "10. [6 points]:" alone on its line, the line before it far
    right of the heading's column and stopping mid-sentence, and the line
    after it carrying on that sentence in lower case. That is "10. [6
    points]: Ben proposes ... use chroot() to / run each service ..." printed
    as one paragraph. Returns None when the text sits where it should.
    """
    end = raw.find("\n", h.body_start)
    if h.match["marks"] and "\n" in raw[h.match.end() : h.body_start]:
        after = h.body_start  # the marks were part of the heading
    elif end > 0 and _BODY_MARKS.fullmatch(raw[h.body_start : end].rstrip()):
        after = re.compile(r"\s*").match(raw, end).end()
    else:
        return None
    if not re.match(r"[a-z]", raw[after : after + 1]):
        return None
    top = max(raw.rfind("\n", 0, h.match.start()), raw.rfind("\f", 0, h.match.start())) + 1
    if top <= floor:
        return None
    above = max(raw.rfind("\n", 0, top - 1), raw.rfind("\f", 0, top - 1)) + 1
    line = raw[max(above, floor) : top - 1]
    if (
        len(line) - len(line.lstrip()) < h.indent + _SETUP_OUTDENT
        or not re.search(r"[A-Za-z]{3}", line)
        or re.search(r"[.?!:;)]\s*$", line)
    ):
        return None
    return max(above, floor)


def _marks_prefix(marks: str | None) -> str:
    """Restate margin marks the way a question body conventionally opens."""
    if not marks:
        return ""
    count = _MARK_COUNT.search(marks)
    if count:
        return "(" + count.group(1) + " " + count.group(2).lower() + ") "
    return marks.strip() + " "  # "[9]": a count with no unit, kept as printed


@dataclass
class _Heading:
    match: re.Match
    family: str  # "keyword" | "dot" | "pts" | "title" | "extra"
    number: tuple[int, ...]
    indent: int
    body_start: int = 0  # after the heading and the whitespace following it
    body: str = ""  # text up to the next candidate, used for filtering


def _candidates(raw: str) -> list[_Heading]:
    found = []
    for m in _HEADING.finditer(raw):
        if m["quiz"]:
            family, number = "keyword", (int(m["quiz"]), int(m["sub"]))
        elif m["kw"]:
            family, number = "keyword", (int(m["kw"]), int(m["kwsub"])) if m["kwsub"] else (int(m["kw"]),)
        elif m["named"]:
            family, number = "keyword", (int(m["named"]),)
        elif m["extra"]:
            family, number = "extra", (int(m["extra"][1:]),)
        elif m["dot"]:
            family, number = "dot", (int(m["dot"]),)
        elif m["title"]:
            family, number = "title", (int(m["title"]),)
        else:
            family, number = "pts", (int(m["pts"]),)
        indent = len(m["indent"].replace("\f", "").expandtabs(4))
        # The whitespace after a heading is skipped here, not matched by the
        # pattern, so a heading on the very next line is still found.
        body_start = re.compile(r"\s*").match(raw, m.end()).end()
        found.append(_Heading(m, family, number, indent, body_start))
    for i, h in enumerate(found):
        end = found[i + 1].match.start() if i + 1 < len(found) else len(raw)
        h.body = raw[h.body_start : max(end, h.body_start)]
    return found


def _follows(prev: tuple[int, ...], nxt: tuple[int, ...]) -> bool:
    """Whether `nxt` is the heading number that comes right after `prev`."""
    if len(prev) != len(nxt):
        return False
    if prev[:-1] == nxt[:-1] and nxt[-1] == prev[-1] + 1:
        return True
    return len(nxt) == 2 and nxt[0] == prev[0] + 1 and nxt[1] <= 1  # "Quiz 2, Question 1" after Quiz 1


def _longest_chain(heads: list[_Heading]) -> list[_Heading]:
    """Longest run of headings numbered 1, 2, 3... in order, skipping strays.

    Between equally long runs, a heading follows one at its own column: in
    "3. [15 points]: ... the following four queries, 1. SELECT ... 4. SELECT
    ..." and then "4. [5 points]:", question 5 continues from the second 4.
    """
    best: list[int] = []
    back: list[int] = []
    for i, h in enumerate(heads):
        best.append(1)
        back.append(-1)
        for j in range(i):
            if not _follows(heads[j].number, h.number):
                continue
            aligned = heads[j].indent == h.indent
            if best[j] + 1 > best[i] or (
                best[j] + 1 == best[i] and aligned and heads[back[i]].indent != h.indent
            ):
                best[i], back[i] = best[j] + 1, j
    if not heads:
        return []
    i = max(range(len(heads)), key=lambda k: (best[k], -k))
    chain = []
    while i >= 0:
        chain.append(heads[i])
        i = back[i]
    return chain[::-1]


def _groups(heads: list[_Heading]) -> list[list[_Heading]]:
    """Headings of one style. Keyword headings form one group per numbering
    depth; numbered ones are also split by indentation, so a list nested
    inside a question does not join the questions' own numbering."""
    groups: dict[tuple, list[_Heading]] = {}
    for h in heads:
        if h.family == "keyword":
            key: tuple = (h.family, len(h.number))
        else:
            column = next((c for (f, c) in groups if f == h.family and abs(c - h.indent) <= 2), h.indent)
            key = (h.family, column)
        groups.setdefault(key, []).append(h)
    return list(groups.values())


_THIN = 20  # characters: the typical body of a numbered code line ("4. p = malloc(48);")


def _thin(chain: list[_Heading]) -> bool:
    """Whether a run is numbered lines of a listing rather than questions:
    most of its items hold less than a short sentence. Questions, even short
    ones, carry their marks and a sentence each."""
    if len(chain) < 3:
        return False
    sizes = sorted(len(normalize(h.body)) for h in chain)
    return sizes[len(sizes) // 2] < _THIN


def _outer_problems(groups, chains, group, chain):
    """Prefer titled problems over the numbered parts nested inside them.

    A sheet such as "1 A Protocol for College Admission" followed by parts
    "1.", "2.", ... has one question, but its parts outnumber its titles, and
    with a single problem no restart can give them away. When a title or
    keyword group starts at 1, sits further left than the chosen run, and
    either begins before it or has at least two problems (a sheet can open
    with a numbered list of instructions before problem 1), the run is nested
    inside those problems and the outer group holds the questions. Only titles and keyword headings
    qualify: a bare "1." further left is as likely to be a stray as an outline.
    """
    # The first part's column: later two-digit numbers ("10.") are often
    # right-aligned a column further left.
    indent = chain[0].indent
    for outer in groups:
        if outer is group or outer[0].family not in ("title", "keyword"):
            continue
        outer_chain = chains[id(outer)]
        if (
            outer_chain[0].number[-1] == 1
            and max(h.indent for h in outer_chain) + 2 <= indent
            and (outer_chain[0].match.start() < chain[0].match.start() or len(outer_chain) >= 2)
        ):
            return outer, outer_chain
    return group, chain


def _is_instruction(h: _Heading) -> bool:
    body = h.body
    if _NAME_ONLY.search(body) and len(normalize(body)) < 200:
        return True  # "Write your name on every page", even when it carries a point
    return not h.match["marks"] and bool(_INSTRUCTION.search(body)) and not _MARKS_ANYWHERE.search(body)


def _opening(text: str) -> str:
    return normalize(text).lower()[:80]


@dataclass
class Segment:
    """One question found in a document.

    `first` and `end` are line indexes into the document text (end exclusive),
    covering the question from its setup or heading to its last line of
    content, so a caller with each line's position on the page can find the
    question in the PDF. `context` is setup printed before an earlier question
    that this one depends on too ("Consider the following loop nest for
    Questions 8 - 14" and its code): questions are shown one at a time, so it
    is shown above the question. `context_lines` are its line ranges.
    """

    text: str
    first: int
    end: int
    context: str = ""
    context_lines: tuple[tuple[int, int], ...] = ()


def split_questions(raw: str, pages: list[int] | None = None) -> list[str]:
    """Split exam text into question bodies (see `segment_questions`)."""
    return [q.text for q in segment_questions(raw, pages)]


def split_questions_with_lines(raw: str, pages: list[int] | None = None) -> list[tuple[str, int, int]]:
    """(body, first line, end line) for each question (see `segment_questions`)."""
    return [(q.text, q.first, q.end) for q in segment_questions(raw, pages)]


def segment_questions(raw: str, pages: list[int] | None = None) -> list[Segment]:
    """Split exam text into questions.

    Every line that could start a question is a candidate. Candidates are
    grouped by style, and the group whose numbers run 1, 2, 3... furthest is
    taken as the questions, preferring explicit "Problem"/"Question" headings.
    Numbered lists inside a question restart at 1, so they cannot outrun the
    questions' own numbering. A later run that repeats earlier questions (an
    answer booklet copy) or carries almost no text (tear-off sheets) is cut.

    `pages`, the page of each line, lets running headers and footers be found
    and left out of the questions. The line numbers returned are unchanged.
    """
    raw = _CREDIT_LINE.sub("", _PAGE_LINE.sub("", raw))
    lines = raw.split("\n")
    headers = running_header_lines(lines, pages) if pages is not None and len(pages) == len(lines) else set()
    if headers:
        raw = "\n".join("" if i in headers else line for i, line in enumerate(lines))
    heads = [h for h in _candidates(raw) if not _is_instruction(h)]
    # Problems marked with a dagger ("G1†.", graduate-only problems in some
    # problem sets) are questions in their own right, numbered apart from the rest.
    extras = [h for h in heads if h.family == "extra"]
    heads = [h for h in heads if h.family != "extra"]
    if not heads:
        heads, extras = extras, []
    if not heads:
        return [Segment(*q) for q in _whole_sheet(raw)]
    groups = _groups(heads)
    chains = {id(g): _longest_chain(g) for g in groups}
    group = max(
        groups,
        key=lambda g: (
            g[0].family == "keyword" and len(chains[id(g)]) >= 2,
            not _thin(chains[id(g)]),
            len(chains[id(g)]),
            g[0].family == "keyword",
            -min(h.indent for h in g),
            -g[0].match.start(),
        ),
    )
    chain = chains[id(group)]
    group, chain = _outer_problems(groups, chains, group, chain)

    # Runs of the same style outside the main chain: further sections are
    # kept, repeated or near-empty ones end the question before them.
    kept, cuts = list(chain), []
    openings = {_opening(h.body) for h in chain}
    rest = [h for h in group if h.match.start() < chain[0].match.start() or h.match.start() > chain[-1].match.start()]
    run: list[_Heading] = []
    for h in [*rest, None]:
        if h is not None and run and _follows(run[-1].number, h.number) and (
            (run[-1].match.start() < chain[0].match.start()) == (h.match.start() < chain[0].match.start())
        ):
            run.append(h)
            continue
        if len(run) >= 2:
            repeated = any(_opening(r.body) in openings for r in run)
            thin = sum(len(normalize(_before_back_matter(r.body))) for r in run) / len(run) < 40 or any(
                _TEAR_OFF.search(r.body) for r in run
            )
            # Headings after a tear-off sheet or scratch paper are copies on
            # those pages ("Problem 1, Part B" beside a diagram), not questions.
            after_back = run[0].match.start() > chain[-1].match.start() and bool(
                _BACK_MATTER.search(raw, chain[-1].match.start(), run[0].match.start())
            )
            if repeated or thin or after_back:
                cuts.append(run[0].match.start())
            else:
                kept.extend(run)
                openings |= {_opening(r.body) for r in run}
        run = [h] if h is not None else []
    kept.extend(h for h in extras if h.match.start() > chain[0].match.start())
    kept.sort(key=lambda h: h.match.start())
    feedback = _FEEDBACK_SECTION.search(raw, chain[0].match.start())
    if feedback and any(h.match.start() < feedback.start() for h in kept):
        kept = [h for h in kept if h.match.start() < feedback.start()]
        cuts.append(feedback.start())
    stops = sorted([h.match.start() for h in kept] + cuts)
    ends = [_content_end(raw, h.body_start, next((s for s in stops if s > h.match.start()), len(raw))) for h in kept]
    setups = _setups(raw, kept, ends)
    lifted = {}  # question -> start of its first line, printed above its heading
    for k in range(1, len(kept)):
        if k not in setups:
            above = _text_above_marks(raw, kept[k], kept[k - 1].body_start)
            if above is not None:
                lifted[k] = above
                ends[k - 1] = _content_end(raw, kept[k - 1].body_start, min(ends[k - 1], above))
    scopes = _lead_ins(raw, kept, ends, setups)
    for k, setup in setups.items():  # a setup is cut from the end of the question before it
        if k > 0:
            ends[k - 1] = _content_end(raw, kept[k - 1].body_start, min(ends[k - 1], setup))
    groups = _short_item_groups(raw, kept, ends, setups)

    def without_headers(text: str, begin: int) -> str:
        if not headers:  # drop the header lines rather than leave a gap where they were
            return text
        top = raw.count("\n", 0, begin)
        return "\n".join(line for k, line in enumerate(text.split("\n")) if top + k not in headers)

    setup_texts = {j: clean_layout(without_headers(raw[a : kept[j].match.start()], a)) for j, a in setups.items()}
    shared = _shared_setups(kept, setups, scopes, setup_texts, groups)

    questions: list[Segment] = []
    for k, h in enumerate(kept):
        if k in groups and groups[k] < 0:
            continue  # merged into the question before it
        start, m, begin, end = h.match.start(), h.match, h.body_start, ends[k]
        if k in groups:  # a setup followed by one-line items: one question, numbers kept
            end = ends[groups[k]]
            body = clean_layout(without_headers(raw[start:end], start))
        else:
            hang = begin - (max(raw.rfind("\n", 0, begin), raw.rfind("\f", 0, begin)) + 1)
            body = clean_layout(_SIGN_OFF.sub("", without_headers(raw[begin:end], begin)), hang)
            body = re.sub(r"^[,;:]\s*", "", body)  # "Quiz 1, Question 1, Rules": drop the joining comma
            body = _marks_prefix(m["marks"]) + body
            if k in lifted:  # the first line goes back after the marks
                cut = _BODY_MARKS.match(body)
                cut = cut.end() if cut else len(_marks_prefix(m["marks"]))
                body = body[:cut].rstrip() + " " + raw[lifted[k] : start].strip() + "\n" + body[cut:].lstrip()
                start = lifted[k]
            body = _join_marks_line(body)
        if k in setups:
            start = setups[k]
            setup = setup_texts[k]
            marks = _BODY_MARKS.match(body)  # "[8 points]:" stays first, where the app reads it
            lead = marks.group(0).strip() + " " if marks and k not in groups else ""
            rest = clean_layout(body[len(marks.group(0)) :]) if lead else body
            body = lead + setup + "\n\n" + rest
        if len(normalize(body)) >= _MIN_CHARS:
            first = raw.count("\n", 0, start)
            context = "\n\n".join(setup_texts[j] for j in shared.get(k, []))
            lines = tuple(
                (raw.count("\n", 0, setups[j]), raw.count("\n", 0, kept[j].match.start())) for j in shared.get(k, [])
            )
            questions.append(Segment(body, first, raw.count("\n", 0, end) + 1, context, lines))
    return questions or [Segment(*q) for q in _whole_sheet(raw)]


def _shared_setups(
    kept: list[_Heading],
    setups: dict[int, int],
    scopes: dict[int, int],
    texts: dict[int, str],
    groups: dict[int, int],
) -> dict[int, list[int]]:
    """The earlier setups each question depends on: {k: [j, ...]}.

    A setup is printed once, before the first question it serves, and that
    question carries it. The others are shown one at a time too (in the
    question bank and in practice exams), so each gets the setup as context:
    - a setup that names its questions ("for Questions 8 - 14", "the next four
      questions") serves those questions;
    - any other setup serves the rest of its section (up to the next setup that
      opens with a section heading such as "IV Baggy bounds checking"), or,
      in a document without section headings, the questions up to the next
      setup. Within a section setups add up: a paragraph between two
      questions ("Ben Bitdiddle is now working on lab 3...") builds on the
      section's scenario rather than replacing it.
    A setup that is only a section heading carries nothing to share.
    """
    def opens_section(j: int) -> bool:
        first = next((line for line in texts[j].split("\n") if line.strip()), "")
        return bool(_SECTION.match(first))

    sections = sorted(j for j in setups if opens_section(j))
    out: dict[int, list[int]] = {}
    for j in sorted(setups):
        lines = [line for line in texts[j].split("\n") if line.strip()]
        if len(lines) < 2 and opens_section(j):
            continue
        if j in scopes:
            last = scopes[j]
        elif sections:
            last = next((s for s in sections if s > j), len(kept)) - 1
        else:
            last = next((s for s in sorted(setups) if s > j), len(kept)) - 1
        for k in range(j + 1, last + 1):
            if groups.get(k, 0) >= 0:
                out.setdefault(k, []).append(j)
    return out


# The MIT systems-quiz layout (6.828, 6.858, 6.830, 6.033): questions
# "5. [8 points]: ..." are indented as a block, and the setup they depend on
# (a section heading such as "II Concurrency and RCU", a scenario, code, a
# table) is printed at the left margin before them.
_SETUP_OUTDENT = 4  # columns left of a question's heading
_SECTION = re.compile(
    r"^[ \t]*(?:[IVX]{1,5}|Part[ \t]+(?:[IVX]{1,5}|[A-Z]|\d{1,2}))(?:[\.:]|[ \t]+[-–—])?[ \t]+[A-Z0-9][^\n]{0,60}$"
)
# Answer options and list items printed at the margin inside a question:
# "A. ...", "(b) ...", "– ...", "T F ...", "True / False ...".
_ITEM_LABEL = re.compile(
    r"^[ \t]*(?:\(?[A-Za-z]{1,3}[\.\)]|\d{1,3}[\.\)]|[•●▪◦–\-*]|T[ \t]*/?[ \t]*F\b|True[ \t]*/[ \t]*False\b)(?:\s|$)"
)
_BODY_MARKS = re.compile(r"^[\(\[][ \t]*\d+(?:\.\d+)?[ \t]*(?:marks?|points?|pts?)[ \t]*[\)\]][ \t]*[:.]?[ \t]*", re.I)
_SETUP_PROSE = 50  # characters: a line this long reads as a paragraph, not a figure label
_SETUP_REACH = 120  # lines: how far above the first question its section heading may be
_SHORT_ITEM = 40  # characters: an item this short only makes sense with its setup


def _indent(line: str) -> int:
    return len(line.replace("\f", "").expandtabs(4)) - len(line.replace("\f", "").expandtabs(4).lstrip())


def _setups(raw: str, kept: list[_Heading], ends: list[int]) -> dict[int, int]:
    """Where the setup printed before each question starts, for the questions
    that have one: {index in kept: offset in raw}.

    Only for layouts whose questions are indented blocks (the heading sits at
    least four columns in from the setup text, and the question's own lines
    stay at the heading's column). There, the first line after a question that
    sits back at the margin, and is either a section heading or a full line of
    prose rather than a figure label, starts the setup of the next question.
    The first question takes the section heading above it, if there is one.
    """
    if len(kept) < 2:
        return {}
    aligned = misaligned = 0
    outdents: dict[int, int] = {}
    for k, h in enumerate(kept):
        offset = raw.find("\n", h.match.start())  # the heading's own line is skipped
        if offset < 0 or offset >= ends[k]:
            continue
        first_rest = None
        for line in raw[offset + 1 : ends[k]].split("\n"):
            if line.strip():
                if first_rest is None:
                    first_rest = _indent(line)
                if (
                    _indent(line) <= h.indent - _SETUP_OUTDENT
                    and not _ITEM_LABEL.match(line)
                    # not stray marks such as "F F" beside a figure, unless a section heading ("IV E1000")
                    and (re.search(r"[A-Za-z]{3}", line) or _SECTION.match(line))
                ):
                    if k + 1 < len(kept) and _reads_as_setup(raw[offset + 1 : ends[k]], h.indent, line):
                        outdents[k + 1] = offset + 1
                    break
            offset += len(line) + 1
        if first_rest is not None and (k + 1 not in outdents or first_rest != _indent(raw[outdents[k + 1] :])):
            if first_rest >= h.indent - 1:
                aligned += 1
            else:
                misaligned += 1
    span = raw[kept[0].match.start() : ends[-1]].split("\n")
    margin = min((_indent(line) for line in span if line.strip()), default=0)
    indented = sum(h.indent >= margin + _SETUP_OUTDENT for h in kept)
    if aligned < 2 or misaligned * 3 > aligned or indented * 4 < len(kept) * 3:
        return {}
    first = kept[0]
    lines_before = raw[: first.match.start()].split("\n")
    for back, line in enumerate(reversed(lines_before[:-1])):
        if back > _SETUP_REACH:
            break
        if _SECTION.match(line) and _indent(line) <= first.indent - _SETUP_OUTDENT:
            index = len(lines_before) - 2 - back
            outdents[0] = len("\n".join(lines_before[:index])) + (1 if index else 0)
            break
    return outdents


# A lead-in that names the questions it serves: "Consider the following loop
# for Questions 3 and 4:", "Questions 8 - 14", "The next three questions refer
# to the following grammar:", "For the next four questions, ...".
_COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_LEAD_IN = re.compile(
    r"\b(?:questions|problems)[ \t]+(?P<a>\d{1,3})[ \t]*(?:-|–|—|to|through|and)[ \t]*(?P<b>\d{1,3})\b"
    r"|\b(?:next|following)[ \t]+(?P<n>" + "|".join(_COUNT_WORDS) + r"|\d{1,2})[ \t]+(?:questions|problems)\b",
    re.IGNORECASE,
)
# A lettered part, "(a)", "b.", "c)": a lead-in followed by these introduces
# parts of one question ("For the following two questions, assume ... (a)").
_PART_LINE = re.compile(r"^[ \t]*(?:\([a-h]\)|[a-h][\.\)])[ \t]")
_LEAD_IN_REACH = 60  # lines: how far above the first question its lead-in may be


def _lead_in(line: str) -> re.Match | None:
    """A lead-in starting the sentence that opens `line`, if there is one."""
    text = line.strip()
    m = _LEAD_IN.search(text)
    if not m or not text[:1].isupper() or re.search(r"[.?!:][ \t]", text[: m.start()]):
        return None
    return m


def _scope(m: re.Match, kept: list[_Heading], k: int) -> int | None:
    """The last question (index in kept) a lead-in before question k serves,
    or None if it does not fit: named numbers must start at question k's."""
    if m["a"]:
        first, last = int(m["a"]), int(m["b"])
        if first != kept[k].number[-1] or last < first:
            return None
        j = k
        while j + 1 < len(kept) and kept[j + 1].number[-1] <= last:
            j += 1
        return j
    count = int(m["n"]) if m["n"].isdigit() else _COUNT_WORDS[m["n"].lower()]
    return min(k + count - 1, len(kept) - 1) if count >= 2 else None


def _lead_ins(raw: str, kept: list[_Heading], ends: list[int], setups: dict[int, int]) -> dict[int, int]:
    """Lead-ins naming the questions they serve. Adds those printed at the
    margin before a question to `setups` (wherever the layout is, so the
    lead-in and its code stop ending the question before), and returns
    {k: last question served} for each setup that names its questions.

    A lead-in that names numbers must name the next question's. One that only
    counts ("the next three questions") must not be followed by lettered
    parts, which would make it a lead-in to parts of one question.
    """
    scopes: dict[int, int] = {}
    for k, h in enumerate(kept):
        if k in setups:  # a setup found from the layout: does it name its questions?
            for line in raw[setups[k] : h.match.start()].split("\n"):
                m = _lead_in(line)
                if m and (j := _scope(m, kept, k)) is not None:
                    scopes[k] = j
                    break
            continue
        if k == 0:
            begin = max(0, raw.count("\n", 0, h.match.start()) - _LEAD_IN_REACH)
            offset = sum(len(line) + 1 for line in raw.split("\n")[:begin])
            region = raw[offset : h.match.start()]
            margin = h.indent + 1
        else:
            prev = kept[k - 1]
            offset = raw.find("\n", prev.match.start()) + 1  # the previous heading's own line is skipped
            if offset <= 0 or offset >= ends[k - 1]:
                continue
            region = raw[offset : ends[k - 1]]
            margin = prev.indent + 1
        for line in region.split("\n"):
            m = _lead_in(line) if line.strip() and _indent(line) <= margin else None
            if m:
                j = _scope(m, kept, k)
                after = raw[offset : h.match.start()].split("\n")
                if j is not None and (m["a"] or not any(_PART_LINE.match(x) for x in after)):
                    setups[k], scopes[k] = offset, j
                    break
            offset += len(line) + 1
    return scopes


def _reads_as_setup(text: str, indent: int, first: str) -> bool:
    """Whether the outdented text from `first` on is setup rather than part of
    the question (a figure's labels or an example drawn in the answer space)."""
    tail = text[text.index(first) :]
    return any(
        _indent(line) <= indent - _SETUP_OUTDENT and (_SECTION.match(line) or len(line.strip()) >= _SETUP_PROSE)
        for line in tail.split("\n")
        if line.strip()
    )


def _short_item_groups(raw: str, kept: list[_Heading], ends: list[int], setups: dict[int, int]) -> dict[int, int]:
    """Runs of one-line items under one setup ("1. [2 points]: X = 45, Y = 0",
    "2. [2 points]: X = 60, Y = 0", ...) are one question: each item is only
    a value to try in the setup. Returns {first: last} for each run, and
    {k: -1} for the items folded into it."""
    def own(k: int) -> int:
        text = _BODY_MARKS.sub("", normalize(raw[kept[k].body_start : ends[k]]))
        return len(text)

    groups: dict[int, int] = {}
    for k in setups:
        if own(k) >= _SHORT_ITEM:
            continue
        last = k
        while last + 1 < len(kept) and last + 1 not in setups and own(last + 1) < _SHORT_ITEM:
            last += 1
        if last > k:
            groups[k] = last
            groups.update({j: -1 for j in range(k + 1, last + 1)})
    return groups


# Words common in any English prose, for telling text from the symbol soup
# that fonts without a character map extract as.
_COMMON_WORDS = frozenset(
    "the of and to in is that for be this if what find show are with as on by it its an or".split()
)


def looks_unreadable(text: str) -> bool:
    """True when extraction produced gibberish rather than language.

    PDFs whose fonts have no character map extract as symbol soup. Real exam
    text, even heavy on maths, keeps a steady share of common English words:
    at least 18% of words in every readable file of the OCW set, against 3-6%
    in the two that extract as gibberish.
    """
    words = re.findall(r"[A-Za-z]{2,}", text)
    if len(words) < 50:
        return False  # too short to judge; let segmentation decide
    common = sum(w.lower() in _COMMON_WORDS for w in words)
    return common / len(words) < 0.10


# The whole sheet as one question: for a sheet holding a single problem with
# no number ("Romeo and Juliet start dating..." and its parts (a) to (g)).
_SHEET_MIN_CHARS = 200


def _whole_sheet(raw: str) -> list[tuple[str, int, int]]:
    """One question for a sheet with no question headings but real prose.

    The problem starts at the first line that sits at the left margin and
    runs most of the width of the text, which passes over a centred title
    block and short lines such as "Examples 8.2 and 8.7 in the textbook".
    """
    back = _BACK_MATTER.search(raw)
    end = back.start() if back else len(raw)
    lines = raw[:end].split("\n")
    filled = [(i, line) for i, line in enumerate(lines) if line.strip()]
    if not filled:
        return []
    margin = min(len(line) - len(line.lstrip()) for _, line in filled)
    at_margin = [(i, line.strip()) for i, line in filled if len(line) - len(line.lstrip()) <= margin + 2]
    width = max((len(text) for _, text in at_margin), default=0)
    first = next((i for i, text in at_margin if len(text) >= 0.6 * width), None)
    if first is None:
        return []
    begin = sum(len(line) + 1 for line in lines[:first])
    end = _content_end(raw, begin, end)
    body = clean_layout(raw[begin:end])
    if len(normalize(body)) < _SHEET_MIN_CHARS or looks_unreadable(body):
        return []
    return [(body, first, raw.count("\n", 0, end) + 1)]


# Pages that follow the last question rather than belong to it: scratch paper,
# tear-off sheets, blank pages, an answer key ("Answers" or "Solutions" alone
# on its line, then the questions' numbers again with their answers) and
# OpenCourseWare's licence footer.
# A closing course-feedback section ("IV 6.828 / We'd like to hear your
# opinions about 6.828, so please answer the following questions") is back
# matter too, and the numbered items in it are not exam questions.
_FEEDBACK = (
    r"(?:(?:[IVX]{1,5}|Part[ \t]+\w{1,4})[\.:]?[ \t]+[^\n]{1,40}\n[ \t]*)?"
    r"We[’']d\s+like\s+to\s+hear\s+your\s+(?:opinions|feedback|thoughts)\b"
)
_BACK_MATTER = re.compile(
    r"^[ \t]*(?:SCRATCH\s+PAPER\b|(?:This\s+is\s+a\s+tear|Tear)[\s-]*off\s+sheets?\b|Blank(?:,\s*final)?\s+page\b"
    r"|This\s+page\s+(?:is\s+)?left\s+(?:almost\s+)?blank|MIT\s+OpenCourseWare[ \t]*$"
    r"|(?:Answers|Solutions|Answer\s+Key)[ \t]*$|" + _FEEDBACK + ")",
    re.MULTILINE,
)
_FEEDBACK_SECTION = re.compile(r"^[ \t]*" + _FEEDBACK, re.MULTILINE)


def _before_back_matter(text: str) -> str:
    back = _BACK_MATTER.search(text)
    return text[: back.start()] if back else text


def _content_end(raw: str, begin: int, end: int) -> int:
    """Where a question's content stops: before any back matter, and before
    trailing blank lines and bare page numbers."""
    # Searched from the start of the line: a body can begin exactly at back
    # matter (a tear-off heading followed only by the licence page).
    back = _BACK_MATTER.search(raw, raw.rfind("\n", 0, begin) + 1, end)
    if back:
        end = max(begin, back.start())
    lines = raw[begin:end].split("\n")
    while lines and (not lines[-1].strip() or lines[-1].strip().isdigit()):
        lines.pop()
    return begin + len("\n".join(lines))


def _fold(text: str) -> str:
    """Text for keyword matching: ligatures and other compatibility forms
    spelled out ("overﬂow" is "overflow"), case and spacing ignored."""
    return normalize(unicodedata.normalize("NFKC", text)).casefold()


def tag_topics_by_keyword(question: str, topics: list[str]) -> list[str]:
    folded = _fold(question)
    return [t for t in topics if _fold(t) in folded]


def tag_topics_with_llm(questions: list[str], topics: list[str]) -> list[list[str]]:
    """Ask Gemini to label each question with zero or more known topics."""
    if not settings.gemini_api_key or not topics:
        return [tag_topics_by_keyword(q, topics) for q in questions]

    from google import genai

    client = genai.Client(api_key=settings.gemini_api_key)
    prompt = (
        "Label each exam question with zero or more topics chosen ONLY from this list: "
        f"{json.dumps(topics)}. Return JSON: a list with one list of topics per question, "
        "in the same order.\n\nQuestions:\n"
        + "\n".join(f"{i + 1}. {normalize(q)[:400]}" for i, q in enumerate(questions))
    )
    keyword = [tag_topics_by_keyword(q, topics) for q in questions]
    try:
        response = client.models.generate_content(model=settings.gemini_model, contents=prompt)
        labels = json.loads(re.sub(r"^```(?:json)?|```$", "", response.text.strip(), flags=re.MULTILINE))
    except Exception as exc:  # quota, network, bad key or unparseable reply: tagging must not fail the upload
        log.warning("topic tagging fell back to keywords: %s", exc)
        return keyword
    if not isinstance(labels, list):
        return keyword
    allowed = set(topics)
    rows = [[t for t in row if t in allowed] if isinstance(row, list) else None for row in labels[: len(questions)]]
    # A short reply or a malformed row falls back to keywords for those questions, so none are lost.
    rows += [None] * (len(questions) - len(rows))
    return [row if row is not None else keyword[i] for i, row in enumerate(rows)]
