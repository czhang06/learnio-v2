import { useMemo, useState } from "react";
import QuestionText from "@/components/QuestionText";
import { imageUrl } from "@/lib/api";
import { useAccount } from "@/lib/account";
import type { Question, Result } from "@/lib/api";
import { formatMarks, parseQuestion } from "@/lib/questionFormat";

interface Props {
  question: Question;
  number: number;
  /** In an exam attempt: how the user marked themselves, and how to change it. */
  result?: Result | null;
  onMark?: (result: Result | null) => void;
}

// Class names are written out in full: Tailwind keeps only the class names it
// finds as literal strings in the source, so "mark-" + value would be dropped.
const MARKS: { value: Result; label: string; status: string; className: string }[] = [
  { value: "right", label: "Got it", status: "Got it", className: "mark mark-right" },
  { value: "wrong", label: "Missed it", status: "Missed", className: "mark mark-wrong" },
  { value: "skipped", label: "Skipped", status: "Skipped", className: "mark mark-skipped" },
];

function MarkIcon({ value }: { value: Result }) {
  return (
    <svg className="mark-icon" viewBox="0 0 16 16" width="16" height="16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2.25" strokeLinecap="round" strokeLinejoin="round">
      {value === "right" && <path d="M3 8.5l3.2 3L13 4.5" />}
      {value === "wrong" && <path d="M4 4l8 8M12 4l-8 8" />}
      {value === "skipped" && <path d="M3.5 8h9" />}
    </svg>
  );
}

export default function QuestionItem({ question, number, result, onMark }: Props) {
  const parsed = useMemo(() => parseQuestion(question.text), [question.text]);
  const account = useAccount();
  const [saveError, setSaveError] = useState(false);
  const saved = account.saved.has(question.id);

  function toggleSave() {
    setSaveError(false);
    account.save(question.id, !saved).catch(() => setSaveError(true));
  }
  const marked = MARKS.find((m) => m.value === result);
  return (
    <article className="question">
      {/* The marking margin: the number, how it went, and the marks. Marking
          tints the margin, so the state reads at a glance, and not by colour
          alone: the label and the pressed button say it too. */}
      <div className="question-margin" data-mark={marked?.value}>
        <div className="question-margin-head" aria-hidden="true">
          <span className="question-number">{number}</span>
          {/* Keyed, so it fades in again whenever the mark changes. */}
          {marked && (
            <span key={marked.value} className="question-status">
              {marked.status}
            </span>
          )}
        </div>
        {question.topics.length > 0 && <p className="question-topics">On {question.topics.join(", ")}</p>}
        {onMark && (
          <div className="marks no-print" role="group" aria-label={"How did question " + number + " go?"}>
            {MARKS.map((m) => (
              <button
                key={m.value}
                type="button"
                className={m.className}
                aria-pressed={result === m.value}
                onClick={() => onMark(result === m.value ? null : m.value)}
              >
                <MarkIcon value={m.value} />
                {m.label}
              </button>
            ))}
          </div>
        )}
        {account.status === "signed-in" && (
          <button type="button" className="text-button save-button no-print" aria-pressed={saved} onClick={toggleSave}>
            {saved ? "Saved" : "Save for later"}
            {saveError && <span className="sr-note"> (could not save, try again)</span>}
          </button>
        )}
      </div>
      <div className="question-body">
        {question.image_url ? (
          <>
            {/* The question as printed: matrices, maths and figures survive
                here, unlike in the extracted text. */}
            <div className="question-paper">
              <img
                className="question-image"
                src={imageUrl(question.image_url)}
                alt={"Question " + number + ": " + question.text.replace(/\s+/g, " ").slice(0, 300)}
                width={question.image_width ?? undefined}
                height={question.image_height ?? undefined}
                loading={number <= 2 ? "eager" : "lazy"}
                decoding="async"
                // The first question is usually the largest thing on screen: fetch it first.
                {...(number === 1 ? { fetchPriority: "high" as const } : {})}
              />
            </div>
            <details className="question-as-text no-print">
              <summary>Show as text</summary>
              <QuestionText blocks={parsed.blocks} />
            </details>
          </>
        ) : (
          <>
            {parsed.marks && <span className="question-marks">{formatMarks(parsed.marks)}</span>}
            <QuestionText blocks={parsed.blocks} />
          </>
        )}
      </div>
    </article>
  );
}
