# End-to-end tests

Playwright tests that drive the real site against a real API with two demo
courses loaded (MIT 6.006 and MIT 18.06). CI runs them on every push; see the
`e2e` job in `.github/workflows/ci.yml`.

What they cover:

- `navigation.spec.ts`: home, course pages, the topic filter in the URL, a
  practice exam that keeps its marks across tabs and refreshes, the Courses
  menu, the wordmark, 404s, and that visitors are not offered uploads.
- `account.spec.ts`: sign-in and its errors, following and unfollowing, and
  the saved-questions view.
- `accessibility.spec.ts`: axe (WCAG 2.2 AA and best practices) on every page,
  in light and dark mode.
- `phone.spec.ts`: the Courses menu and sideways scrolling on a phone.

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
     npm run e2e
   ```

Each test signs in as a new test account, so tests do not share follows,
saved questions or marks, and they can run in parallel.
