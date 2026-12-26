"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import QuestionItem from "@/components/QuestionItem";
import { useAccount } from "@/lib/account";
import { getClientId } from "@/lib/clientId";
import { useExamState } from "@/lib/courseState";
import {
  errorMessage,
  generateExam,
  getAttempt,
  listAttempts,
  markAnswer,
  retryAttempt,
  submitAttempt,
} from "@/lib/api";
import type { Attempt, AttemptSummary, Exam, Result } from "@/lib/api";
import { formatMarks, parseQuestion } from "@/lib/questionFormat";
import type { Marks } from "@/lib/questionFormat";

interface Props {
  course: string;
  topics: string[];
}

function clamp(n: number, lo: number, hi: number): number {
  if (Number.isNaN(n)) return lo;
  return Math.min(hi, Math.max(lo, Math.round(n)));
}

/** The exam's total, when every question states its marks in the same unit. */
function totalMarks(exam: Exam): Marks | null {
  let total: Marks | null = null;
  for (const q of exam.questions) {
    const marks = parseQuestion(q.text).marks;
    if (!marks || (total && total.unit !== marks.unit)) return null;
    total = {
      value: (total ? total.value : 0) + marks.value,
      unit: marks.unit,
    };
  }
  return total;
}

/**
 * Practice exams. The exam in progress is kept in the course layout (see
 * courseState), so it survives a look at the question bank. A signed-in
 * visitor's exam is an attempt, named in the URL (?attempt=42), so it can be
 * refreshed, reopened from history and linked to.
 */
export default function ExamGenerator({ course, topics }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const attemptParam = Number(useSearchParams().get("attempt")) || null;
  const [picked, setPicked] = useState<string[]>([]);
  const [num, setNum] = useState("10");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [clientId, setClientId] = useState("");
  const account = useAccount();
  const signedIn = account.status === "signed-in";
  const [state, setState] = useExamState();
  // An exam from another course (the layout changed course) is not shown.
  const current =
    state.exam?.course_code === course
      ? state
      : { exam: null, marks: {}, results: null };
  const { exam, marks, results } = current;
  const setMarks = (
    update: (m: Record<number, Result | null>) => Record<number, Result | null>,
  ) => setState((s) => ({ ...s, marks: update(s.marks) }));
  const setResults = (r: Attempt | null) =>
    setState((s) => ({ ...s, results: r }));
  const [history, setHistory] = useState<AttemptSummary[]>([]);
  const [historyKey, setHistoryKey] = useState(0);
  // After Retry or reopening an attempt, move focus to the new sheet's title
  // so keyboard and screen-reader users land on what changed.
  const sheetTitle = useRef<HTMLHeadingElement>(null);
  const focusSheet = useRef(false);
  // Handing in with questions left unmarked asks first, inline.
  const [confirming, setConfirming] = useState(false);
  const confirmText = useRef<HTMLParagraphElement>(null);
  const handInButton = useRef<HTMLButtonElement>(null);
  const focusAfterConfirm = useRef<"confirm" | "hand-in" | null>(null);
  const sheet = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (focusSheet.current && exam) {
      focusSheet.current = false;
      sheetTitle.current?.focus();
    }
  }, [exam]);

  useEffect(() => setClientId(getClientId()), []);

  // A new exam starts without the question.
  useEffect(() => setConfirming(false), [exam?.attempt_id]);

  // Opened with ?attempt=42 (a refresh, a link, the back button): load it.
  useEffect(() => {
    if (attemptParam && signedIn && exam?.attempt_id !== attemptParam)
      void reopen(attemptParam, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attemptParam, signedIn]);

  useEffect(() => {
    if (!signedIn || !course) {
      setHistory([]);
      return;
    }
    let cancelled = false;
    listAttempts(course)
      .then((list) => !cancelled && setHistory(list))
      .catch(() => !cancelled && setHistory([]));
    return () => {
      cancelled = true;
    };
  }, [signedIn, course, historyKey]);

  function show(
    next: Exam,
    nextMarks: Record<number, Result | null> = {},
    done: Attempt | null = null,
  ) {
    setState({ exam: next, marks: nextMarks, results: done });
    const query = next.attempt_id ? "?attempt=" + next.attempt_id : "";
    router.replace(pathname + query, { scroll: false });
  }

  function mark(questionId: number, result: Result | null) {
    if (!exam?.attempt_id) return;
    const previous = marks[questionId] ?? null;
    setMarks((m) => ({ ...m, [questionId]: result }));
    markAnswer(exam.attempt_id, questionId, result).catch((err) => {
      setMarks((m) => ({ ...m, [questionId]: previous }));
      setError(errorMessage(err));
    });
  }

  async function finish() {
    if (!exam?.attempt_id) return;
    setBusy(true);
    setError(null);
    try {
      setResults(await submitAttempt(exam.attempt_id));
      setHistoryKey((k) => k + 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function retry() {
    if (!exam?.attempt_id) return;
    setBusy(true);
    setError(null);
    try {
      focusSheet.current = true;
      show(await retryAttempt(exam.attempt_id));
      setHistoryKey((k) => k + 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function reopen(id: number, focus = true) {
    setError(null);
    try {
      const attempt = await getAttempt(id);
      focusSheet.current = focus;
      const restored: Record<number, Result | null> = {};
      for (const q of attempt.questions) restored[q.id] = q.result;
      show(
        {
          course_code: attempt.course_code,
          questions: attempt.questions,
          attempt_id: attempt.id,
        },
        restored,
        attempt.submitted_at ? attempt : null,
      );
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const total = useMemo(() => (exam ? totalMarks(exam) : null), [exam]);

  function toggle(t: string) {
    setPicked((prev) =>
      prev.indexOf(t) >= 0 ? prev.filter((x) => x !== t) : prev.concat(t),
    );
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!course) return;
    setBusy(true);
    setError(null);
    try {
      const result = await generateExam(
        {
          course_code: course,
          topics: picked,
          num_questions: clamp(Number(num), 1, 100),
        },
        clientId,
      );
      // The new sheet opens below the setup form, out of sight on a phone
      // and often on a laptop: bring its title into view and focus.
      focusSheet.current = result.questions.length > 0;
      show(result);
      if (result.attempt_id) setHistoryKey((k) => k + 1);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const rightSoFar = Object.values(marks).filter((m) => m === "right").length;
  const unmarked = exam
    ? exam.questions.filter((q) => !marks[q.id]).length
    : 0;
  const firstUnmarked = exam
    ? exam.questions.findIndex((q) => !marks[q.id]) + 1
    : 0;
  // Marking the last ones while asked drops the question.
  const asking = confirming && unmarked > 0;

  useEffect(() => {
    const target = focusAfterConfirm.current;
    focusAfterConfirm.current = null;
    if (target === "confirm") confirmText.current?.focus();
    if (target === "hand-in") handInButton.current?.focus();
  }, [asking]);

  function handIn() {
    if (unmarked > 0) {
      focusAfterConfirm.current = "confirm";
      setConfirming(true);
    } else void finish();
  }

  function keepMarking(goTo: boolean) {
    setConfirming(false);
    if (!goTo) {
      focusAfterConfirm.current = "hand-in";
      return;
    }
    // To the first unmarked question's marks, scrolled into view.
    const group = sheet.current?.querySelector<HTMLElement>(
      `[aria-label="How did question ${firstUnmarked} go?"]`,
    );
    group?.closest(".question")?.scrollIntoView({ block: "start" });
    group?.querySelector("button")?.focus({ preventScroll: true });
  }

  return (
    <section aria-label="Practice exam">
      <form onSubmit={submit} className="setup no-print">
        {topics.length > 0 && (
          <fieldset>
            <legend className="label">
              Topics{" "}
              <span className="hint">
                leave all unpicked to draw from every topic
              </span>
            </legend>
            <div className="choices">
              {topics.map((t) => (
                <button
                  key={t}
                  type="button"
                  aria-pressed={picked.indexOf(t) >= 0}
                  className="choice"
                  onClick={() => toggle(t)}
                >
                  {t}
                </button>
              ))}
            </div>
          </fieldset>
        )}

        <div>
          <label htmlFor="ex-num" className="label">
            Questions
          </label>
          <input
            id="ex-num"
            type="number"
            min={1}
            max={100}
            required
            className="field field-narrow"
            value={num}
            onChange={(e) => setNum(e.target.value)}
          />
        </div>

        {account.status === "guest" && account.canSignIn && (
          <p className="hint guest-hint">
            <button
              type="button"
              className="text-button"
              onClick={account.signIn}
            >
              Sign in
            </button>{" "}
            to mark your answers, see your results by topic, and get exams that
            lean toward what you find hard.
          </p>
        )}
        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}
        <div className="form-actions">
          <button type="submit" className="btn" disabled={busy || !course}>
            {busy
              ? "Generating…"
              : exam
                ? "Generate another exam"
                : "Generate exam"}
          </button>
          {exam && exam.questions.length > 0 && (
            <button
              type="button"
              className="btn-quiet"
              onClick={() => window.print()}
            >
              Print or save as PDF
            </button>
          )}
        </div>
      </form>

      {/* A short announcement, rather than a live region around the whole
          exam, which would read every question aloud. */}
      <p className="sr-note" role="status">
        {busy
          ? ""
          : exam && exam.questions.length === 0
            ? "No questions match these settings."
            : exam
              ? "Practice exam ready: " +
                exam.questions.length +
                " question" +
                (exam.questions.length === 1 ? "" : "s") +
                "."
              : ""}
      </p>
      <div>
        {exam && exam.questions.length === 0 && (
          <div className="empty">
            <p className="empty-title">No questions match these settings</p>
            <p>
              Pick more topics, or none to draw from every topic, then generate
              again.
            </p>
          </div>
        )}
        {exam && exam.questions.length > 0 && topics.length > 0 && (
          <Syllabus course={course} topics={topics} exam={exam} marks={marks} />
        )}
        {exam && exam.questions.length > 0 && (
          // Keyed by attempt (or questions), so a new exam slides in, and the
          // current one fades while another is being generated.
          <div
            key={exam.attempt_id ?? exam.questions.map((q) => q.id).join(",")}
            ref={sheet}
            className={"sheet sheet-enter" + (busy ? " is-stale" : "")}
          >
            <header className="sheet-head">
              <div>
                <h2 className="sheet-title" ref={sheetTitle} tabIndex={-1}>
                  Practice exam
                </h2>
                <p className="sheet-facts">
                  {exam.questions.length} question
                  {exam.questions.length === 1 ? "" : "s"}
                  {total ? ", " + formatMarks(total) + " in total" : ""}
                </p>
              </div>
              {exam.attempt_id && (
                <p className="sheet-score">
                  {/* Keyed, so the number bumps when it changes. */}
                  <span key={rightSoFar} className="sheet-score-value">
                    {rightSoFar} of {exam.questions.length}
                  </span>
                  <span className="sheet-score-note">right so far</span>
                </p>
              )}
            </header>
            <ol className="questions">
              {exam.questions.map((q, i) => (
                <li
                  key={q.id}
                  className="q-enter"
                  style={{ animationDelay: 120 + Math.min(i, 6) * 45 + "ms" }}
                >
                  <QuestionItem
                    question={q}
                    number={i + 1}
                    result={marks[q.id] ?? null}
                    onMark={
                      exam.attempt_id && !results
                        ? (r) => mark(q.id, r)
                        : undefined
                    }
                  />
                </li>
              ))}
            </ol>
            {exam.attempt_id && !results && (
              <div className="sheet-foot no-print">
                {asking ? (
                  <div
                    className="handin-confirm"
                    role="group"
                    aria-labelledby="handin-confirm-text"
                    onKeyDown={(e) => {
                      if (e.key === "Escape") keepMarking(false);
                    }}
                  >
                    <p
                      id="handin-confirm-text"
                      ref={confirmText}
                      tabIndex={-1}
                      className="handin-confirm-text"
                    >
                      {unmarked === 1
                        ? "1 question isn't marked yet."
                        : unmarked + " questions aren't marked yet."}{" "}
                      Hand it in anyway? Unmarked questions count as not
                      marked.
                    </p>
                    <div className="form-actions">
                      <button
                        type="button"
                        className="btn"
                        disabled={busy}
                        onClick={() => void finish()}
                      >
                        Hand it in anyway
                      </button>
                      <button
                        type="button"
                        className="btn-quiet"
                        onClick={() => keepMarking(true)}
                      >
                        Go to question {firstUnmarked}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="form-actions">
                    <button
                      ref={handInButton}
                      type="button"
                      className="btn"
                      disabled={busy}
                      onClick={handIn}
                    >
                      Hand it in
                    </button>
                    <span className="hint">
                      {exam.questions.length - unmarked} of{" "}
                      {exam.questions.length} marked
                    </span>
                  </div>
                )}
              </div>
            )}
          </div>
        )}
        {results && <Results attempt={results} busy={busy} onRetry={retry} />}
      </div>

      {signedIn && history.length > 0 && (
        <section className="history no-print" aria-label="Past attempts">
          <h2 className="label">Past attempts</h2>
          <ul className="history-list">
            {history.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  className="text-button"
                  onClick={() => reopen(a.id)}
                >
                  {new Date(a.created_at).toLocaleString(undefined, {
                    dateStyle: "medium",
                    timeStyle: "short",
                  })}
                </button>
                <span className="hint">
                  {a.tally.right} right, {a.tally.wrong} wrong
                  {a.tally.skipped ? ", " + a.tally.skipped + " skipped" : ""}
                  {a.submitted_at ? "" : " (in progress)"}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}

type TopicState = "open" | "right" | "wrong" | "skipped";

/** How a topic went in this exam: missed beats skipped beats got it, so a
 * topic with any missed question shows as missed. */
function topicStates(
  exam: Exam,
  marks: Record<number, Result | null>,
): Map<string, TopicState> {
  const rank: Record<TopicState, number> = {
    open: 0,
    right: 1,
    skipped: 2,
    wrong: 3,
  };
  const states = new Map<string, TopicState>();
  for (const q of exam.questions) {
    const mark = marks[q.id];
    const state: TopicState = mark ?? "open";
    for (const t of q.topics) {
      const before = states.get(t);
      // An unmarked question keeps the topic open until every one is marked.
      if (
        !before ||
        (before !== "open" && (state === "open" || rank[state] > rank[before]))
      )
        states.set(t, state);
    }
  }
  return states;
}

function Syllabus({
  course,
  topics,
  exam,
  marks,
}: {
  course: string;
  topics: string[];
  exam: Exam;
  marks: Record<number, Result | null>;
}) {
  const states = topicStates(exam, marks);
  const label: Record<TopicState, string> = {
    open: "in this exam",
    right: "got it",
    wrong: "missed",
    skipped: "skipped",
  };
  return (
    <section className="syllabus no-print" aria-labelledby="syllabus-title">
      <div className="syllabus-head">
        <h2 id="syllabus-title" className="syllabus-title">
          {course} syllabus
        </h2>
        <p className="hint">
          Black: got it. Salmon: missed, so it comes back more often.
        </p>
      </div>
      <ul className="syllabus-topics">
        {topics.map((t) => {
          const state = states.get(t);
          return (
            <li key={t} className="syllabus-topic" data-state={state}>
              {t}
              {state && <span className="sr-note">, {label[state]}</span>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Results({
  attempt,
  busy,
  onRetry,
}: {
  attempt: Attempt;
  busy: boolean;
  onRetry: () => void;
}) {
  const { right, wrong, skipped, unmarked } = attempt.tally;
  // Finish removes the button that had focus; put focus on the results instead.
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus();
  }, [attempt.id]);
  const marked = right + wrong;
  return (
    <section className="results no-print" aria-label="Results">
      <h2 className="sheet-title" ref={heading} tabIndex={-1}>
        Results
      </h2>
      <p className="results-score">
        {right} of {marked} right
        {skipped ? ", " + skipped + " skipped" : ""}
        {unmarked ? ", " + unmarked + " not marked" : ""}
      </p>
      {attempt.by_topic.length > 0 && (
        <>
          <h3 className="label" id="by-topic">
            By topic, weakest first
          </h3>
          <table className="results-table" aria-labelledby="by-topic">
            <thead>
              <tr>
                <th scope="col">Topic</th>
                <th scope="col">Right</th>
                <th scope="col">Wrong</th>
              </tr>
            </thead>
            <tbody>
              {attempt.by_topic.map((t) => (
                <tr key={t.topic}>
                  <th scope="row">{t.topic}</th>
                  <td>{t.right}</td>
                  <td>{t.wrong}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <p className="hint">
        Your next exams in this course lean toward the topics you got wrong.
      </p>
      {wrong + skipped > 0 && (
        <div className="form-actions">
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={onRetry}
          >
            Retry the {wrong + skipped} you got wrong or skipped
          </button>
        </div>
      )}
    </section>
  );
}
