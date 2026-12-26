# MIT OpenCourseWare exams

Past exams from thirteen MIT courses, used to seed the demo and as the source of the
ingestion test set. Download or refresh them with `python bench/fetch_ocw.py`;
`manifest.json` lists every file and the OCW resource it came from.

| Course | Term | Instructors | Exams | Practice |
|---|---|---|---|---|
| 6.006 Introduction to Algorithms | Spring 2020 | Erik Demaine, Jason Ku, Justin Solomon | 3 quizzes, final, 3 quiz reviews | 9 problem sets, 9 problem sessions |
| 6.046J Design and Analysis of Algorithms | Spring 2015 | Erik Demaine, Srini Devadas, Nancy Lynch | 2 quizzes, final | 10 problem sets |
| 18.06 Linear Algebra | Spring 2010 | Gilbert Strang | 3 exams, final | |
| 18.06SC Linear Algebra (OCW Scholar) | Fall 2011 | Gilbert Strang | 3 exams, final | 31 session problem sheets |
| 6.042J Mathematics for Computer Science | Fall 2010 | Tom Leighton, Marten van Dijk | midterm, practice midterm, finals 2004–2010 | 12 problem sets, 23 recitations |
| 6.041 Probabilistic Systems Analysis and Applied Probability | Fall 2010 | John Tsitsiklis | quizzes and finals, 2008–2010 | 11 problem sets, 11 tutorials, 24 recitations |
| 6.034 Artificial Intelligence | Fall 2010 | Patrick Winston | quizzes and finals, 2008–2010 | |
| 6.004 Computation Structures | Spring 2009 | Steve Ward | quizzes 1, 2 and 5 | 21 tutorial problem sheets |
| 6.005 Software Construction | Spring 2016 | Max Goldman, Robert Miller | 2 quizzes | |
| 6.035 Computer Language Engineering | Spring 2010, Fall 2005 | Martin Rinard, Saman Amarasinghe | quizzes 1 and 2, 2009 quiz 3, 2005 practice quizzes 1–3 | |
| 6.828 Operating System Engineering | Fall 2012 | Frans Kaashoek | quizzes 2008–2012 | |
| 6.830 Database Systems | Fall 2010 | Samuel Madden, Robert Morris, Michael Stonebraker, Carlo Curino | 2 quizzes | 3 problem sets |
| 6.858 Computer Systems Security | Fall 2014 | Nickolai Zeldovich | quizzes 2009–2014 | |
| 6.867 Machine Learning | Fall 2006 | Tommi Jaakkola | midterms and finals, 2001–2004 | 5 problem sets |

Exams are in each course folder and practice material in its `practice/`
subfolder. Solutions are not included. The 2010 and 2011 runs of 18.06 are
seeded as one course, as are the 2010 and 2005 runs of 6.035. Two files
these courses offer are left out because they split wrongly: 6.004 quiz 3
(two-column layout) and 6.035's 2006 quiz 2 (fonts that do not map to real
characters; read by OCR it finds all 14 questions, but setup and a
detachable figure end up on the wrong ones, see INGESTION.md).

Three files in the set have fonts that do not map to real characters, so
their text layer is gibberish: the 2011 18.06 exam 3 and final, and 6.035
practice quiz 3. Ingestion reads them by OCR (Tesseract, installed in the
Docker image); without it they fail with an explanation.

## Loading the demo

`bench/seed_demo.py` creates the courses (with the topics listed in
`manifest.json`) and uploads every PDF through the API, waiting for each to
finish ingestion:

```bash
python bench/seed_demo.py --api http://localhost:8000 --dry-run      # what would be loaded
LEARNIO_ADMIN_KEY=... python bench/seed_demo.py --api https://learnio-api.onrender.com
```

A full local run loads all 259 PDFs and about 1,266 questions: 676 from the
original six courses (188 PDFs) and 590 from the seven added in December 2026
(71 PDFs). The three files with unreadable fonts are read by OCR, which took
about 7 seconds a page in a container limited to Render free's 0.1 CPU, so
the 10-page 18.06 final takes about a minute. Without Tesseract installed
those three fail with an explanation, and the run loads 256 PDFs and about 1,250
questions. These figures were re-measured from the segmenter's output, with
questions repeated within a course counted once, as the API does.

## License

These files are unmodified copies of materials from MIT OpenCourseWare
(https://ocw.mit.edu), Massachusetts Institute of Technology, licensed under
Creative Commons BY-NC-SA 4.0 (https://creativecommons.org/licenses/by-nc-sa/4.0/).
They may be shared and adapted for non-commercial purposes with attribution, and
adaptations must use the same license. They are not covered by this
repository's own license. Questions shown in the app credit their course.
