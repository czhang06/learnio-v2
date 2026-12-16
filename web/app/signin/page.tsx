import CourseBar from "@/components/CourseBar";
import SignInOptions from "@/components/SignInOptions";
import SkipLink from "@/components/SkipLink";
import { serverListCourses } from "@/lib/server-api";

export const metadata = { title: "Sign in · LearnIO" };

const ERRORS: Record<string, string> = {
  OAuthAccountNotLinked:
    "That email is already signed in another way. Use the option you used before.",
  AccessDenied: "Sign-in was cancelled or refused.",
  CredentialsSignin: "Enter a username to use a test account.",
};

export default async function SignInPage({
  searchParams,
}: {
  searchParams: { callbackUrl?: string; error?: string };
}) {
  const courses = await serverListCourses();
  const error = searchParams.error
    ? (ERRORS[searchParams.error] ?? "Sign-in didn't work. Try again.")
    : null;
  return (
    <>
      <SkipLink bank={false} />
      <CourseBar courses={courses} />
      <main className="main" id="main" tabIndex={-1}>
        <div className="sheet signin-sheet">
          <header className="sheet-head signin-head">
            <h1 className="sheet-title">Sign in</h1>
            <p className="signin-lede">
              Signing in keeps your marks, the courses you follow and the
              questions you save, so each new exam leans toward what you missed.
            </p>
          </header>
          <div className="signin-body">
            {error && (
              <p className="notice notice-error" role="alert">
                {error}
              </p>
            )}
            <SignInOptions callbackUrl={searchParams.callbackUrl || "/"} />
            <p className="hint">
              You can browse questions and sit exams without an account.
            </p>
          </div>
        </div>
      </main>
    </>
  );
}
