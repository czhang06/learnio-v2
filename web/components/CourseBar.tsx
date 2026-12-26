"use client";

import { useEffect, useRef, useState } from "react";
import { Link } from "next-view-transitions";
import { usePathname, useRouter } from "next/navigation";
import type { FormEvent } from "react";
import AccountMenu from "@/components/AccountMenu";
import { useAccount } from "@/lib/account";
import { createCourse, errorMessage } from "@/lib/api";
import type { Course } from "@/lib/api";
import { coursePath } from "@/lib/courses";
import { useCanEdit } from "@/lib/useCanEdit";

interface Props {
  /** Null when the server could not load them (the API was asleep). */
  courses: Course[] | null;
  /** The course whose pages are open, if any. */
  selected?: string;
}

const MAX_IN_BAR = 3;

/** Every course in one dropdown: the ones you follow, then the rest. */
function CourseMenu({
  courses,
  following,
  selected,
}: {
  courses: Course[];
  following: Set<string>;
  selected?: string;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const button = useRef<HTMLButtonElement>(null);
  const pathname = usePathname();
  const current = courses.find((c) => c.code === selected)?.code;

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    function onPointer(e: PointerEvent) {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  const mine = courses.filter((c) => following.has(c.code));
  const rest = courses.filter((c) => !following.has(c.code));
  const groups = [
    { id: "menu-following", title: "Following", list: mine },
    {
      id: "menu-other",
      title: mine.length > 0 ? "Other courses" : "All courses",
      list: rest,
    },
  ].filter((g) => g.list.length > 0);

  return (
    <div
      className="course-menu"
      ref={root}
      onKeyDown={(e) => {
        if (e.key === "Escape" && open) {
          setOpen(false);
          button.current?.focus();
        }
      }}
      onBlur={(e) => {
        // Keyboard focus leaving the menu closes it, like a click outside does.
        const next = e.relatedTarget as Node | null;
        if (open && next && !root.current?.contains(next)) setOpen(false);
      }}
    >
      <button
        ref={button}
        type="button"
        className={"course-menu-button" + (current ? " has-current" : "")}
        aria-expanded={open}
        aria-controls="course-menu"
        onClick={() => setOpen((o) => !o)}
      >
        <span className="course-menu-label">Courses</span>
        {/* On a phone the bar has no room for course links: the button
            names the course you're on instead. */}
        {current && <span className="course-menu-current">{current}</span>}
        <svg aria-hidden="true" width="10" height="6" viewBox="0 0 10 6">
          <path
            d="M1 1l4 4 4-4"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
          />
        </svg>
      </button>
      {open && (
        <div id="course-menu" className="course-menu-panel">
          {groups.map((g) => (
            <section key={g.id} aria-labelledby={g.id}>
              <h2 id={g.id} className="course-menu-title">
                {g.title}
              </h2>
              <ul>
                {g.list.map((c) => (
                  <li key={c.id}>
                    <Link
                      href={coursePath(c.code)}
                      className="course-menu-link"
                      aria-current={c.code === selected ? "page" : undefined}
                      onClick={() => setOpen(false)}
                    >
                      <span className="course-menu-code">{c.code}</span>
                      {c.name && (
                        <span className="course-menu-name">{c.name}</span>
                      )}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

export default function CourseBar({ courses: loaded, selected }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const { canEdit } = useCanEdit();
  const { following } = useAccount();
  const courses = loaded ?? [];
  const error = loaded === null;
  // The bar holds a few courses at most: the ones you follow, then the one
  // you are on. Every course is in the Courses menu, so the bar never
  // overflows however many courses there are.
  const followed = courses.filter((c) => following.has(c.code));
  const shown = followed.slice(0, MAX_IN_BAR);
  const current = courses.find((c) => c.code === selected);
  if (current && !shown.includes(current)) shown.push(current);
  const [adding, setAdding] = useState(false);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [topics, setTopics] = useState("");
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setFormError(null);
    try {
      const list = topics
        .split(",")
        .map((t) => t.trim())
        .filter((t) => t.length > 0);
      const course = await createCourse(code.trim(), name.trim(), list);
      setCode("");
      setName("");
      setTopics("");
      setAdding(false);
      router.push(coursePath(course.code, "upload"));
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <header className="topbar no-print">
      <div className="topbar-inner">
        <Link href="/" className="wordmark" aria-label="LearnIO home">
          LearnIO
        </Link>

        <nav aria-label="Courses" className="course-nav">
          {error && <span className="topbar-note">Courses unavailable</span>}
          {shown.length > 0 && (
            <ul className="course-list">
              {shown.map((c) => (
                <li key={c.id}>
                  <Link
                    href={coursePath(c.code)}
                    className="course-link"
                    title={c.name || undefined}
                    aria-current={c.code === selected ? "page" : undefined}
                  >
                    {c.code}
                    {following.has(c.code) && (
                      <span className="sr-note"> (following)</span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          {courses.length > 0 && (
            <CourseMenu
              courses={courses}
              following={following}
              selected={selected}
            />
          )}
        </nav>

        <Link
          href="/guide"
          className="topbar-link"
          aria-current={pathname === "/guide" ? "page" : undefined}
        >
          <span className="wide-only">How it works</span>
          <span className="narrow-only">Help</span>
        </Link>

        <AccountMenu />

        {canEdit && (
          <div className="add">
            <button
              type="button"
              className="btn-quiet btn-small"
              aria-expanded={adding}
              aria-controls="add-course"
              onClick={() => setAdding((a) => !a)}
            >
              Add<span className="wide-only">&nbsp;course</span>
            </button>
            {adding && (
              <form
                id="add-course"
                onSubmit={submit}
                onKeyDown={(e) => {
                  if (e.key === "Escape") setAdding(false);
                }}
                className="add-panel"
                aria-label="Add a course"
              >
                <p className="add-panel-title">Add a course</p>
                <div>
                  <label htmlFor="new-code" className="label">
                    Course code
                  </label>
                  <input
                    id="new-code"
                    className="field"
                    required
                    autoFocus
                    maxLength={32}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    placeholder="CPSC 304"
                  />
                </div>
                <div>
                  <label htmlFor="new-name" className="label">
                    Name <span className="hint">optional</span>
                  </label>
                  <input
                    id="new-name"
                    className="field"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Introduction to Databases"
                  />
                </div>
                <div>
                  <label htmlFor="new-topics" className="label">
                    Topics <span className="hint">separated by commas</span>
                  </label>
                  <input
                    id="new-topics"
                    className="field"
                    value={topics}
                    onChange={(e) => setTopics(e.target.value)}
                    placeholder="SQL, normalization, indexing"
                  />
                </div>
                {formError && (
                  <p className="notice notice-error" role="alert">
                    {formError}
                  </p>
                )}
                <div className="form-actions">
                  <button
                    type="submit"
                    className="btn"
                    disabled={busy || code.trim() === ""}
                  >
                    {busy ? "Adding…" : "Add course"}
                  </button>
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setAdding(false)}
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </div>
    </header>
  );
}
