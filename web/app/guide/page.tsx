import type { Metadata } from "next";
import { Link } from "next-view-transitions";
import CourseBar from "@/components/CourseBar";
import GuideAdmin, { Steps } from "@/components/GuideSteps";
import type { Step } from "@/components/GuideSteps";
import SkipLink from "@/components/SkipLink";
import { serverGetMode, serverListCourses } from "@/lib/server-api";

export const metadata: Metadata = {
  title: "How LearnIO works",
  description: "How to browse past exam questions by topic, take practice exams and mark how they went with LearnIO.",
};

// For a visitor first: what they can do on the demo, in the order they'd do
// it. Adding courses and exams comes last (see GuideAdmin).
const STEPS: Step[] = [
  {
    title: "Pick a course",
    body: (
      <>
        Choose a course on the home page or from Courses in the top bar. Each course keeps its own bank of questions
        from its past exams, tagged by topic.
      </>
    ),
  },
  {
    title: "Browse the questions",
    body: (
      <>
        Questions shows every question in the bank, laid out the way the exam printed it, with its marks and topics.
        Pick a topic to see only those questions. Tap a question, or Enlarge, to read it full screen; Show as text
        gives you the words alone.
      </>
    ),
  },
  {
    title: "Generate a practice exam",
    body: (
      <>
        Open Practice exam, pick the topics you want to drill (or none for all of them) and how many questions, then
        generate. Questions are drawn at random from the bank. Print it or save it as a PDF to work through on paper.
      </>
    ),
  },
  {
    title: "Mark how each one went",
    body: (
      <>
        Signed in, each question on the exam gets Got it, Missed it and Skipped. Hand it in to see your results by
        topic; your next exams in that course lean toward the topics you missed.
      </>
    ),
  },
  {
    title: "Follow courses and save questions",
    body: (
      <>
        Also signed in: Follow this course puts a course first on the home page and in the top bar, and Save for later
        keeps a question for you. Saved only, above the topics, shows just the questions you saved.
      </>
    ),
  },
];

export default async function Guide() {
  const [courses, mode] = await Promise.all([serverListCourses(), serverGetMode()]);
  // If the API didn't answer, assume the demo: it hides steps visitors can't follow.
  const readOnly = mode?.read_only ?? true;
  return (
    <>
      <SkipLink bank={false} />
      <CourseBar courses={courses} />

      <main className="main guide" id="main" tabIndex={-1}>
        <h1 className="guide-title">How it works</h1>
        <p className="guide-lede">
          LearnIO turns a course&apos;s past exams into a question bank you can browse by topic, then draws practice
          exams from it.
        </p>

        <section className="guide-part" aria-labelledby="study-h">
          <h2 id="study-h" className="guide-heading guide-part-heading">
            Studying with LearnIO
          </h2>
          <Steps steps={STEPS} />
        </section>

        <GuideAdmin readOnly={readOnly} firstStep={STEPS.length + 1} />

        <section className="guide-section" aria-labelledby="slow-h">
          <h2 id="slow-h" className="guide-heading">
            Why the first load can be slow
          </h2>
          <p>
            The server runs on a free tier that sleeps after 15 minutes without visitors. The first visit after that
            wakes it up, which takes 30 to 50 seconds. Everything is quick after that.
          </p>
        </section>

        <Link href="/" className="btn">
          Go to the question bank
        </Link>
      </main>
    </>
  );
}
