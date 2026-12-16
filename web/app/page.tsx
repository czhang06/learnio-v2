import { Suspense } from "react";
import ApiWaking from "@/components/ApiWaking";
import CourseBar from "@/components/CourseBar";
import CoursePreload from "@/components/CoursePreload";
import HomeCourses from "@/components/HomeCourses";
import SkipLink from "@/components/SkipLink";
import { headers } from "next/headers";
import { serverListCourses } from "@/lib/server-api";

export default async function Home() {
  // Render per request rather than at build time: a build while the API is
  // asleep would otherwise bake in the "waking up" page. The course list
  // itself is still cached for a minute (see server-api).
  headers();
  const courses = await serverListCourses();
  return (
    <>
      <SkipLink />
      <CourseBar courses={courses} />
      <main className="main" id="main" tabIndex={-1}>
        {/* The home page is one answer sheet: timing marks, printed rules. */}
        <div className="sheet home-sheet">
          <header className="course-head home-head">
            <h1 className="home-title">
              Sit a past exam.
              <br />
              <span className="home-title-print">Mark it yourself.</span>
            </h1>
            <div className="home-aside">
              <p className="home-lede">
                Real MIT exam questions, exactly as they were printed. Fill in
                how each one went, and your next exam leans toward what you
                missed.
              </p>
              <p className="oval-legend" aria-hidden="true">
                <span className="mark-oval is-right" /> got it
                <span className="mark-oval is-wrong" /> missed it
                <span className="mark-oval" /> not yet
              </p>
            </div>
          </header>
          {courses === null ? (
            <ApiWaking />
          ) : courses.length === 0 ? (
            <div className="empty">
              <p className="empty-title">No courses yet</p>
              <p>
                Each course keeps its own bank of questions, pulled from the
                past exams you upload.
              </p>
            </div>
          ) : (
            <>
              <HomeCourses courses={courses} />
              {/* Streams in after the page; never holds it up. */}
              <Suspense fallback={null}>
                <CoursePreload courses={courses} />
              </Suspense>
            </>
          )}
          <footer className="sheet-foot home-foot">
            <span>
              Past exams from MIT OpenCourseWare, shared under CC BY-NC-SA.
            </span>
            <span>Built by Charles Zhang</span>
          </footer>
        </div>
      </main>
    </>
  );
}
