import { Link } from "next-view-transitions";
import CourseBar from "@/components/CourseBar";
import SkipLink from "@/components/SkipLink";
import { coursePath } from "@/lib/courses";
import { serverListCourses } from "@/lib/server-api";

export const metadata = { title: "Not found · LearnIO" };

export default async function NotFound() {
  const courses = await serverListCourses();
  return (
    <>
      <SkipLink bank={false} />
      <CourseBar courses={courses} />
      <main className="main" id="main" tabIndex={-1}>
        {/* A mistyped course address is the usual way here: the courses are
            listed, so the right one is a click away. */}
        <div className="sheet notfound-sheet">
          <header className="notfound-head">
            <h1 className="course-code">Not found</h1>
            <p className="course-name">There is no course or page at this address.</p>
          </header>
          <div className="notfound-body">
            {courses && courses.length > 0 && (
              <>
                <h2 className="label">Courses</h2>
                <ul className="notfound-courses">
                  {courses.map((c) => (
                    <li key={c.id}>
                      <Link href={coursePath(c.code)} className="notfound-course">
                        <span className="notfound-course-code">{c.code}</span>
                        {c.name && <span className="notfound-course-name">{c.name}</span>}
                      </Link>
                    </li>
                  ))}
                </ul>
              </>
            )}
            <p>
              <Link className="text-button" href="/">
                Go to the home page
              </Link>
            </p>
          </div>
        </div>
      </main>
    </>
  );
}
