"use client";

import { useEffect, useState } from "react";
import { Link } from "next-view-transitions";
import { useAccount } from "@/lib/account";
import { getStudyPlan, listTopics } from "@/lib/api";
import type { Course, CoursePlan, TopicScore } from "@/lib/api";
import { coursePath, courseTitleTransition } from "@/lib/courses";

/** Every course, with the ones the signed-in visitor follows first. */
export default function HomeCourses({ courses }: { courses: Course[] }) {
  const { following, status } = useAccount();
  const plans = useStudyPlans(status === "signed-in");
  const mine = courses.filter((c) => following.has(c.code));
  const rest = courses.filter((c) => !following.has(c.code));
  return (
    <>
      {mine.length > 0 && (
        <section aria-labelledby="your-courses" className="home-section">
          <h2 id="your-courses" className="label">
            Your courses
          </h2>
          <CourseList courses={mine} plans={plans} />
        </section>
      )}
      <section aria-labelledby="all-courses" className="home-section">
        <h2 id="all-courses" className="label">
          {mine.length > 0 ? "More courses" : "Courses"}
        </h2>
        <CourseList courses={rest} plans={plans} />
      </section>
    </>
  );
}

interface Plan {
  plan: CoursePlan;
  /** The course's whole syllabus, so topics not practised yet show too. */
  syllabus: string[];
}

/** The signed-in visitor's results by topic in each course they've practised. */
function useStudyPlans(signedIn: boolean): Map<string, Plan> {
  const [plans, setPlans] = useState(new Map<string, Plan>());
  useEffect(() => {
    if (!signedIn) {
      setPlans(new Map());
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const practised = (await getStudyPlan()).filter(
          (p) => p.topics.length > 0,
        );
        const syllabi = await Promise.all(
          practised.map((p) => listTopics(p.course_code).catch(() => [])),
        );
        if (!cancelled)
          setPlans(
            new Map(
              practised.map((p, i) => [
                p.course_code,
                { plan: p, syllabus: syllabi[i] },
              ]),
            ),
          );
      } catch {
        // No plan to show; the cards work without it.
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [signedIn]);
  return plans;
}

type TopicState = "right" | "wrong" | "mixed";

function topicState(s: TopicScore): TopicState {
  return s.wrong > s.right ? "wrong" : s.right > s.wrong ? "right" : "mixed";
}

const SPOKEN: Record<TopicState, string> = {
  right: "mostly right",
  wrong: "mostly missed",
  mixed: "half right",
};

/** The course's syllabus, each practised topic coloured by how it has gone. */
function StudyStrip({ plan, syllabus }: Plan) {
  const scores = new Map(plan.topics.map((t) => [t.topic, t]));
  const names = syllabus.length ? syllabus : plan.topics.map((t) => t.topic);
  const weakest = plan.topics.find((t) => t.wrong > 0);
  return (
    <div className="study-plan">
      <ul className="plan-ovals" aria-label="Your results by topic">
        {names.map((name) => {
          const score = scores.get(name);
          const state = score && topicState(score);
          return (
            // One oval per topic, filled in the way the exams went: graphite
            // mostly right, salmon mostly missed, half-filled for even, empty
            // for not practised. The name shows on hover and is read aloud.
            <li
              key={name}
              className="plan-oval"
              data-state={state}
              title={name}
            >
              <span className="sr-note">
                {name}
                {score
                  ? ", " +
                    SPOKEN[state!] +
                    ": " +
                    score.right +
                    " right, " +
                    score.wrong +
                    " missed"
                  : ", not practised"}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="study-plan-note">
        From {plan.attempts} practice exam{plan.attempts === 1 ? "" : "s"}.
        {weakest
          ? " Your next one leans toward " + weakest.topic + "."
          : " No misses so far."}
      </p>
    </div>
  );
}

function CourseList({
  courses,
  plans,
}: {
  courses: Course[];
  plans: Map<string, Plan>;
}) {
  return (
    <ul className="course-cards">
      {courses.map((c) => (
        <li key={c.id}>
          <article className="course-card" aria-labelledby={"course-" + c.id}>
            <h3 id={"course-" + c.id} className="course-card-code">
              {/* prefetch: the whole course page, questions included, loads in
                  the background, so opening a course is instant. */}
              <Link
                href={coursePath(c.code)}
                prefetch
                style={{ viewTransitionName: courseTitleTransition(c.code) }}
              >
                {c.code}
              </Link>
            </h3>
            {c.name && <p className="course-card-name">{c.name}</p>}
            {plans.has(c.code) && <StudyStrip {...plans.get(c.code)!} />}
            <div className="course-card-actions">
              <Link className="btn" href={coursePath(c.code, "practice")}>
                Practice exam
              </Link>
              <Link className="btn-quiet" href={coursePath(c.code)}>
                Browse questions
              </Link>
            </div>
          </article>
        </li>
      ))}
    </ul>
  );
}
