"use client";

import { Link } from "next-view-transitions";
import { useAccount } from "@/lib/account";
import type { Course } from "@/lib/api";
import { coursePath, courseTitleTransition } from "@/lib/courses";

/** Every course, with the ones the signed-in visitor follows first. */
export default function HomeCourses({ courses }: { courses: Course[] }) {
  const { following } = useAccount();
  const mine = courses.filter((c) => following.has(c.code));
  const rest = courses.filter((c) => !following.has(c.code));
  return (
    <>
      {mine.length > 0 && (
        <section aria-labelledby="your-courses" className="home-section">
          <h2 id="your-courses" className="label">
            Your courses
          </h2>
          <CourseList courses={mine} />
        </section>
      )}
      <section aria-labelledby="all-courses" className="home-section">
        <h2 id="all-courses" className="label">
          {mine.length > 0 ? "More courses" : "Courses"}
        </h2>
        <CourseList courses={rest} />
      </section>
    </>
  );
}

function CourseList({ courses }: { courses: Course[] }) {
  return (
    <ul className="course-cards">
      {courses.map((c) => (
        <li key={c.id}>
          <article className="course-card" aria-labelledby={"course-" + c.id}>
            <h3 id={"course-" + c.id} className="course-card-code">
              {/* prefetch: the whole course page, questions included, loads in
                  the background, so opening a course is instant. */}
              <Link href={coursePath(c.code)} prefetch style={{ viewTransitionName: courseTitleTransition(c.code) }}>
                {c.code}
              </Link>
            </h3>
            {c.name && <p className="course-card-name">{c.name}</p>}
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
