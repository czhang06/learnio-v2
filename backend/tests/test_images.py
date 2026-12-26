"""Question images: cropping each question's region of its PDF."""

import fitz  # PyMuPDF
from sqlalchemy import select

from app.ingest import images, pipeline
from app.ingest.pdf_extract import extract_layout
from app.ingest.segmenter import split_questions_with_lines
from app.models import Question
from tests.test_api_documents import make_pdf, upload

A = "Explain how recursion works using a small example and its base case."
B = "Describe the difference between a stack and a queue with an example."
C = "Compare breadth first search with depth first search on weighted graphs."


def exam_pdf() -> bytes:
    """Two pages with a running header and page number. Question 1 has a drawn
    figure and a large blank answer space; question 2 runs onto page 2."""
    doc = fitz.open()
    for n in (1, 2):
        page = doc.new_page()
        page.insert_text((72, 40), "CS 101 Midterm", fontsize=9)
        page.insert_text((300, 780), str(n), fontsize=9)
    p1, p2 = doc[0], doc[1]
    p1.insert_text((72, 100), f"1. {A}", fontsize=10)
    p1.draw_rect(fitz.Rect(150, 120, 300, 200), color=(1, 0, 0), width=2)  # the figure
    p1.insert_text((72, 600), f"2. {B}", fontsize=10)
    p2.insert_text((72, 100), "(b) And now continue the second question here.", fontsize=10)
    p2.insert_text((72, 300), f"3. {C}", fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def render(data: bytes):
    layout = extract_layout(data)
    found = split_questions_with_lines(layout.text)
    return layout, found, images.render_questions(data, layout.lines, [(a, b) for _, a, b in found])


def size(web) -> tuple[int, int]:
    return web.width, web.height


def decode(web):
    import io

    from PIL import Image

    return Image.open(io.BytesIO(web.data))


def test_layout_has_one_position_per_line():
    layout = extract_layout(exam_pdf())
    lines = layout.text.split("\n")
    assert len(lines) == len(layout.lines)
    for text, line in zip(lines, layout.lines):
        assert text.strip() == line.text.strip()
    assert {line.page for line in layout.lines} == {0, 1}


def test_each_question_gets_an_image():
    _, found, webs = render(exam_pdf())
    assert len(found) == len(webs) == 3
    assert all(web and web.data[8:12] == b"WEBP" for web in webs)


def test_figures_are_kept_and_answer_space_is_collapsed():
    _, _, (first, second, third) = render(exam_pdf())
    width, height = size(first)
    # Question 1 spans y=100..600 on the page: text, the red figure, then about
    # 400pt of blank answer space that is dropped.
    px_per_pt = images._DPI / 72
    assert 100 * px_per_pt < height < 250 * px_per_pt
    img = decode(first).convert("RGB")
    reds = sum(
        1
        for y in range(0, img.height, 4)
        for x in range(0, img.width, 4)
        if (lambda p: p[0] > 200 and p[1] < 80 and p[2] < 80)(img.getpixel((x, y)))
    )
    assert reds > 0, "the drawn figure should be in the crop"


def test_running_headers_and_page_numbers_are_left_out():
    _, _, (_, second, _) = render(exam_pdf())
    # Question 2 crosses the page break: its line on page 1 and its part (b)
    # on page 2, without "CS 101 Midterm" or the page numbers in between.
    _, height = size(second)
    assert height < 120 * images._DPI / 72


def test_nothing_to_crop_gives_none():
    layout = extract_layout(exam_pdf())
    assert images.render_questions(exam_pdf(), layout.lines, [(0, 0)]) == [None]
    assert images.render_questions(exam_pdf(), [], [(0, 0)]) == [None]


def test_very_long_questions_are_capped(monkeypatch):
    monkeypatch.setattr(images, "_MAX_HEIGHT", 30.0)
    _, _, webs = render(exam_pdf())
    px_per_pt = images._DPI / 72
    assert all(size(w)[1] <= 30 * px_per_pt + 2 for w in webs)


def test_very_tall_questions_are_rendered_smaller_but_shown_at_full_size(monkeypatch):
    _, _, (first, _, _) = render(exam_pdf())
    monkeypatch.setattr(images, "_MAX_PIXELS", first.width * first.height // 4)
    _, _, (small, _, _) = render(exam_pdf())
    assert small.width * small.height <= first.width * first.height // 4 + small.width + small.height
    assert abs(small.display_width - first.display_width) <= 1
    assert abs(small.display_height - first.display_height) <= 1


def test_uploaded_questions_link_to_their_images(client, make_course):
    make_course()
    upload(client, make_pdf())
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    assert all(q["image_url"].startswith("/api/images/") for q in items)
    r = client.get(items[0]["image_url"])
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/webp"
    assert "immutable" in r.headers["cache-control"]
    assert r.content[8:12] == b"WEBP"


def test_image_names_are_checked(client):
    assert client.get("/api/images/..%2Fdocuments%2F1.pdf").status_code == 404
    assert client.get("/api/images/notanimage.txt").status_code == 404
    assert client.get("/api/images/999-0.png").status_code == 404


def test_a_rendering_failure_keeps_the_questions(client, make_course, db_session, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("renderer crashed")

    monkeypatch.setattr(pipeline, "render_questions", broken)
    make_course()
    assert upload(client, make_pdf()).json()["status"] == "published"
    assert db_session.scalars(select(Question.image_key)).all() == [None, None, None]


def test_reupload_refreshes_the_image(client, make_course, db_session):
    make_course()
    pdf = make_pdf()
    upload(client, pdf)
    before = set(db_session.scalars(select(Question.image_key)))
    upload(client, pdf)
    db_session.expire_all()
    after = set(db_session.scalars(select(Question.image_key)))
    assert before.isdisjoint(after) and len(after) == 3


def test_display_size_is_the_same_scale_for_every_question():
    _, _, webs = render(exam_pdf())
    factor = images.DISPLAY_SCALE * 72 / images._DPI
    for web in webs:
        assert abs(web.display_width - web.width * factor) <= 1
        assert abs(web.display_height - web.height * factor) <= 1


def test_web_images_are_lossless_and_greyscale_unless_coloured():
    from PIL import Image, ImageChops

    def colourful(img):
        r, g, b = img.convert("RGB").split()
        return max(ImageChops.difference(r, g).getextrema()[1], ImageChops.difference(g, b).getextrema()[1]) > 0

    _, _, (with_figure, plain, _) = render(exam_pdf())
    assert colourful(decode(with_figure))  # the red figure stays red
    assert not colourful(decode(plain))  # plain text goes grey

    # Encoding keeps every pixel.
    with fitz.open(stream=exam_pdf(), filetype="pdf") as doc:
        pix = doc[0].get_pixmap(dpi=72, alpha=False)
    web = images.to_web(pix, (pix.width, pix.height))
    original = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    mode = "RGB" if colourful(original) else "L"
    assert decode(web).convert(mode).tobytes() == original.convert(mode).tobytes()
    assert (web.display_width, web.display_height) == (
        round(pix.width * images.DISPLAY_SCALE),
        round(pix.height * images.DISPLAY_SCALE),
    )

def test_questions_carry_their_image_size(client, make_course):
    make_course()
    upload(client, make_pdf())
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    assert all(q["image_width"] > 0 and q["image_height"] > 0 for q in items)
    # A name carries a content hash, so a re-rendered image never reuses a URL.
    assert all(q["image_url"].count("-") == 2 and q["image_url"].endswith(".webp") for q in items)


def test_image_responses_are_cacheable_by_cdns(client, make_course):
    make_course()
    upload(client, make_pdf())
    url = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"][0]["image_url"]
    assert "s-maxage" in client.get(url).headers["cache-control"]


def test_reprocessing_refreshes_questions_in_place(client, make_course, db_session):
    make_course()
    doc = upload(client, make_pdf()).json()
    before = {q["id"]: q["image_url"] for q in client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]}
    db_session.execute(Question.__table__.update().values(image_key=None, image_width=None, image_height=None))
    db_session.commit()

    again = client.post(f"/api/documents/{doc['id']}/reprocess").json()
    assert (again["status"], again["question_count"]) == ("published", 0)
    after = {q["id"]: q for q in client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]}
    assert set(after) == set(before)  # same questions, none duplicated
    assert all(q["image_url"] and q["image_width"] for q in after.values())


def test_only_finished_documents_with_a_stored_pdf_can_be_reprocessed(client, make_course, db_session):
    from app.models import Document

    course = make_course()
    for status, key in (("processing", "documents/1.pdf"), ("published", None)):
        doc = Document(course_id=course.id, filename="x.pdf", status=status, storage_key=key)
        db_session.add(doc)
        db_session.commit()
        assert client.post(f"/api/documents/{doc.id}/reprocess").status_code == 409


def test_reprocessing_retires_questions_the_new_split_no_longer_produces(client, make_course, db_session):
    # A segmenter fix that merges fragments into one problem must remove the
    # fragments the document stored before, and nothing another document stored.
    course = make_course()
    doc = upload(client, make_pdf()).json()
    current = {q["id"] for q in client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]}
    stale = Question(course_id=course.id, document_id=doc["id"], text="2. A fragment of a problem.", text_hash="stale")
    other = Question(course_id=course.id, document_id=None, text="Added by hand.", text_hash="other")
    db_session.add_all([stale, other])
    db_session.commit()

    assert client.post(f"/api/documents/{doc['id']}/reprocess").json()["status"] == "published"
    after = {q["id"] for q in client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]}
    assert after == current | {other.id}


SHARED_SETUP = [
    "Consider the following code for Questions 1 and 2.",
    "int c = 5;",
    "for i = 0 to N { t = t + c; }",
    "Question 1. (4 points) Identify the basic induction variables of the inner loop.",
    "Question 2. (4 points) Identify the basic induction variables of the outer loop.",
    "Question 3. (4 points) Describe how a graph coloring register allocator works.",
]


def shared_setup_pdf(lines=SHARED_SETUP) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    for i, line in enumerate(lines):
        page.insert_text((72, 72 + 30 * i), line, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_question_that_shares_setup_shows_it_above_itself():
    from app.ingest.segmenter import segment_questions

    data = shared_setup_pdf()
    layout = extract_layout(data)
    found = segment_questions(layout.text, [line.page for line in layout.lines])
    assert [bool(q.context_lines) for q in found] == [False, True, False]
    ranges = [(q.first, q.end) for q in found]
    plain = images.render_questions(data, layout.lines, ranges)
    shared = images.render_questions(data, layout.lines, ranges, [q.context_lines for q in found])
    assert size(shared[0]) == size(plain[0]) and size(shared[2]) == size(plain[2])
    px_per_pt = images._DPI / 72
    # Question 2 alone is one line; with its setup it gains the setup's three lines.
    assert shared[1].height > plain[1].height + 60 * px_per_pt
    # A grey rule across the image parts the setup from the question.
    img = decode(shared[1]).convert("L")
    rows = [
        y for y in range(img.height)
        if sum(1 for x in range(img.width) if 80 < img.getpixel((x, y)) < 220) > img.width * 0.8
    ]
    assert rows and img.height * 0.5 < rows[0] < img.height


def test_shared_setup_never_crowds_out_the_question(monkeypatch):
    from app.ingest.segmenter import segment_questions

    monkeypatch.setattr(images, "_MAX_HEIGHT", 60.0)
    data = shared_setup_pdf()
    layout = extract_layout(data)
    found = segment_questions(layout.text, [line.page for line in layout.lines])
    webs = images.render_questions(data, layout.lines, [(q.first, q.end) for q in found], [q.context_lines for q in found])
    px_per_pt = images._DPI / 72
    assert webs[1].height <= 60 * px_per_pt + 2
    # The bottom of the image is the question itself: ink in its lowest rows.
    img = decode(webs[1]).convert("L")
    bottom = img.crop((0, int(img.height * 0.6), img.width, img.height))
    assert bottom.getextrema()[0] < 100


def test_questions_show_the_setup_they_share(client, make_course):
    make_course()
    upload(client, shared_setup_pdf())
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    assert [bool(q["context"]) for q in items] == [False, True, False]
    assert items[1]["context"].startswith("Consider the following code for Questions 1 and 2.\nint c = 5;")
    assert items[1]["text"].endswith("Identify the basic induction variables of the outer loop.")


def test_the_same_question_under_different_setup_is_kept_apart(client, make_course):
    make_course()
    upload(client, shared_setup_pdf())
    upload(client, shared_setup_pdf([line.replace("int c = 5;", "int c = 7;") for line in SHARED_SETUP]))
    items = client.get("/api/questions", params={"course_code": "CS101"}).json()["items"]
    # Question 3 is the same in both and stored once; question 2 reads the same
    # but asks about different code, so both copies stay.
    assert len(items) == 5
    assert sum(q["text"].endswith("of the outer loop.") for q in items) == 2
