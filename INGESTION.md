# Ingestion accuracy

How well uploads are split into questions, measured on a fixed set of hand-labelled exams. This is tracked the way `BENCHMARKS.md` tracks latency: every segmenter change is scored against the same set, and the result is recorded here.

The Phase 2 target is **precision and recall of at least 95%**.

## Test set

47 documents from the MIT OpenCourseWare files in `data/ocw/` (CC BY-NC-SA), covering the six original demo courses and five of the seven core CS courses added in December 2026, and holding 306 questions, in two parts:

- **dev**: 36 documents, 239 questions. These were used while developing the segmenter. The first 25 (119 questions) are 16 exams and quizzes and 9 practice sheets (a quiz review, a problem set, six recitations and a tutorial). They were chosen to cover the layouts the courses use, including the ones the baseline handled worst. Four 6.042 recitations (7, 15, 16 and 17) were added after a layout the first 24 did not cover was found on the live site: see "Titled problems with numbered parts" below. Four more (6.041 recitation 22, 6.034 quiz 1 2010 and quiz 2 2009, and 18.06 exam 2 Fall 2011) were added with the rules in "Headers, single-problem sheets and a corpus sweep". Three more (6.828 quiz 2 2010, 6.858 quiz 1 2010, 6.830 quiz 1) were added with "Section setup, course feedback and other systems-quiz fixes". Five more (6.858 quiz 1 2011, 6.035 quiz 3 2009, 6.830 problem set 2, 6.035 practice quiz 1, 6.867 final 2003) were added with "Shared setup, lead-ins and a second sweep". In all, 33 documents and 224 questions.
- **heldout**: 11 documents, 67 questions. These were labelled before the rules they test were written and scored without tuning on their output. The first 7 (31 questions) date from the heading-chain segmenter; 6.828 quiz 1 2011, 6.858 quiz 2 2012 and 6.004 quiz 1 (25 questions) were added with the section-setup rules, and 6.858 quiz 1 2012 (11 questions) with the shared-setup rules. Each file has `"split": "heldout"`.

Each `data/golden/<name>.json` names its PDF and lists the questions, each by a phrase from its first lines and one from its last lines. A file may also list `running_headers`, text printed at the top or bottom of its pages ("Recitation 15 4", "6.006 Quiz 1 Name"). The labelling rules:

- A question is a top-level numbered problem. Its parts (a), (b), its numbered sub-steps and its multiple-choice options belong to it.
- Cover pages, grading grids, instructions, formula sheets, review notes, reading assignments and "write your name" items are not questions.
- A question repeated on a later answer page is the same question, so the copy is not a new one.
- Setup printed before a question belongs to the question right after it: a section heading ("II Concurrency and RCU") with its scenario, code or table, or a paragraph between two questions ("Suppose now that you delete xyzzy..."). A run of numbered items that are each only a value to try under one setup ("1. [2 points]: X = 45, Y = 0", "2. [2 points]: X = 60, Y = 0") is one question.
- A question that needs setup printed before an earlier question (the listing it asks about, "Consider the following loop nest for Questions 8 - 14") lists a phrase from that setup as `context`. Questions are shown one at a time, so the question must carry it. The setup's text still belongs to the first question after it.
- Course-feedback items ("What is the best aspect of 6.828?") are not questions.
- Matrices and diagrams extract as scrambled text, so phrases are taken from readable text only.

Three files have fonts with no character mapping, so their text layer extracts as gibberish: the 2011 18.06 exam 3 and final, and 6.035 practice quiz 3. Their golden files say `"ocr": true` and are scored through the OCR fallback; labels were still taken from the page images, with phrases that avoid maths. Without Tesseract installed, `bench/ingest_eval.py` and the label tests skip them and say so.

## Scoring

`bench/ingest_eval.py` runs the same extraction (OCR fallback included) and segmentation as the ingestion worker. A returned question is **right** when it contains one labelled question's start and end phrases and no other labelled question's start. Each labelled question can be matched once. From that:

- **precision** = right / returned
- **recall** = right / labelled

Merged questions, questions cut in two, repeated copies and cover pages taken for questions all count as mistakes, and so does a question whose text still holds one of its file's `running_headers`, or a question with a `context` label whose phrase is in neither its text nor the context shown above it. The scorer reads each line's page from the extractor, as the worker does, so running headers can be removed. `backend/tests/test_ingest_eval.py` checks in CI that the labels still match the PDFs and that the scorer catches each kind of mistake.

## Results

| Version | Set | Returned | Right | Precision | Recall | F1 | Documents fully right |
|---|---|---:|---:|---:|---:|---:|---:|
| baseline (regex segmenter) | dev | 209 | 74 | 35.4% | 75.5% | 48.2% | 7 / 17 |
| heading chains, first held-out run | heldout | 30 | 29 | 96.7% | 93.5% | 95.1% | 6 / 7 |
| heading chains | dev | 98 | 98 | 100% | 100% | 100% | 17 / 17 |
| heading chains | heldout | 31 | 31 | 100% | 100% | 100% | 7 / 7 |
| heading chains, before the titled-problem rule | dev (20) | 143 | 99 | 69.2% | 92.5% | 79.2% | 17 / 20 |
| heading chains + titled-problem rule | dev (20) | 107 | 107 | 100% | 100% | 100% | 20 / 20 |
| titled-problem rule, preamble lists allowed | dev (21) | 110 | 110 | 100% | 100% | 100% | 21 / 21 |
| heading chains + titled-problem rule | heldout | 31 | 31 | 100% | 100% | 100% | 7 / 7 |
| titled-problem rule, scored with running headers and 4 new labels | dev (25) | 118 | 64 | 54.2% | 53.8% | 54.0% | 10 / 25 |
| titled-problem rule, scored with running headers | heldout | 31 | 18 | 58.1% | 58.1% | 58.1% | 3 / 7 |
| + running headers, single-problem sheets, sweep fixes | dev (25) | 119 | 119 | 100% | 100% | 100% | 25 / 25 |
| + running headers, single-problem sheets, sweep fixes | heldout | 31 | 31 | 100% | 100% | 100% | 7 / 7 |
| running headers, before the section-setup rules, 6 new labels | dev (28) | 171 | 127 | 74.3% | 80.9% | 77.4% | 25 / 28 |
| running headers, before the section-setup rules, 6 new labels | heldout (10) | 63 | 45 | 71.4% | 80.4% | 75.6% | 8 / 10 |
| ... on the 3 new dev labels only | dev (3) | 52 | 8 | 15.4% | 21.1% | 17.8% | 0 / 3 |
| ... on the 3 new held-out labels only | heldout (3) | 32 | 14 | 43.8% | 56.0% | 49.1% | 1 / 3 |
| + section setup, course feedback, code lines, headers, ligatures | dev (28) | 157 | 157 | 100% | 100% | 100% | 28 / 28 |
| + section setup, course feedback, code lines, headers, ligatures | heldout (10) | 56 | 56 | 100% | 100% | 100% | 10 / 10 |
| section setup, before the shared-setup rules, with context labels and 6 new labels | dev (33) | 231 | 179 | 77.5% | 79.9% | 78.7% | 27 / 33 |
| section setup, before the shared-setup rules, with context labels and 6 new labels | heldout (11) | 67 | 54 | 80.6% | 80.6% | 80.6% | 8 / 11 |
| ... on the 5 new dev labels only | dev (5) | 74 | 24 | 32.4% | 35.8% | 34.0% | 0 / 5 |
| ... on the new held-out label only | heldout (1) | 11 | 6 | 54.5% | 54.5% | 54.5% | 0 / 1 |
| ... on the 3 files given context labels only | dev 1, heldout 2 | 30 | 20 | 66.7% | 66.7% | 66.7% | 0 / 3 |
| + shared setup, lead-ins, marks lines, answer keys, page-opening headings | dev (33) | 224 | 224 | 100% | 100% | 100% | 33 / 33 |
| + shared setup, lead-ins, marks lines, answer keys, page-opening headings | heldout (11) | 67 | 67 | 100% | 100% | 100% | 11 / 11 |
| OCR fallback, before (unreadable files rejected) | dev (3 OCR files) | 0 | 0 | 0% | 0% | 0% | 0 / 3 |
| + OCR fallback | dev (31) | 172 | 172 | 100% | 100% | 100% | 31 / 31 |
| + OCR fallback | heldout (10) | 56 | 56 | 100% | 100% | 100% | 10 / 10 |

The baseline was not scored on the held-out set, which was labelled later. Per-document results are in `bench/results/ingest/` (`shared-setup.json` is the current version; `before-shared-setup.json` scores the previous segmenter on the same 44 labels; `section-setup.json`, `before-section-setup.json`, `running-headers.json` and `before-running-headers.json` are earlier rounds').

The drop in the two "scored with running headers" rows is the stricter scoring, not a regression: the old segmenter split those documents the same way, but 64 of its questions still carried a page header (51 dev, 13 held-out). On the four new files it found 1 of 18.06 exam 2's 4 problems, nothing on 6.041 recitation 22, and a tear-off copy as an extra question on each 6.034 quiz. Ignoring headers it scored 115 of 118 returned right on dev and 31 of 31 on held-out.

**Read the 100% rows with care.** The dev set shaped the rules. The held-out set's first run (96.7% / 93.5%) is the honest estimate for unseen exams. Its one miss was a heading style the rules did not know: the dagger-marked graduate problems "G1†" that 10 of the 6.041 problem sets use. The rule added for it is specific to that convention. The next layout-specific change should be checked against freshly labelled exams, not these.

### How the heading-chain segmenter works

Every line that could start a question is a candidate:

- keyword headings, including "Quiz 2, Question 1", "Problem 3-1" and "1 Team Problem:"
- numbers with a separator ("1.", "2)")
- numbers before a mark count ("4 (10 marks)", "3 (9 + 12 + 9 pts.)")
- short numbered title lines ("2 Double Sums")
- dagger-marked extra problems ("G1†.")

Any of these may follow a bullet. Candidates are grouped by style: keyword headings by numbering depth, and numbered ones by indentation. The questions are the group whose numbers run 1, 2, 3… furthest, with explicit Problem or Question headings preferred. A list inside a question restarts at 1, so it can never outrun the questions' own numbering. That removes the baseline's main failure without needing font sizes or bold.

After the main run, a later run of the same style is handled in one of two ways:

- A run that repeats earlier questions (answer pages), has almost no text or says "tear off", or starts after back matter such as a tear-off sheet, ends the question before it.
- Any other run is kept as a further section.

Separately, ingestion now rejects PDFs whose extracted text is gibberish (fonts with no character map) with an error asking for another copy, instead of storing nonsense. The two 2011 18.06 files are the only ones in the OCW set it flags. (Such files are now read by OCR first: see "OCR fallback for unreadable text".)

### Titled problems with numbered parts

The first 24 documents scored 100%, yet questions on the live site were missing their context: "2. ∀i, ui gets assigned ni students." with the problem it belongs to cut away. The source was a layout none of the 24 had. Several 6.042 recitations are titled problems ("1 A Protocol for College Admission") whose numbered parts ("1.", "2.", ...) outnumber the titles. The rule that a nested list restarts at 1 and so cannot outrun the questions fails when a sheet has one problem, or a few problems with long lists. Recitation 7 returned its 7 parts as 7 questions, and recitation 15 returned 28 pieces for 4 problems.

The fix: when a group of title or keyword headings starts at 1, sits at least two columns further left than the first heading of the chosen run, and starts before it, that run is nested inside those problems, and the titles are the questions. A bare "1." further left does not qualify, and neither does a title at the same margin as the list (a section header above questions 1, 2, 3 stays a header).

Across all 188 OCW files the change moves 9 documents, all 6.042 recitations (5, 7, 8, 9, 13, 14, 15, 16, 23), and each now returns exactly its titled problems. Three of them were labelled and added to the dev set. As with the earlier rules, these labels were made while writing the fix, so they show the fix works on the layout. They are not an independent estimate.

A tenth, recitation 17, was found on the live site afterwards. It opens with a numbered list of instructions ("The Four-Step Method", 1 to 4) before problem 1, so the titles did not start first and the rule passed over them. The titles now also qualify when there are at least two of them. Across the 188 files this moves only recitation 17 (6 pieces to its 3 problems), which was labelled and added to the dev set.

### Headers, single-problem sheets and a corpus sweep

**Running headers and footers.** "Recitation 15 4" (course and page number) stayed at the end of questions, and headers printed mid-question stayed inside them. The extractor already knows each line's page, so the segmenter now takes it (`split_questions_with_lines(text, pages)`; the worker and the eval pass it). Each page's outermost lines are peeled from the top and bottom, up to four deep: a line goes when its text, with numbers ignored and a page number at either end dropped ("2 Problem Set 11" on left pages and "Problem Set 11 3" on right ones match), sits at the edge of at least half the pages with text, and of two or more. Two guards keep real content: a line needs a two-letter word, or must be a page number that keeps step with the page index (so a table value or matrix entry at the edge of several pages stays); and a numbered item ("12. 55n") is never a header, since lists run across page breaks. Header lines are removed from the text only; the line ranges, and so the cropped question images, are unchanged.

Across the 188 files this changes the text of 106 documents' questions and no question counts. Every removed line was checked: page numbers (235, each equal to its page index or one more), the 6.041 four-line block ("Massachusetts Institute of Technology", the department, "6.041/6.431: Probabilistic Systems Analysis", "(Fall 2010)"), "Recitation N M", "Final Exam", "Midterm", "6.006 Quiz 1 Name", "6.046J/18.410J Quiz 1 Name", "Problem Set N", "Problem Session N" and "Page N". In 6.042 problem sets 5 and 11 the left-page header "4 Problem Set 5" had been read as the heading of problem 4 ("4 ... Problem"), cutting problem 3's parts into problem 4; with the header gone the real "Problem 4." heads it. Using the research agent's check (lines recurring at about the same height on half the pages of files with 3 or more pages), 151 of 552 questions held such a line with words in it with header removal turned off, and none do with it on; the 27 left by its looser count are numbers inside tables and code.

**Unnumbered single-problem sheets.** 6.041 recitation 22 is one problem with parts (a) to (g) and no number, so it had no heading and the upload failed with "No questions found". When the normal split finds nothing, the segmenter now takes the sheet as one question, from the first line at the left margin that runs most of the text's width (which passes over the centred title block and "Examples 8.2, 8.7, ... in the textbook") up to the back matter. It needs at least 200 characters of text that passes the gibberish check, so empty or scanned PDFs, title-only pages and fonts without a character map still fail with the existing errors. Because it only runs when nothing else was found, no document that splits today can change; in the corpus it moves only recitation 22 (0 to 1). The other file with no questions, the 2011 18.06 exam 3, is gibberish and stays empty.

**Corpus sweep.** Segmenting all 188 files and looking for very short or very long questions, questions starting mid-sentence, repeated openings and leftover page furniture found three more general defects, now fixed:

- Tear-off sheets headed "Tear off sheets", "Tear-off sheet" or "This is a tear off sheet" were not back matter, so the last question of five 6.034 quizzes and finals ran on into copies of rules, trees and tables.
- Headings copied onto those sheets ("Problem 1, Part B") became questions: 6.034 quiz 1 2010 and quiz 2 2009 returned 3 for 2. A later run of headings that starts after back matter is now cut, and the "almost no text" test ignores the licence page. Both files were labelled.
- Credit lines ("Textbook problems are courtesy of Athena Scientific, and are used with permission.", "Image by MIT OpenCourseWare.") stayed at the end of 16 6.041 and 6.042 questions; they are removed like "Page 3 of 12" footers.

A note from the research agent led to one more: headings whose mark count totals the parts, "3 (9 + 12 + 9 pts.)" or "1 (4+7=11 pts.)", were not seen. In the text-layer files only the 18.06 Fall 2011 exam 2 has one, and it returned 2 questions (problems 2 to 4 merged); it now returns its 4 and was labelled.

All four new labels were made while writing the fixes, so like the earlier dev files they show the rules work on these layouts, not how they do on unseen exams.

### Section setup, course feedback and other systems-quiz fixes

Seven core CS courses were added to `data/ocw/` in December 2026 (6.004, 6.005, 6.035, 6.828, 6.830, 6.858, 6.867), bringing the corpus to 258 PDFs. Their quizzes showed layouts the rules had not met. Six of them were labelled from the PDFs before any rule below was written, and the segmenter of the time was scored on them first (`before-section-setup.json`): 8 of 38 questions right on the three dev files and 14 of 25 on the three held-out ones (6.004 quiz 1 was already right).

**Setup belongs to the next question.** In the MIT systems-quiz layout (6.828, 6.858, 6.830 quizzes and 6.830 problem sets) questions are printed as indented blocks, "5. [8 points]: ...", and what they depend on sits at the left margin before them: a section heading ("II Concurrency and RCU") with its scenario, code or table, or a paragraph between two questions. That text ended up at the end of the question before, so a learner saw "What are the verification states needed at location marked (1)?" without the code, and the previous question carried code it did not need. Now, when at least three quarters of a document's question headings sit four or more columns right of its margin and the questions' own lines stay at their heading's column, the first line after a question that is back at the margin starts the next question's setup if, from there on, some margin line is a section heading or a full line of prose (50 characters). Answer options and T/F rows at the margin ("A. ...", "T F ...") and stray marks ("F F" beside a figure) never start a setup, and margin text with no prose (the labels of an example drawn in the answer space, 6.830 quiz 1 problem 5) stays with its question. The first question takes the section heading above it (up to 120 lines back) with what follows. The setup goes before the question text, after its mark count so the app still shows "[8 points]" as the mark badge, and the question's line range, so its cropped image, starts at the setup. Setup is attached to the first question after it only: in "I XFI" four one-line questions share one listing, and questions 2 to 4 do not repeat it. (Since "Shared setup, lead-ins and a second sweep", questions 2 to 4 show it as context.)

**One-line items under one setup are one question.** 6.858 quiz 1 2010 opens with a setup and eight items "1. [2 points]: X = 45, Y = 0" to "8. [2 points]: X = −10, Y = 20", each only a value to try (two were too short to be kept at all). When a question with a setup has under 40 characters of its own, it and the following items of under 40 characters without a setup are one question, with their numbers kept. This is the only case in the corpus (19 pieces to 12 in that file, before the feedback rule).

**Course feedback is back matter.** Every 6.828 and 6.858 quiz ends with a section such as "IV 6.828 / We'd like to hear your opinions about 6.828", whose 2 to 4 items ("What is the best aspect of 6.828?") were returned as questions. That section now ends the last question, and the items in it are dropped. "End of Quiz" sign-offs are stripped like "Good luck!".

**Numbered code lines.** 6.858 quiz 1 2013 lists a fragment numbered "1. char *p, *q;" to "16. f = p + 8;", as long a run as its 16 questions and further left, so it was taken for the questions and the quiz came out as 2 pieces. It had been left out of the manifest. A run whose median item is under 20 characters is now ranked below runs of real questions. The quiz now splits into its 13 questions (plus 3 feedback items, dropped), and is back in the manifest.

**Page furniture.**

- Header words are compared in any order, so facing pages that print "2 Your name: Quiz 1 (March 14, 2016)" and "Quiz 1 (March 14, 2016) Your name: 3" are one header (both 6.005 quizzes).
- On a sheet with one inner page a header cannot repeat. A line at the top or bottom of a later page is now also a header when, page number aside, it is the start or end of one of the first page's first six lines and at least half of it: "Recitation 13 2" under "Problems for Recitation 13", "Problem Set 7" (and the bare "2" beside it) under "Problem Set 7". This clears all 22 sheets listed as a gap in the previous round and two repeated 6.041 date lines; a test checks that a line merely ending like a title line ("brief justification.") stays.
- OpenCourseWare's note "This course makes use of Athena, MIT's UNIX-based computing environment. OCW does not provide access to this environment." is removed like a credit line.
- The 6.867 "Cite as: ..." footer, the 6.828/6.858 "Name:" footers and the 6.830 "6.830 Fall 2008, Quiz 1" headers, reported by the course-gathering pass, were already removed by the running-header rule; the new 6.830 golden file lists two of them as running headers.

**Ligatures.** PDFs print "fi" and "fl" as one character, so 643 of the corpus's questions held words like "overﬂow" and "ﬁle": the keyword topic fallback never matched "buffer overflow", and search for "file" missed them. The extractor now spells out the seven Latin ligatures (U+FB00 to U+FB06). Nothing else is normalized, so superscripts and other maths stay as printed, and since only characters inside a line change, line numbers and positions (and the cropped images) are unaffected. Keyword tagging also compares NFKC-folded text with spacing collapsed. With the corpus's topics, keyword-tagged questions go from 419 to 442 of 1,259 (6.858: 23 to 38).

**Unreadable fonts.** The course-gathering pass reported that 6.035's 2006 quiz 2 and 2005 practice quiz 3 (left out of the manifest) were not flagged as unreadable. They are: 2% and 0.5% of their words are common English words, against at least 18% in readable files, so `looks_unreadable` rejects both. No change was needed.

**Corpus impact** (all 257 PDFs plus the re-added 6.858 quiz 1 2013, before and after these rules): 1,308 questions become 1,259. Question counts change in 19 documents: 6.858 quiz 1 2010 (19 to 9: the eight one-line items become one question, three feedback items go), and the other eight 6.828 quizzes and ten 6.858 quizzes, which each lose only their 1 to 4 feedback items (6.828 quiz 2 2008 has none). Setup moves in 23 documents: all 9 6.828 quizzes, the 11 6.858 quizzes that were in the corpus, and 6.830 quizzes 1 and 2 and problem set 2; every moved setup was checked. In 6.830 quiz 2 the check found T/F rows printed at the margin being taken for setup, which is why they are excluded. In 6.830 problem set 2 an earlier mistake remains (a numbered list of queries in part 1 takes the place of question 4, fixed in the next round), but the part 2 and part 3 setups now open the right questions instead of ending the wrong ones. Header and note removal changes the text of 27 documents (26 not touched by the rules above) and no counts; ligature spelling changes the text of 194 documents and nothing else. Per course, the seven new courses go from 6.004 150, 6.005 10, 6.035 50, 6.828 142, 6.830 55, 6.858 180 (11 files), 6.867 56 to 150, 10, 50, 114, 55, 159 (12 files), 56; the six original courses are unchanged in count.

**How far to trust the scores.** The three held-out files were labelled before the rules were written, and no rule was changed after they were scored: their first score with the setup rule was 56 of 63 returned right, every miss a feedback item, the next rule already planned. But they share the systems-quiz layout with the dev files, and I read their text while labelling, so they show the rules handle more quizzes of the same template, not that they generalize to other layouts.

### Shared setup, lead-ins and a second sweep

Four exams were labelled from the PDFs before any rule below was written, three dev (6.858 quiz 1 2011, 6.035 quiz 3 2009, 6.830 problem set 2) and one held out (6.858 quiz 1 2012). `context` phrases were added to three existing files whose questions need setup printed before an earlier question (6.858 quiz 1 2010 dev; 6.828 quiz 1 2011 and 6.858 quiz 2 2012 held out). The segmenter of the time scored 221 of 275 right on that set (`before-shared-setup.json` now holds the score on all 44 labels: 233 of 291). Two more dev files, 6.035 practice quiz 1 and 6.867 final 2003, were labelled from their PDFs during the sweep, each before its fix. The held-out file and the three context-labelled ones scored 67 of 67 the first time they were run against the shared-setup and lead-in rules. No rule was changed after that run, and the later rules left them unchanged.

**Setup shared by several questions.** "Consider the following loop nest for Questions 8 - 14" and its code belong to question 8 by the labelling rules. Questions are shown one at a time, though, so questions 9 to 14 asked about code the learner could not see. Two designs were possible. Repeating the setup in each question's text would break the rule that a question's text is what is printed for it, would make every later question start with the same paragraphs, and would show the repetition in the text view. Instead a question gets a separate `context`: setup printed before an earlier question that it depends on too.
- Which questions get it: a setup that names its questions ("for Questions 8 - 14", "Questions 3 and 4", "the next four questions") serves exactly those. Any other setup serves the rest of its section, and setups in one section add up, so the third question after "II Concurrency" gets the section scenario and the code printed before the second. Where there are no section headings, a setup serves the questions up to the next setup. A section heading alone ("III Stacks") is not shared.
- Where it is shown: the question image stacks the setup's crop above the question's own, under a thin grey rule. The question keeps priority in the height budget, and the setup keeps at least 40% of it. The text view shows the context above the question in a box labelled "Setup, shared with earlier questions", including in "Show as text". `questions.context` and `draft_questions.context` are new nullable columns (migration 0009), `QuestionOut` and `DraftOut` return it, and publishing copies it.
- Questions are hashed and topic-tagged with their context, so the same wording under different code stays two questions.

**Lead-ins outside the indented layout.** In 6.035 quiz 3 2009 the questions are "Question 1. Induction Variables (4 Points)" at the margin, so the setup rule (which needs indented question blocks) never fired, and "Consider the following loop for Questions 3 and 4:" with its listing ended question 2. A margin line that starts with a capital and names the next question by number, or by count ("the next two questions", at least two), in its first sentence now starts that question's setup in any layout. For question 1 it is looked for up to 60 lines above. A count lead-in followed by lettered parts ("the following two parts: (a) ...") stays inside its question.

**Numbered lists inside a part.** In 6.830 problem set 2, question 3 lists four queries "1." to "4." at a deeper indent. That run was as long as the questions' own 1 to 4 before part 2, the tie went to the list, and its "4." took question 4's place. Between equally long runs a heading now follows one at its own column. "Part 1 - Title" (with a hyphen or dash) is a section heading. A section heading with no three-letter word ("IV E1000") starts a setup instead of ending the question before.

**Text displaced from a lone mark count.** "7. [6 points]: Suggest a solution ..." is printed as one line. The extractor sometimes puts the text on a line of its own that keeps its column, so the question showed "[6 points]:" and then a deeply indented line, which the app lays out as a code block. When that line is at least four columns deeper than the lines after it and is prose (not "A. True / False", not a part "(a) [8 pts]", not a stray formula symbol), it now follows the marks. Less often the text comes out a line *above* the heading: 6.858 quiz 1 2009's "Ben proposes another strawman alternative to OKWS: simply use chroot() to" ended question 9, and question 10 began "run each service process ...". When the marks are alone on their line, the line above is at least four columns deeper and stops mid-sentence, and the next line goes on in lower case, that line moves back after the marks.

**Second corpus sweep.** All 258 PDFs were segmented and checked for questions under 80 characters, questions that start mid-sentence, early references to "above" or "the previous question" with no context shown, questions ending in a colon, and questions starting with figure labels. Before this round's rules and after them:

| Check | Before | After | What is left |
|---|---:|---:|---|
| under 80 characters | 23 | 15 | short but whole: 6.035 practice quiz 1's one-line grammar questions, 18.06/6.041 one-liners, and the three "location marked (N)" questions, which now carry their listing as context |
| starts mid-sentence | 13 | 11 | identifiers that start lower case ("xv6", "bget", "swtch"), figure labels, the unreadable 18.06 final, and 6.041 recitation 5 (lines out of order) |
| "above"/"previous" early, no context | 23 | 8 | figures printed before the problem (6.004 tutorial 16, 6.035 quiz 3's CFG), formulas, and references to other problems by name |
| ends with a colon | 26 | 25 | answer blanks ("Committed: Aborted:"), which are printed that way |
| starts with figure labels | 10 | 12 | plots extracted as numbers; the image shows them (the 2 new ones are 6.867 final 2003's problems, previously one question) |

Three more general defects were found and fixed:
- **Answer keys.** 6.035's practice quiz 1 prints its 12 questions, then "Answers" and the numbers 1 to 12 again with the answers, which came out as 10 more questions. A line holding only "Answers", "Solutions" or "Answer Key" is now back matter, so the numbered run after it is cut like a tear-off copy. The code before scored 12 right of 22 returned on it.
- **Problem headings at the top of each page.** 6.867's 2003 final starts each problem's page with "Problem N" alone on its line. With numbers ignored, those lines were at the edge of most pages, so they were removed as a running header and the exam came out as one question. A line that is only a Problem, Question or Exercise heading is now a header only when the same number repeats. The code before scored 0 of 4 on it.
- **Name and ID items.** That exam's problem 1 asks for the student's name, ID and self-assessed grade. "Your name and ..." near the start of a short item now marks it as an instruction, like "Write your name".

**Corpus impact** (all 258 PDFs, before and after this round): 1,259 questions become 1,252, and an estimated full load goes from 1,258 to 1,251 questions after per-course deduplication. Every moved document was checked:
- Lists inside a part: 6.830 problem set 2 (part 1's setup now opens question 1, and the real question 4 is back) and 6.042's 2008 final (problem 1 no longer opens with the cover grid "Problem 1 2 3 ... Total").
- Lead-ins: only 6.035 quiz 3 2009.
- "IV E1000": only 6.828 quiz 2 2011.
- Shared setup: no question text changes. 145 questions in 25 documents get context: 6.035 quiz 3 2009 (12), all 9 6.828 quizzes, 6.830 quizzes 1 and 2 and problem set 2, and all 12 6.858 quizzes. The median context is 627 characters. The longest are 3,640 (6.830 problem set 2 questions 7 to 9) and 3,614 (6.828 quiz 2 2010 questions 9 and 10), where a section's scenario and later listings add up. Every context was read.
- Displaced mark lines: 28 questions in 11 systems quizzes join their text to the marks, layout only. The line printed above its heading moves in 6.858 quiz 1 2009 only.
- Answer keys: 6.035 practice quiz 1 (22 to 12).
- Problem headings and name items: 6.867 final 2003 (1 to 4).

### OCR fallback for unreadable text

Three OCW files have fonts with no character map, so their text layer is symbol soup and they were rejected with "can't be read ... would need OCR": the 2011 18.06 exam 3 and final, and 6.035 practice quiz 3 (Fall 2005; it had been left out of the manifest). Following the research agent's recommendation, ingestion now reads such files by OCR.

**Method.** When `looks_unreadable` fires on the text layer, or the text layer is nearly empty (under 20 non-space characters a page, which catches scans), each page is rendered at 200 dpi and read by the Tesseract that PyMuPDF has compiled in (`pdf_extract.extract_layout(data, ocr=...)`, the same steps as PyMuPDF's `get_textpage_ocr(full=True)` with the intermediate PDF compressed). The OCR text page has the same structure as a normal one, with its boxes scaled back to the PDF's coordinates, so the row builder, the segmenter and image cropping run unchanged, and the question images are cropped from the real PDF. If the OCR text is still gibberish the upload fails with a message saying so. Documents read by OCR get `ocr_used = true` (migration 0009), shown in the document API, so they can be found for review.

- PyMuPDF only needs Tesseract's trained model: the Docker image installs Debian's `tesseract-ocr-eng` (4 MB of data, no tesseract program or libraries) and sets `TESSDATA_PREFIX`. Built here, the image grew from 898 MB to 905 MB (+6.6 MB).
- Settings: `OCR_ENABLED` (unset: on when the model is installed, off otherwise; off keeps the old "would need OCR" error), `OCR_DPI` (200), `OCR_MAX_PAGES` (30; longer PDFs that need OCR are refused with a message), `OCR_TIMEOUT_SECONDS` (420, inside the worker's 600 s job timeout).
- OCR runs in a child process (`app/ingest/ocr.py`) at lower CPU priority. PyMuPDF holds the GIL while Tesseract reads a page: run in the worker thread, it stalled the API for up to 0.78 s per page on this 4-CPU machine, which would be several seconds on 0.1 CPU. With the child process, `/api/health` stayed under 40 ms throughout an OCR run, and the child's memory is returned when it exits.

**Cost**, measured on this machine (4 CPUs) with `/usr/bin/time -v` on the child process alone (`python -m app.ingest.ocr`), which starts at 53 MB:

| File | Pages | 150 dpi | 200 dpi (default) | 300 dpi |
|---|---:|---|---|---|
| 18.06 F11 exam 3 | 4 | 88 MB, 0.5 s/page | 101 MB, 0.7 s/page | 144 MB, 0.7 s/page |
| 18.06 F11 final | 10 | 89 MB, 0.5 s/page | 103 MB, 0.55–0.7 s/page | 145 MB, 0.7 s/page |
| 6.035 practice quiz 3 | 10 | 89 MB, 0.4 s/page | 103 MB, 0.5 s/page | 144 MB, 0.5 s/page |
| 6.035 quiz 2 2006 | 12 | 97 MB, 0.9 s/page | 107 MB, 1.0 s/page | 150 MB, 1.2 s/page |

Seconds are CPU seconds (user time), single-threaded; repeated runs of the final varied from 5.4 to 7.3 s on the shared machine. All three dpi settings score 100% on the OCR golden files; 200 dpi is kept for a margin on smaller print. In the built image limited to `--memory 512m --cpus 0.1` (Render free), exam 3 took 31 s and the final 67 s, about 7 s a page, with the child at 109 MB. A local API serving an OCR upload of the final idled at 135 MB and peaked at 198 MB (when cropping question images, after OCR), with the OCR child at up to 105 MB: 248 MB together at the worst moment.

**Results.** On the golden files: 18.06 exam 3 3 of 3, final 9 of 9, 6.035 practice quiz 3 3 of 3, from 0 of 15 (all three were rejected). Across the corpus with OCR on, only these three files take the OCR path (the scan test fires on none of the text PDFs), and a local load goes from 256 of 259 PDFs and 1,258 questions to 259 of 259 and 1,273. The other unreadable 6.035 file, quiz 2 from 2006, OCRs to all 14 of its questions but does not split cleanly: the setup page before question 11 ("We have added a new data type into Decaf called BIT...") ends question 10, the detachable copy of Figure 1 ends question 14, and its "Initials: ... Page N of 11" header is OCR'd inconsistently ("of11"), so it stays in three questions. It stays out of the manifest.

### Remaining gaps

- **Doubled page numbers.** The 2011 18.06 exams 1 and 2 print two pages per sheet, so their page numbers (2, 4, 6, 8) do not keep step with the pages and stay.
- **Lines out of order.** In 6.041 recitation 5 the extractor puts "1." beside a formula below part (a), so problem 1 starts at that formula and part (a) is lost to the cover text. In 6.041 recitation 20 problem 2 opens with a figure's labels. These need the extractor to order rows by more than their top edge.
- **OCR text is approximate.** Headings and prose come through, maths does not: marks such as "(6+3+2=11 pts.)" can read "(6+3+42=11 pts.)", and matrices are scrambled (as they are in text layers). The cropped question image is exact, so learners see the real question. Scans of handwriting or poor photocopies were not tested.
- **Context that is not needed.** Some sections hold unrelated questions, so a scenario printed before one of them is shown as context for the rest of the section. In 6.828 quiz 2 2010 the "Short Paper Questions" 3 and 4 get the xsyncfs scenario. In 6.858 quiz 2 2014, question 5 (Tor relays) gets the fingerprinting scenario written for questions 3 and 4. The context is labelled as shared setup, so it can be skimmed, but it costs image height. Telling which later questions use a scenario needs reading it, not layout.
- **Long contexts.** A section's setups add up, so five contexts run past 3,000 characters (6.830 problem set 2 questions 7 to 9, 6.828 quiz 2 2010 questions 9 and 10). In the image the question keeps priority and the setup is scaled down to fit.
- **Figures above a problem.** "The diagram above" (6.004 tutorial 16) and 6.035 quiz 3's CFG for questions 5 to 7 are pictures with no text, so the text view cannot show them. The question image does show the CFG, as context for questions 6 and 7.
- **Two-column pages** (6.004 quiz 3, still left out) and **wrong symbols** in 18.404J's text layer are out of scope for the segmenter.
- **Long problems with many parts** stay one question, per the labelling rules: 6.041's Fall 2010 final returns 2 questions with 8 and 9 parts each, and 6.006 problem session 5's Pocket Cube problem is 7,600 characters. Splitting them into parts is a product decision for later.

### Where the baseline went wrong

1. **Numbered lists inside a question start new questions.** This is the main cause of low precision. It covers operation lists ("1. MARK-YELLOW(i)"), multiple-choice options ("1. P and Q are equivalent"), numbered conditions and parts numbered "1. (10 points)". Examples: 6.041 quiz 1 returns 26 pieces for 2 questions, 6.034 final 2008 returns 66 for 12, and 6.046J quiz 1 returns 14 for 7.
2. **Headings the pattern does not know are missed.** Examples are "Quiz 1, Question 1, Rules (50 points)" and "1 Team Problem: A Mystery". Text before the first recognised heading is dropped, so 6.034 final 2008 loses its first four questions and the 6.042J recitation loses its only one.
3. **Repeated answer pages** (6.041 quiz 1) and **cover-page grading grids** add extra pieces.

## Reproduce

```bash
python bench/fetch_ocw.py                                         # PDFs, if not already in data/ocw/
sudo apt-get install tesseract-ocr-eng                            # to score the files that need OCR
python bench/ingest_eval.py -v                                    # table with each document's mistakes
python bench/ingest_eval.py --json bench/results/ingest/<name>.json
```
