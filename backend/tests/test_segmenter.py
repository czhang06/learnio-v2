from app.config import settings
from app.ingest import segmenter

LONG_A = "Explain the difference between a stack and a queue in detail."
LONG_B = "Describe how binary search works and state its complexity."
LONG_C = "Prove that the sum of two even integers is always even."


def test_split_dot_style():
    raw = f"1. {LONG_A}\n2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_split_paren_style():
    raw = f"1) {LONG_A}\n2) {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_split_question_n_style():
    raw = f"Question 1: {LONG_A}\nQuestion 2: {LONG_B}\nquestion 3: {LONG_C}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B, LONG_C]


def test_split_keeps_line_breaks_and_undoes_hanging_indent():
    raw = "1. Explain the difference\n   between a stack\n   and a queue.\n2. " + LONG_B
    result = segmenter.split_questions(raw)
    assert result[0] == "Explain the difference\nbetween a stack\nand a queue."
    assert result[1] == LONG_B


def test_split_keeps_indentation_of_code_and_sub_parts():
    raw = (
        "1. Consider this table definition:\n"
        "\n"
        "      CREATE TABLE t\n"
        "            (a INT,\n"
        "            b INT)\n"
        "\n\n\n"
        "   a) Name the key.\n"
        "   b) Name a dependency.\n"
        f"2. {LONG_B}\n"
    )
    assert segmenter.split_questions(raw)[0] == (
        "Consider this table definition:\n"
        "\n"
        "   CREATE TABLE t\n"
        "         (a INT,\n"
        "         b INT)\n"
        "\n"
        "a) Name the key.\n"
        "b) Name a dependency."
    )


def test_code_after_a_single_prose_line_stays_indented():
    raw = "1. What does this statement return?\n       select count(*)\n       from donations\n"
    assert segmenter.split_questions(raw) == [
        "What does this statement return?\n    select count(*)\n    from donations"
    ]


def test_short_check_ignores_layout_whitespace():
    raw = f"1. Tiny\n\n\n            one\n2. {LONG_A}\n"
    assert segmenter.split_questions(raw) == [LONG_A]


def test_short_fragments_are_dropped():
    raw = f"1. Too short.\n2. {LONG_A}\n3. Also tiny\n"
    assert segmenter.split_questions(raw) == [LONG_A]


def test_no_questions_returns_empty_list():
    assert segmenter.split_questions("Just a paragraph with no numbering at all.") == []
    assert segmenter.split_questions("") == []


def test_text_before_first_question_is_ignored():
    raw = f"Midterm exam, Spring term. Answer everything.\n1. {LONG_A}\n"
    assert segmenter.split_questions(raw) == [LONG_A]


# The cases below mirror the structure of a real exam that parsed to zero
# questions: headings with mark annotations, a question opening a new page,
# a year in the header, and a sign-off after the last question.


def test_split_keyword_heading_with_mark_annotation():
    raw = f"Question 1 (9 points)\n{LONG_A}\nQuestion 2 (11 points)\n{LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"(9 points)\n{LONG_A}", f"(11 points)\n{LONG_B}"]


def test_split_problem_keyword_without_separator():
    raw = f"Problem 1\n{LONG_A}\nPROBLEM 2\n{LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_split_bare_number_with_mark_count():
    raw = f"1 (10 marks) {LONG_A}\n2 [5 marks] {LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"(10 marks) {LONG_A}", f"[5 marks] {LONG_B}"]


def test_split_question_starting_a_new_page():
    raw = f"Question 1 (9 points)\n{LONG_A}\fQuestion 2 (11 points)\n{LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"(9 points)\n{LONG_A}", f"(11 points)\n{LONG_B}"]


def test_split_numbered_question_after_page_break_and_newline():
    raw = f"1. {LONG_A}\n\f 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_year_in_header_does_not_start_a_question():
    raw = f"Midterm Examination\n2004 Winter Term 1, 50 minutes in total\n1. {LONG_A}\n"
    assert segmenter.split_questions(raw) == [LONG_A]


def test_trailing_sign_off_is_stripped():
    raw = f"1. {LONG_A}\n2. {LONG_B}\n\n--- The End ---\nGood luck!\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]
    assert segmenter.split_questions("1. Walk the linked list from the head to the end.") == [
        "Walk the linked list from the head to the end."
    ]


# Formats seen in real past exams: marks printed in the margin before the
# question number, a numbered rules page before the first question, and a
# running footer on every page. The text here is synthetic.


def test_split_marks_in_parentheses_before_the_number():
    raw = f"(10 points) 1. {LONG_A}\n(12 points) 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"(10 points) {LONG_A}", f"(12 points) {LONG_B}"]


def test_split_bare_mark_count_before_the_number():
    raw = f"15 marks 1. {LONG_A}\n 8 marks 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"(15 marks) {LONG_A}", f"(8 marks) {LONG_B}"]


def test_split_bracketed_count_before_the_number_is_kept_as_printed():
    raw = f"[9] 1. {LONG_A}\n[12] 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"[9] {LONG_A}", f"[12] {LONG_B}"]


def test_numbered_exam_rules_are_not_questions():
    raw = (
        "Rules for formal examinations\n"
        "1. Each candidate must show a library card to the invigilator when asked.\n"
        "2. No candidate may enter the examination room after the first half hour.\n"
        "3. Candidates must not take any examination material out of the room.\n"
        f"(10 marks) 1. {LONG_A}\n"
    )
    assert segmenter.split_questions(raw) == [f"(10 marks) {LONG_A}"]


def test_numbered_instructions_are_not_questions_even_with_non_breaking_spaces():
    raw = "1. Answer\xa0all\xa0the\xa0questions\xa0on\xa0this\xa0paper.\n2. Use point form where it helps.\n" + f"3. {LONG_A}\n"
    assert segmenter.split_questions(raw) == [LONG_A]


def test_marked_question_that_mentions_candidates_is_kept():
    text = "(5 marks) A candidate key must be minimal. Explain why examiners of a schema care."
    assert segmenter.split_questions("1. " + text) == [text]


def test_page_footers_are_removed_from_question_text():
    raw = f"1. {LONG_A}\n   2015-12-18 MATH 302 Page 3 of 12\n2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_clean_layout_treats_a_page_break_as_a_line_break():
    assert segmenter.clean_layout("first line\fsecond line\n") == "first line\nsecond line"


def test_layout_does_not_change_the_dedup_hash():
    flat = "Explain the difference between a stack and a queue."
    laid_out = segmenter.clean_layout("Explain the difference\n   between a stack\n\n   and a queue.")
    assert "\n" in laid_out
    assert segmenter.text_hash(laid_out) == segmenter.text_hash(flat)


def test_normalize_collapses_whitespace():
    assert segmenter.normalize("  a \n\t b   c  ") == "a b c"


def test_text_hash_ignores_case_and_whitespace():
    assert segmenter.text_hash("What  is\nRecursion?") == segmenter.text_hash("  what is recursion? ")


def test_text_hash_differs_for_different_text():
    assert segmenter.text_hash("what is recursion?") != segmenter.text_hash("what is iteration?")


def test_text_hash_is_sha256_hex():
    h = segmenter.text_hash("x")
    assert len(h) == 64
    int(h, 16)


def test_tag_topics_by_keyword_is_case_insensitive():
    topics = ["Recursion", "graphs", "sorting"]
    assert segmenter.tag_topics_by_keyword("Use RECURSION on GRAPHS", topics) == [
        "Recursion",
        "graphs",
    ]


def test_tag_topics_by_keyword_no_match():
    assert segmenter.tag_topics_by_keyword("What is a hash map?", ["graphs"]) == []


def test_llm_tagging_falls_back_to_keywords_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", None)
    questions = ["Explain recursion with an example.", "Define a graph traversal."]
    labels = segmenter.tag_topics_with_llm(questions, ["recursion", "graph"])
    assert labels == [["recursion"], ["graph"]]


def test_llm_tagging_without_topics_returns_empty_labels(monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "dummy-key")
    assert segmenter.tag_topics_with_llm(["a question", "another"], []) == [[], []]


# Choosing which numbered lines are questions. Questions are numbered 1, 2, 3...
# and lists inside a question restart, so the longest such run wins.


def test_numbered_list_inside_a_question_does_not_split_it():
    raw = (
        f"Problem 1. {LONG_A}\n"
        "   1. MARK(i): mark element i as important.\n"
        "   2. NEXT(i): find the next marked element after i.\n"
        f"Problem 2. {LONG_B}\n"
    )
    first, second = segmenter.split_questions(raw)
    assert "MARK(i)" in first and "NEXT(i)" in first
    assert second == LONG_B


def test_multiple_choice_options_do_not_split_a_numbered_question():
    raw = (
        f"1. {LONG_A}\n"
        "     1. A stack is first in, first out\n"
        "     2. A queue is first in, first out\n"
        "     3. None of the above\n"
        f"2. {LONG_B}\n"
        f"3. {LONG_C}\n"
    )
    questions = segmenter.split_questions(raw)
    assert len(questions) == 3
    assert "None of the above" in questions[0]


def test_two_level_quiz_headings():
    raw = (
        f"Quiz 1, Question 1, Rules (50 points)\n{LONG_A}\n"
        f"Quiz 1, Question 2, Search (50 points)\n{LONG_B}\n"
        f"Quiz 2, Problem 1, (25 points)\n{LONG_C}\n"
    )
    questions = segmenter.split_questions(raw)
    assert [q.split("\n")[-1] for q in questions] == [LONG_A, LONG_B, LONG_C]
    assert questions[0].startswith("Rules (50 points)")


def test_number_then_keyword_heading():
    assert segmenter.split_questions(f"1 Team Problem: A Mystery\n{LONG_A}\n") == [f"A Mystery\n{LONG_A}"]


def test_cover_grid_numbers_on_the_line_before_question_one():
    raw = (
        "Your PRINTED name is: 1.\n"
        "                                         2.\n"
        "                                         3.\n"
        f" 1. (12 points) {LONG_A}\n"
        f" 2. (11 points) {LONG_B}\n"
        f" 3. (11 points) {LONG_C}\n"
    )
    assert [q[q.index(")") + 2 :] for q in segmenter.split_questions(raw)] == [LONG_A, LONG_B, LONG_C]


def test_repeated_answer_pages_are_not_new_questions():
    raw = (
        f"Problem 1: {LONG_A}\nProblem 2: {LONG_B}\n"
        "Each question is repeated in the following pages.\n"
        f"Problem 1: {LONG_A}\nProblem 2: {LONG_B}\n"
    )
    assert segmenter.split_questions(raw) == [LONG_A, f"{LONG_B}\nEach question is repeated in the following pages."]


def test_tear_off_sheet_labels_are_not_questions():
    raw = (
        f"Problem 1: {LONG_A}\nProblem 2: {LONG_B}\n"
        "Tear off sheet\nProblem 1, Part B\nTear off sheet\nProblem 2, Part B\n"
    )
    questions = segmenter.split_questions(raw)
    assert questions[0] == LONG_A and questions[1].startswith(LONG_B) and len(questions) == 2


def test_a_second_section_with_its_own_numbering_is_kept():
    long_d = "Show that every tree with n vertices has exactly n minus one edges."
    raw = f"Part A\n1. {LONG_A}\n2. {LONG_B}\nPart B\n1. {LONG_C}\n2. {long_d}\n"
    assert segmenter.split_questions(raw) == [LONG_A, f"{LONG_B}\nPart B", LONG_C, long_d]


def test_write_your_name_item_is_not_a_question_even_with_points():
    raw = (
        "Problem 1. [2 points] Information\n"
        "(a) [1 point] Write your name at the top of each page.\n"
        f"Problem 2. {LONG_A}\n"
    )
    assert segmenter.split_questions(raw) == [LONG_A]


def test_dagger_marked_extra_problem_is_its_own_question():
    raw = f"1. {LONG_A}\n2. {LONG_B}\nG1† . {LONG_C}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B, LONG_C]


def test_only_dagger_problems():
    assert segmenter.split_questions(f"G1† . {LONG_A}\n") == [LONG_A]


def test_heading_numbers_follow_each_other():
    assert segmenter._follows((1,), (2,))
    assert not segmenter._follows((1,), (3,))
    assert segmenter._follows((1, 2), (1, 3))
    assert segmenter._follows((1, 2), (2, 1))
    assert not segmenter._follows((1, 2), (3, 1))
    assert not segmenter._follows((1,), (1, 2))


def test_bulleted_keyword_heading():
    raw = f"   • Question 1. {LONG_A}\n   • Question 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_numbered_title_headings():
    raw = f" 1 The L-tower problem\n {LONG_A}\n 2 Double Sums\n {LONG_B}\n"
    assert segmenter.split_questions(raw) == [f"The L-tower problem\n{LONG_A}", f"Double Sums\n{LONG_B}"]


def test_table_rows_ending_in_numbers_are_not_titles():
    raw = f" 1 True or False 40 10\n 2 Fast Fourier Transform 5 1\nProblem 1. {LONG_A}\nProblem 2. {LONG_B}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_line_ranges_cover_each_question():
    raw = f"Cover page\n1. {LONG_A}\n   more of A\n\n2. {LONG_B}\n"
    (a, a0, a1), (b, b0, b1) = segmenter.split_questions_with_lines(raw)
    lines = raw.split("\n")
    assert (a0, a1, b0, b1) == (1, 3, 4, 5)
    assert lines[a0].startswith("1.") and lines[a1 - 1].strip() == "more of A"
    assert lines[b0].startswith("2.")


def test_back_matter_after_the_last_question_is_dropped():
    raw = (
        f"1. {LONG_A}\n2. {LONG_B}\n   7\n"
        "SCRATCH PAPER 1. DO NOT REMOVE FROM THE EXAM.\nYou can use this paper.\n"
        "MIT OpenCourseWare\nhttps://ocw.mit.edu\n"
    )
    questions = segmenter.split_questions_with_lines(raw)
    assert [q[0] for q in questions] == [LONG_A, LONG_B]
    assert questions[1][2] == 2


def test_numbered_parts_inside_a_single_titled_problem_stay_in_it():
    # "1 Title" with parts 1-4, then a second list restarting at 1: the parts
    # outnumber the one title, but they are its parts, not questions.
    raw = (
        " 1 A Protocol for College Admission\n"
        " Design an algorithm with the following properties\n"
        "   1. Every student is assigned to one university.\n"
        "   2. Each university gets its quota of students.\n"
        "   3. There is no pair who would both rather switch.\n"
        "   4. It is the best possible for the students.\n"
        " Here is the algorithm from lecture.\n"
        "   1. Show that the algorithm terminates after NM + 1 days.\n"
        "   2. Show that every student is assigned to one university.\n"
        "   3. Show that each student gets their optimal university.\n"
    )
    result = segmenter.split_questions(raw)
    assert len(result) == 1
    assert result[0].startswith("A Protocol for College Admission")
    assert "optimal university" in result[0]


def test_titled_problems_win_over_their_longer_lists_of_parts():
    raw = (
        " 1 Combinatorial Proof\n"
        " A combinatorial proof establishes an identity by counting.\n"
        "   1. Define a set S.\n"
        "   2. Show that |S| = n by counting one way.\n"
        "   3. Show that |S| = m by counting another way.\n"
        " 2 Counting Practice\n"
        " Briefly justify your answers to the following.\n"
        + "".join(f"   {i}. How many ways can item {i} be arranged on the shelf?\n" for i in range(1, 10))
        + "".join(f"  {i}. How many ways can item {i} be arranged on the shelf?\n" for i in range(10, 12))
    )
    result = segmenter.split_questions(raw)
    assert [r.split("\n")[0] for r in result] == ["Combinatorial Proof", "Counting Practice"]
    assert "item 11" in result[1]


def test_a_section_title_above_continuing_question_numbers_is_not_a_problem():
    # The outer-problem rule needs the title further left than the list. A
    # header at the same margin as questions 1-3 leaves them as the questions.
    raw = f"1 Short Answers\n1. {LONG_A}\n2. {LONG_B}\n3. {LONG_C}\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B, LONG_C]


def test_a_numbered_list_of_instructions_before_the_first_titled_problem():
    # The sheet opens with a method in steps 1-4, then titled problems with
    # their own parts. The steps are not a question, and the parts stay inside.
    raw = (
        " The Four-Step Method\n"
        "   1. Find the sample space. (Use a tree diagram.)\n"
        "   2. Define events of interest.\n"
        "   3. Determine outcome probabilities.\n"
        "   4. Compute event probabilities.\n"
        " 1 The Four-Door Deal\n"
        " There are four doors, with a prize hidden behind one of them.\n"
        "   1. Stu stays with his original door. What is the probability that he wins?\n"
        "   2. Zelda switches to another door. What is the probability that she wins?\n"
        " 2 Earliest Door\n"
        " Now the contestant always switches to the earliest door. What is the chance?\n"
    )
    result = segmenter.split_questions(raw)
    assert [r.split("\n")[0] for r in result] == ["The Four-Door Deal", "Earliest Door"]
    assert "Zelda" in result[0]


# Running headers and footers: the page of each line lets lines repeated at the
# top or bottom of most pages ("Recitation 15 4", a page number) be dropped.


def _paged(*pages: list[str]) -> tuple[str, list[int]]:
    lines = [(n, line) for n, page in enumerate(pages) for line in page]
    return "\n".join(line for _, line in lines), [n for n, _ in lines]


def test_running_headers_are_removed_from_question_text():
    raw, pages = _paged(
        ["Problems for Recitation 15", f"1. {LONG_A}", "   It goes on over the page"],
        ["Recitation 15 2", "   and ends here.", f"2. {LONG_B}"],
        ["Recitation 15 3", f"3. {LONG_C}", "   7"],
    )
    found = segmenter.split_questions_with_lines(raw, pages)
    assert [body for body, _, _ in found] == [
        f"{LONG_A}\nIt goes on over the page\nand ends here.",
        LONG_B,
        LONG_C,
    ]
    # Line numbers still index the original text, header lines included.
    assert [(first, end) for _, first, end in found] == [(1, 5), (5, 6), (7, 8)]
    # Without page information the text is left as it was.
    assert "Recitation 15 2" in segmenter.split_questions(raw)[0]


def test_header_stacked_above_a_page_number_is_removed():
    raw, pages = _paged(
        ["Problem Set 1", f"Problem 1-1. {LONG_A}"],
        ["Problem Set 1", "2", "   more of the first problem", f"Problem 1-2. {LONG_B}"],
        ["Problem Set 1", "3", f"Problem 1-3. {LONG_C}"],
    )
    assert segmenter.split_questions(raw, pages) == [f"{LONG_A}\nmore of the first problem", LONG_B, LONG_C]


def test_numbers_at_page_edges_that_do_not_follow_the_pages_are_kept():
    # A matrix entry or table value at the top of several pages is content,
    # not a page number: page numbers rise with the pages.
    raw, pages = _paged(
        [f"1. {LONG_A}", "   x"],
        ["     4", "   more of the first", f"2. {LONG_B}"],
        ["     4", "   more of the second", f"3. {LONG_C}"],
    )
    assert segmenter.running_header_lines(raw.split("\n"), pages) == set()
    assert segmenter.split_questions(raw, pages)[0] == f"{LONG_A}\nx\n  4\nmore of the first"


def test_numbered_items_at_page_edges_are_not_headers():
    raw, pages = _paged(
        ["Rules", f"1. {LONG_A}"],
        [f"2. {LONG_B}", "   3. Every part restarts the list."],
        ["   3. Every part restarts the list.", f"3. {LONG_C}"],
    )
    assert segmenter.running_header_lines(raw.split("\n"), pages) == set()


def test_back_matter_right_after_a_last_heading_is_not_a_question():
    raw = f"1. {LONG_A}\n2. {LONG_B}\n3.\n MIT OpenCourseWare\n http://ocw.mit.edu\n 6.034 Artificial Intelligence, Fall 2010\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


# A sheet with one unnumbered problem: no heading at all, but real prose.

SINGLE_PROBLEM = (
    "                 Massachusetts Institute of Technology\n"
    "                            Recitation 22\n"
    "                          November 30, 2010\n"
    "Examples 8.2 and 8.7 in the textbook\n"
    "Romeo and Juliet start dating, but Juliet will be late on any date by a random amount X,\n"
    "uniformly distributed over the interval [0, θ]. The parameter θ is unknown.\n"
    " (a) How should Romeo use the lateness on their first date to update the distribution?\n"
    " (b) Find the MAP estimate of θ based on the observation X = x.\n"
    "MIT OpenCourseWare\n"
    "http://ocw.mit.edu\n"
)


def test_an_unnumbered_single_problem_is_one_question():
    [(body, first, end)] = segmenter.split_questions_with_lines(SINGLE_PROBLEM)
    assert body.startswith("Romeo and Juliet start dating")  # not the title block or reading list
    assert body.endswith("observation X = x.")
    assert "(a) How should Romeo" in body
    assert (first, end) == (4, 8)


def test_the_whole_sheet_fallback_needs_real_prose():
    assert segmenter.split_questions("   Recitation 22\n   November 30, 2010\nSee the textbook.\n") == []
    gibberish = " ".join(["Q~¤ ¥§~} yG9<QyHE ­y{ ~{98:8¤ zq"] * 30)
    assert segmenter.split_questions(gibberish) == []


# Found by sweeping all 188 OCW files: tear-off sheets at the end of 6.034
# quizzes and credit lines at the end of 6.041 recitations.


def test_tear_off_sheets_after_the_last_question_are_dropped():
    raw = (
        f"Problem 1 {LONG_A}\nProblem 2 {LONG_B}\n"
        "Tear off sheets—you need not hand in the tear off sheets\n"
        "RULES:\nR0: IF (?X) goes to MIT, THEN (?X) is a muggle\n"
        "This is a tear off sheet, with copies of drawings.\nGraph for Part 2A\n"
    )
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_question_headings_copied_onto_a_tear_off_sheet_are_not_questions():
    raw = (
        f"Problem 1 Rule Systems\n{LONG_A}\nProblem 2 Search\n{LONG_B}\n"
        "Tear off sheet, you need not hand this in\n"
        "Problem 1, Part A\nRules: P0 IF (OR '(?x) is a noob', '(?x) is disenchanted')\n"
        "Problem 1, Part B\nA0: (Trinity is a noob)  A1: (Trinity loves Neo)  A2: (Neo is a noob)\n"
        "Problem 2\n"
        "MIT OpenCourseWare\nhttp://ocw.mit.edu\n6.034 Artificial Intelligence, Fall 2010, terms of use\n"
    )
    assert segmenter.split_questions(raw) == [f"Rule Systems\n{LONG_A}", f"Search\n{LONG_B}"]


def test_credit_lines_are_removed_from_question_text():
    raw = (
        f"1. {LONG_A}\n                Image by MIT OpenCourseWare.\n   Figure 1\n"
        f"2. {LONG_B}\nTextbook problems are courtesy of Athena Scientific, and are used with permission.\n"
    )
    assert segmenter.split_questions(raw) == [f"{LONG_A}\n\nFigure 1", LONG_B]


def test_split_mark_counts_after_the_number():
    # 18.06 exams total a question's parts in its heading: "1 (4+7=11 pts.)".
    raw = f"1 (4+7=11 pts.) {LONG_A}\n2 (5 + 5 + 6 = 16 pts.) {LONG_B}\n3 (12 pts.) {LONG_C}\n"
    assert segmenter.split_questions(raw) == [f"(4+7=11 pts.) {LONG_A}", f"(5 + 5 + 6 = 16 pts.) {LONG_B}", f"(12 pts.) {LONG_C}"]


def test_headers_with_the_page_number_on_alternating_sides_are_one_header():
    # Left pages print "2 Problem Set 11", right pages "Problem Set 11 3". The
    # left-page form also looks like a heading ("2 Problem"), which used to
    # take the place of the real "Problem 2." below it.
    raw, pages = _paged(
        ["Problem Set 11", f"Problem 1. {LONG_A}"],
        ["2 Problem Set 11", f"Problem 2. {LONG_B}"],
        ["Problem Set 11 3", "   more of the second problem", f"Problem 3. {LONG_C}"],
        ["4 Problem Set 11", "   more of the third problem"],
    )
    assert segmenter.split_questions(raw, pages) == [
        LONG_A,
        f"{LONG_B}\nmore of the second problem",
        f"{LONG_C}\nmore of the third problem",
    ]


# The MIT systems-quiz layout (6.828, 6.858, 6.830): questions are indented
# blocks, and the setup they depend on sits at the margin above them.
SYSTEMS_QUIZ = "\n".join(
    [
        "Department of Electrical Engineering and Computer Science",
        "     Write your name on this cover sheet.",
        "I Short questions",
        "     1. [8 points]: Why does xv6 disable interrupts while it holds a spin lock in the kernel?",
        "     Explain briefly what could go wrong otherwise.",
        "     2. [6 points]: Why does the file system log write a commit record last?",
        "II Concurrency",
        "Ben implements a concurrent stack with the following push function, shared by all cores:",
        "void push(int key) {",
        "  head = new(key, head);",
        "}",
        "     3. [8 points]: Give an example of a race in Ben's push function.",
        "     Say which cores do what.",
        "     4. [6 points]: How would you fix the race you found, using a spin lock?",
        "     Show the code.",
    ]
)


def test_section_setup_goes_with_the_question_after_it():
    found = segmenter.split_questions_with_lines(SYSTEMS_QUIZ)
    bodies = [body for body, _, _ in found]
    assert len(bodies) == 4
    assert bodies[1] == "[6 points]: Why does the file system log write a commit record last?"
    assert bodies[2] == (
        "[8 points]: II Concurrency\n"
        "Ben implements a concurrent stack with the following push function, shared by all cores:\n"
        "void push(int key) {\n  head = new(key, head);\n}\n\n"
        "Give an example of a race in Ben's push function.\nSay which cores do what."
    )
    # The question's image starts at the section heading.
    assert [(first, end) for _, first, end in found][1:3] == [(5, 6), (6, 13)]


def test_the_first_question_takes_the_section_heading_above_it():
    body, first, _ = segmenter.split_questions_with_lines(SYSTEMS_QUIZ)[0]
    assert body.startswith("[8 points]: I Short questions\n\nWhy does xv6 disable interrupts")
    assert first == 2


def test_setup_text_needs_indented_question_blocks():
    # With questions at the margin, text between them is part of the question before.
    raw = "\n".join(line.strip() for line in SYSTEMS_QUIZ.split("\n"))
    bodies = segmenter.split_questions(raw)
    assert bodies[1].endswith("II Concurrency\nBen implements a concurrent stack with the following push function, shared by all cores:\nvoid push(int key) {\nhead = new(key, head);\n}")
    assert bodies[2] == "[8 points]: Give an example of a race in Ben's push function.\nSay which cores do what."


def test_labels_drawn_at_the_margin_stay_in_their_question():
    # A figure in the answer space ("emp : eid, name") is not a setup: no line of it is prose.
    raw = "\n".join(
        [
            "     1. [10 points]: Put this table into third normal form and mark the keys of each table.",
            "     Designate foreign keys with an arrow.",
            "emp : eid, name, dno",
            "dept : did, bldg",
            "     2. [3 points]: Which of the properties are enforced by your decomposition?",
            "     Explain your answer in a sentence.",
            "     3. [3 points]: What could an administrator do to enforce the others?",
            "     Explain your answer in a sentence.",
        ]
    )
    bodies = segmenter.split_questions(raw)
    assert bodies[0].endswith("emp : eid, name, dno\ndept : did, bldg")
    assert bodies[1].startswith("[3 points]: Which of the properties")


def test_answer_options_at_the_margin_are_not_setup():
    raw = "\n".join(
        [
            "     1. [4 points]: Which of the following statements about the MapReduce system are true?",
            "     Circle T or F for each statement.",
            "T F A MapReduce job will complete even if one of the worker nodes fails during the job.",
            "T F Map workers send their results directly to reduce workers over the network.",
            "     2. [6 points]: Which of the following statements about two-phase commit are true?",
            "     Circle T or F for each statement.",
            "     3. [6 points]: Why does the presumed abort variant save forced log writes?",
            "     Explain your answer briefly.",
        ]
    )
    bodies = segmenter.split_questions(raw)
    assert "reduce workers over the network" in bodies[0]
    assert bodies[1].startswith("[6 points]: Which of the following statements about two-phase")


def test_one_line_items_under_one_setup_are_one_question():
    raw = "\n".join(
        [
            "I Baggy bounds checking",
            "Suppose that you run the following C code under Baggy bounds checking, with slot size 16.",
            "  char *p = malloc(40);",
            "  char *q = p + X;",
            "For the following values of X, indicate which line will cause Baggy checking to abort.",
            "     1. [2 points]: X = 45",
            "     2. [2 points]: X = 60",
            "     3. [2 points]: X = -5",
            "II Control hijacking",
            "Consider a C function that reads a line into a 40-byte stack buffer with gets() and returns.",
            "     4. [5 points]: Which code pointers can an adversary overwrite in this function?",
            "     Explain briefly how the adversary would do it.",
            "     5. [5 points]: What code could the adversary cause to be executed under XFI?",
            "     Explain briefly how the adversary would do it.",
        ]
    )
    found = segmenter.split_questions_with_lines(raw)
    assert len(found) == 3
    body, first, end = found[0]
    assert body.endswith("abort.\n\n1. [2 points]: X = 45\n2. [2 points]: X = 60\n3. [2 points]: X = -5")
    assert (first, end) == (0, 8)
    assert found[1][0].startswith("[5 points]: II Control hijacking\n")


def test_a_closing_course_feedback_section_is_not_questions():
    raw = "\n".join(
        [
            f"1. [10 points]: {LONG_A}",
            f"2. [10 points]: {LONG_B}",
            "IV 6.828",
            "We’d like to hear your opinions about 6.828, so please answer the following questions.",
            "3. [2 points]: Which papers did you like best this term, and which would you drop?",
            "4. [2 points]: Now that you have completed 6.828, what is the best aspect of 6.828?",
            "End of Quiz",
        ]
    )
    assert segmenter.split_questions(raw) == [f"[10 points]: {LONG_A}", f"[10 points]: {LONG_B}"]


def test_end_of_quiz_sign_off_is_stripped():
    raw = f"1. {LONG_A}\n2. {LONG_B}\n          End of Quiz II\n"
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_numbered_code_lines_do_not_outrun_the_questions():
    # A listing numbered "1." to "6." outnumbers the questions; its lines are not questions.
    code = ["char *p, *q;", "", "p = malloc(48);", "q = malloc(16);", "a = p + 46;", "*a = 0;"]
    raw = "\n".join(
        [
            "Consider the following code fragment:",
            *[f" {n}. {line}" for n, line in enumerate(code, 1)],
            f"      1. [7 points]: {LONG_A}",
            f"      2. [5 points]: {LONG_B}",
            f"      3. [5 points]: {LONG_C}",
        ]
    )
    assert segmenter.split_questions(raw) == [f"[7 points]: {LONG_A}", f"[5 points]: {LONG_B}", f"[5 points]: {LONG_C}"]


def test_headers_with_their_fields_in_either_order_are_one_header():
    # Facing pages: "2 Your name: Quiz 1 (March 14)" and "Quiz 1 (March 14) Your name: 3".
    raw, pages = _paged(
        ["Your name:", f"1. {LONG_A}"],
        ["2 Your name: Quiz 1 (March 14, 2016)", "   more of the first problem", f"2. {LONG_B}"],
        ["Quiz 1 (March 14, 2016) Your name: 3", f"3. {LONG_C}"],
        ["4 Your name: Quiz 1 (March 14, 2016)", "   more of the third problem"],
        ["Quiz 1 (March 14, 2016) Your name: 5", "   and the end of it"],
    )
    assert segmenter.split_questions(raw, pages) == [
        f"{LONG_A}\nmore of the first problem",
        LONG_B,
        f"{LONG_C}\nmore of the third problem\nand the end of it",
    ]


def test_a_header_on_the_only_inner_page_is_removed_when_it_repeats_the_title():
    raw, pages = _paged(
        ["6.042 Mathematics for Computer Science", "Problems for Recitation 13", "1 Asymptotic Notation", LONG_A],
        ["Recitation 13 2", "2 Asymptotic Equivalence", LONG_B, "It ends with a brief justification."],
    )
    assert segmenter.split_questions(raw, pages) == [
        f"Asymptotic Notation\n{LONG_A}",
        f"Asymptotic Equivalence\n{LONG_B}\nIt ends with a brief justification.",
    ]


def test_a_line_that_only_shares_words_with_the_title_is_kept():
    raw, pages = _paged(
        ["Final exam", "The grade you would give yourself, with a brief justification.", f"1. {LONG_A}"],
        ["brief justification.", f"2. {LONG_B}"],
    )
    assert segmenter.split_questions(raw, pages) == [f"{LONG_A}\nbrief justification.", LONG_B]


def test_the_ocw_athena_note_is_removed_from_question_text():
    raw = (
        f"1. {LONG_A}\nThis course makes use of Athena, MIT's UNIX-based computing environment. "
        f"OCW does not provide access to this environment.\n2. {LONG_B}\n"
    )
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B]


def test_tag_topics_by_keyword_reads_ligatures():
    # PDFs often print "fl" as one character: "overﬂow".
    question = "Explain how a stack buffer over\ufb02ow lets an attacker overwrite the return address."
    assert segmenter.tag_topics_by_keyword(question, ["buffer overflow", "sandboxing"]) == ["buffer overflow"]


def test_tag_topics_by_keyword_matches_across_a_line_break():
    assert segmenter.tag_topics_by_keyword("A buffer\n   overflow in the parser", ["Buffer Overflow"]) == ["Buffer Overflow"]


# ---------- shared setup, lead-ins and the numbered-list tie ----------


def test_later_questions_of_a_section_get_its_setup_as_context():
    found = segmenter.segment_questions(SYSTEMS_QUIZ)
    assert [q.context for q in found[:3]] == ["", "", ""]  # question 3 carries the setup in its own text
    assert found[3].text == "[6 points]: How would you fix the race you found, using a spin lock?\nShow the code."
    assert found[3].context == (
        "II Concurrency\n"
        "Ben implements a concurrent stack with the following push function, shared by all cores:\n"
        "void push(int key) {\n  head = new(key, head);\n}"
    )
    assert found[3].context_lines == ((6, 11),)  # the heading to the line before question 3


def test_a_section_heading_alone_is_not_shared():
    # "I Short questions" has no scenario: question 2 needs nothing from it.
    assert segmenter.segment_questions(SYSTEMS_QUIZ)[1].context == ""


SETUP_SECTIONS = "\n".join(
    [
        "I Baggy bounds checking",
        "Consider a system that runs the following code under Baggy bounds checking, with slot size 16:",
        "char buf[32]; gets(buf);",
        "     1. [6 points]: Can an adversary make the program jump to an arbitrary address? Explain why.",
        "     Answer in a sentence or two.",
        "For the next two questions, determine the minimum number of bytes the adversary must provide.",
        "     2. [4 points]: How many bytes make a program running test1 likely to crash, and why?",
        "     Answer in a sentence or two.",
        "     3. [4 points]: How many bytes make a program running test2 likely to crash, and why?",
        "     Answer in a sentence or two.",
        "     4. [4 points]: Would the answers change with a slot size of 32 bytes? Explain why.",
        "     Answer in a sentence or two.",
        "II Browser security",
        "The same origin policy generally does not apply to images or scripts loaded by a page.",
        "     5. [3 points]: Explain why including images from other origins may hurt user privacy.",
        "     Answer in a sentence or two.",
        "     6. [3 points]: Explain why including scripts from another origin can be a bad idea.",
        "     Answer in a sentence or two.",
    ]
)


def test_setups_add_up_within_a_section_and_a_named_scope_ends_where_it_says():
    found = segmenter.segment_questions(SETUP_SECTIONS)
    assert len(found) == 6
    code = "I Baggy bounds checking\nConsider a system"
    lead = "For the next two questions"
    assert found[1].text.startswith("[4 points]: " + lead)
    assert found[1].context.startswith(code) and lead not in found[1].context
    assert found[2].context.startswith(code) and lead in found[2].context  # "the next two questions": 2 and 3
    assert found[3].context.startswith(code) and lead not in found[3].context
    # A new section starts afresh.
    assert found[4].context == "" and found[5].context.startswith("II Browser security\nThe same origin policy")
    assert code not in found[5].context


def test_without_section_headings_a_setup_lasts_until_the_next_one():
    raw = "\n".join(
        line for line in SETUP_SECTIONS.split("\n") if not line.startswith(("I ", "II "))
    )
    found = segmenter.segment_questions(raw)
    assert found[3].context == ""  # after the lead-in's two questions, nothing carries on
    assert found[5].context.startswith("The same origin policy")


LEAD_INS = "\n".join(
    [
        "Name: ______________",
        "Consider the following code for Questions 1 and 2.",
        "int c = 5;",
        "for i=0 to N { t = t + c; }",
        "Question 1. Induction Variables (4 Points)",
        "Identify the basic and dependent induction variables for the inner loop.",
        "Question 2. Induction Variables (4 Points)",
        "Identify the basic and dependent induction variables for the outer loop.",
        "Consider the following loop nest for Questions 3 - 5.",
        "for i=1 to n",
        "   A[i] = A[i+1] + A[i-1]",
        "Question 3. Dependences (6 Points)",
        "Draw the dependences between A[i] and A[i+1] in the iteration space.",
        "Question 4. Dependence Type (4 Points)",
        "What is the type of dependence between A[i] and A[i+1]?",
        "Question 5. Parallelization (6 Points)",
        "Is the loop parallelizable? Explain why or why not.",
        "Question 6. Registers (4 Points)",
        "How many registers does a graph coloring allocator need for this program?",
    ]
)


def test_a_lead_in_that_names_its_questions_goes_with_the_first_of_them():
    found = segmenter.segment_questions(LEAD_INS)
    assert len(found) == 6
    assert found[0].text.startswith("Consider the following code for Questions 1 and 2.\nint c = 5;")
    assert found[0].first == 1
    assert found[1].text.endswith("for the outer loop.")  # no longer ends with the next lead-in
    assert found[1].context.startswith("Consider the following code for Questions 1 and 2.")
    assert found[2].text.startswith("Consider the following loop nest for Questions 3 - 5.\nfor i=1 to n")
    assert found[3].context.startswith("Consider the following loop nest") and found[4].context == found[3].context
    assert found[5].context == ""  # question 6 is outside "Questions 3 - 5"


def test_a_lead_in_must_name_the_next_question():
    raw = LEAD_INS.replace("for Questions 3 - 5", "for Questions 7 - 9")
    found = segmenter.segment_questions(raw)
    assert found[1].text.endswith("for Questions 7 - 9.\nfor i=1 to n\n   A[i] = A[i+1] + A[i-1]")
    assert found[3].context == ""


def test_a_lead_in_to_lettered_parts_stays_in_its_question():
    raw = "\n".join(
        [
            "Problem 1. A coach is fired with probability 9/10 after each loss, never otherwise.",
            "For the following two questions, assume the coach was not fired before the season.",
            "(a) What is the probability that the coach is fired after the first game?",
            "(b) What is the probability that the coach is fired after the second game?",
            "Problem 2. Prove that every tree with n vertices has exactly n - 1 edges.",
        ]
    )
    found = segmenter.segment_questions(raw)
    assert "For the following two questions" in found[0].text
    assert found[1].context == ""


def test_a_numbered_list_inside_a_question_does_not_take_the_next_questions_place():
    raw = "\n".join(
        [
            "    1. [10 points]: Draw the query plan Postgres uses for this query and explain it.",
            "    2. [10 points]: Draw the query plan Postgres uses for the second query and explain it.",
            "    3. [15 points]: Find the query plans for the following four queries and compare them:",
            "      1. SELECT name FROM managers WHERE started > 1980",
            "      2. SELECT name FROM managers WHERE started > 2009",
            "      3. SELECT name FROM managers WHERE started > 2010",
            "      4. SELECT name FROM managers WHERE started > 2011",
            "      a. Explain in a sentence or two why the query plan changes.",
            "    4. [5 points]: Why does the database not use the B+Tree Ben just created?",
            "    5. [5 points]: Would the results change if he used a clustered B+Tree instead?",
        ]
    )
    bodies = segmenter.split_questions(raw)
    assert len(bodies) == 5
    assert bodies[2].endswith("a. Explain in a sentence or two why the query plan changes.")
    assert bodies[3] == "[5 points]: Why does the database not use the B+Tree Ben just created?"


def test_dashed_part_headings_are_sections():
    raw = "\n".join(
        [
            "Part 1 - Query Plans",
            "We show two SQL queries over the NSF database below, and ask about their plans.",
            "    1. [10 points]: Query 1: SELECT name FROM researchers WHERE org = 8;",
            "    Answer in a sentence or two.",
            "    2. [10 points]: Query 2: SELECT title FROM grants WHERE program > 400;",
            "    Answer in a sentence or two.",
            "Part 2 – Access Methods",
            "Ben Bitdiddle is building a database of matchups between the teams of a sport he invented.",
            "    3. [5 points]: Why does the database not use the B+Tree Ben just created?",
            "    Answer in a sentence or two.",
        ]
    )
    found = segmenter.segment_questions(raw)
    assert found[0].text.startswith("[10 points]: Part 1 - Query Plans\nWe show two SQL queries")
    assert found[1].context.startswith("Part 1 - Query Plans")
    assert found[1].text.endswith("Answer in a sentence or two.")
    assert found[2].text.startswith("[5 points]: Part 2 – Access Methods\nBen Bitdiddle")


def test_a_section_heading_without_a_word_still_starts_the_next_setup():
    raw = SETUP_SECTIONS.replace("II Browser security", "II E1000")
    found = segmenter.segment_questions(raw)
    assert not found[3].text.endswith("II E1000")
    assert found[4].text.startswith("[3 points]: II E1000\nThe same origin policy")


def test_text_printed_beside_a_lone_mark_count_joins_it():
    raw = "\n".join(
        [
            "     6. [6 points]: Why does xv6 hold the lock while it scans the process table?",
            "     Explain briefly.",
            "     7. [6 points]:",
            "                   Suggest a solution to the link problem that achieves the performance of",
            "     embedded inodes without sacrificing correctness.",
            "     8. [6 points]:",
            "  A. True / False  The kernel can always tell which process caused a page fault.",
            "  B. True / False  The kernel can always tell which instruction caused a page fault.",
        ]
    )
    bodies = segmenter.split_questions(raw)
    assert bodies[1] == (
        "[6 points]: Suggest a solution to the link problem that achieves the performance of\n"
        "embedded inodes without sacrificing correctness."
    )
    assert bodies[2].startswith("[6 points]:\nA. True / False")  # options keep their own lines


def test_a_part_after_a_lone_mark_count_keeps_its_line():
    raw = "Problem 1. [15 points]\n (a) [8 pts] Find a number x such that 11x = 1 (mod 113).\n(b) [7 pts] Find y.\nProblem 2. [5 points] Prove that the sum of two even numbers is even."
    assert segmenter.split_questions(raw)[0].startswith("[15 points]\n")


def test_an_answer_key_after_the_questions_is_not_questions():
    raw = "\n".join(
        [
            f"  1. {LONG_A}",
            f"  2. {LONG_B}",
            f"  3. {LONG_C}",
            "Answers",
            "  1. A stack is last in, first out; a queue is first in, first out.",
            "  2. Halve the range each step: O(log n) comparisons in the worst case.",
            "  3. 2a + 2b = 2(a + b), which is even.",
        ]
    )
    assert segmenter.split_questions(raw) == [LONG_A, LONG_B, LONG_C]


def test_a_question_asking_for_answers_is_kept():
    raw = f"1. {LONG_A}\nAnswers: write them in the boxes below.\n2. {LONG_B}\n"
    assert segmenter.split_questions(raw)[0].endswith("Answers: write them in the boxes below.")


def test_problem_headings_that_open_each_page_are_not_headers():
    # Each problem starts a page with "Problem N" alone on its line: the
    # number changes like a page number would, but it is the heading.
    raw, pages = _paged(
        ["Final exam", "Problem 1", f"  {LONG_A}", "     1"],
        ["Problem 2", f"  {LONG_B}", "     2"],
        [f"  {LONG_B} Continued.", "     3"],
        ["Problem 3", f"  {LONG_C}", "     4"],
    )
    assert segmenter.split_questions(raw, pages) == [LONG_A, f"{LONG_B}\n{LONG_B} Continued.", LONG_C]


def test_a_problem_heading_repeated_over_its_pages_is_a_header():
    raw, pages = _paged(
        ["Problem 1", f"  1. {LONG_A}"],
        ["Problem 1", f"  2. {LONG_B}"],
        ["Problem 1", f"  3. {LONG_C}"],
    )
    assert segmenter.running_header_lines(raw.split("\n"), pages) == {0, 2, 4}


def test_asking_for_your_name_and_id_is_not_a_question():
    raw = "\n".join(
        [
            "Problem 1: your information",
            "1.1. Your name and MIT ID:",
            "1.2. The grade you would give to yourself + brief justification:",
            f"Problem 2 {LONG_A} {LONG_B}",
            f"Problem 3 {LONG_C} {LONG_B}",
        ]
    )
    assert segmenter.split_questions(raw) == [f"{LONG_A} {LONG_B}", f"{LONG_C} {LONG_B}"]


def test_a_first_line_printed_above_its_lone_mark_count_goes_back_after_it():
    raw = "\n".join(
        [
            "     9. [8 points]: Suggest an alternative design for the log that does not assume",
            "     any long-running user process.",
            "                   Ben proposes another strawman alternative: simply use chroot() to",
            "     10. [6 points]:",
            "     run each service process in a separate directory root. Explain why Ben's approach",
            "     is faulty.",
            "     11. [6 points]:",
            "     xv6 holds the lock while it scans the process table. Why?",
        ]
    )
    bodies = segmenter.split_questions(raw)
    assert bodies[0].endswith("any long-running user process.")
    assert bodies[1] == (
        "[6 points]: Ben proposes another strawman alternative: simply use chroot() to\n"
        "run each service process in a separate directory root. Explain why Ben's approach\n"
        "is faulty."
    )
    assert bodies[2].startswith("[6 points]:\nxv6 holds")  # nothing above it to lift
