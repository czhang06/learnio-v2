# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Primary: **recruiters and hiring managers** evaluating Charles Zhang's work, usually on a laptop, clicking around for a few minutes from a resume or portfolio link (learnio-v2.vercel.app). They judge craft, product sense and engineering quality quickly.

Secondary: university students practising past exams before a midterm or final, on a laptop at a desk. The product must genuinely work for them; that is what makes it credible to the primary audience.

## Product Purpose

LearnIO turns past exam PDFs into a question bank, shows every question exactly as it was printed (cropped from the PDF, so maths and figures survive), and generates practice exams that lean toward the topics a student gets wrong. Success: a recruiter understands what it does within seconds, tries a practice exam, and comes away with a clear sense that it was built with care.

## Positioning

Real past exams, shown as printed, marked honestly by the student, with practice that adapts to their weak topics. Not flashcards, not AI-generated questions: the source material is the actual exam.

## Operating Context

- Demo data: six MIT OpenCourseWare courses (18.06, 6.006, 6.034, 6.041, 6.042J, 6.046J), about 190 PDFs, CC BY-NC-SA.
- Visitors arrive cold, mostly signed out; Google sign-in unlocks marking, history and the study plan.
- The API runs on a free tier that can be asleep (about 40 s to wake); the site shows a waking state.
- Recruiters may also read the GitHub repo, BENCHMARKS.md and INGESTION.md.

## Capabilities and Constraints

- Routes: home (courses), course question bank with topic filter, practice exam (generate, self-mark Got it / Missed it / Skipped, finish, results by topic, retry), upload (admin only on the public demo), How it works.
- Signed-in extras: follow courses, saved questions (no list view exists yet), attempt history, study plan by topic.
- Question images are black-on-white crops of real exam pages; they must stay legible and undistorted.
- Next.js 14 App Router, Tailwind plus a hand-written globals.css; Vercel (web), Render (API), Neon (Postgres), Backblaze B2.
- Accessibility at 100 (Lighthouse) and zero axe violations today; keep it.

## Evidence on Hand

- Real content only: the MIT OCW exams in the demo. No testimonials, user counts or traffic exist; do not invent any.
- Measured engineering facts usable in copy: BENCHMARKS.md (listing p50 811 → 248 ms on 500k synthetic questions), INGESTION.md (question splitting 96.7% precision / 93.5% recall on held-out exams).

## Product Principles

1. The exam is the hero: real questions, exactly as printed, are the product's proof.
2. Honest by design: self-marking, no invented numbers, no fake social proof.
3. Show it working in seconds: a cold visitor should reach a real question or a practice exam with one click.
4. Craft is the message: every detail is evidence of the builder's care, so nothing should look templated or AI-generated.

## Accessibility & Inclusion

WCAG 2.2 AA; keyboard operable; respects prefers-reduced-motion; light and dark themes.
