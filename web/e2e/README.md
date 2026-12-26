# End-to-end tests

Playwright tests that drive the real site against a real API with two demo
courses loaded (MIT 6.006 and MIT 18.06). CI runs them on every push; see the
`e2e` job in `.github/workflows/ci.yml`.

What they cover:

- `navigation.spec.ts`: home, course pages, the topic filter in the URL, a
  practice exam that keeps its marks across tabs and refreshes, the Courses
  menu, the wordmark, 404s, and that visitors are not offered uploads.
- `account.spec.ts`: sign-in and its errors, following and unfollowing, and
  the Saved only toggle (kept in the URL, narrowed by topic, turned off
  again).
- `practice.spec.ts`: a practice exam from start to finish (generate, mark,
  clear a mark, hand in, results by topic, retry the misses, reopen from the
  history), a visitor's unmarked exam, exams on one topic, that an exam
  stays with its course, and the question asked before handing in with
  questions unmarked.
- `course.spec.ts`: the MIT 18.06 pages: questions as printed images with a
  text version, Show more to the end of the course, arrow keys through the
  topics, topic links, and an unknown topic.
- `upload.spec.ts`: unlocking uploads with the admin key (a wrong key, then
  the right one), turning away a file that is not a PDF, and uploading a PDF.
  It reads the key from `ADMIN_KEY` (or `E2E_ADMIN_KEY`) and is skipped
  without it. The PDF is one the seed already loaded, so the bank does not
  change.
- `keyboard.spec.ts`: the skip link, tab order with a visible focus indicator
  on every stop, the topic filter as one tab stop, the Courses menu, signing
  in, a whole practice exam with the keyboard alone, and that the Courses
  menu closes when Tab moves focus out of it.
- `accessibility.spec.ts`: axe (WCAG 2.2 AA and best practices) on every page
  of both courses, on a marked, handed-in exam (and its hand-in question),
  and with the image viewer open, in light and dark mode.
- `viewer.spec.ts`: the full-screen viewer for a printed question: Enlarge
  and a tap open it, focus stays inside, Escape and Close shut it and return
  focus, Fit to screen.
- `phone.spec.ts`: the Courses menu, sideways scrolling, the one-row top bar,
  and reading a printed question full screen on a phone.

## Running them locally

1. Start Postgres, then the API with its worker and an admin key, so it
   behaves like the read-only production demo:

   ```bash
   cd backend
   export DATABASE_URL=postgresql+psycopg://learnio:learnio@localhost:5432/learnio_e2e
   alembic upgrade head
   RUN_WORKER=true ADMIN_KEY=e2e-admin-key AUTH_API_SECRET=<32+ characters> \
     uvicorn app.main:app --port 8125
   ```

2. Load the two courses (about a minute):

   ```bash
   LEARNIO_ADMIN_KEY=e2e-admin-key python bench/seed_demo.py --api http://localhost:8125 \
     --only "MIT 6.006" --only "MIT 18.06"
   ```

3. Run the tests. Playwright starts `next dev` itself; the test account
   sign-in only exists in development with `AUTH_DEV_LOGIN=1`.

   ```bash
   cd web
   NEXT_PUBLIC_API_URL=http://localhost:8125 AUTH_API_SECRET=<same as the API> \
   AUTH_DEV_LOGIN=1 NEXTAUTH_SECRET=<anything> NEXTAUTH_URL=http://localhost:3100 \
   ADMIN_KEY=e2e-admin-key npm run e2e
   ```

   `ADMIN_KEY` here is only read by `upload.spec.ts`, to unlock uploads.

Each test signs in as a new test account, so tests do not share follows,
saved questions or marks, and they can run in parallel.
