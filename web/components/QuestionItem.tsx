import { useEffect, useMemo, useRef, useState } from "react";
import ImageViewer from "@/components/ImageViewer";
import QuestionText from "@/components/QuestionText";
import { imageUrl } from "@/lib/api";
import { useAccount } from "@/lib/account";
import type { Question, Result } from "@/lib/api";
import { formatMarks, parseQuestion } from "@/lib/questionFormat";
import type { Block } from "@/lib/questionFormat";

interface Props {
  question: Question;
  number: number;
  /** In an exam attempt: how the user marked themselves, and how to change it. */
  result?: Result | null;
  onMark?: (result: Result | null) => void;
}

// Class names are written out in full: Tailwind keeps only the class names it
// finds as literal strings in the source, so "mark-" + value would be dropped.
const MARKS: {
  value: Result;
  label: string;
  status: string;
  className: string;
}[] = [
  {
    value: "right",
    label: "Got it",
    status: "Got it",
    className: "mark mark-right",
  },
  {
    value: "wrong",
    label: "Missed it",
    status: "Missed",
    className: "mark mark-wrong",
  },
  {
    value: "skipped",
    label: "Skipped",
    status: "Skipped",
    className: "mark mark-skipped",
  },
];

/** Setup the exam printed once, before an earlier question, that this
 * question depends on too: the code listing or scenario it asks about. */
function SharedSetup({ blocks }: { blocks: Block[] }) {
  return (
    <section
      className="question-context"
      aria-label="Setup shared with earlier questions"
    >
      <p className="question-context-label">
        Setup, shared with earlier questions
      </p>
      <QuestionText blocks={blocks} />
    </section>
  );
}

/** Alt text for a question's image: its extracted text, cut at a word
 * boundary so it never stops mid-word. */
function altText(text: string): string {
  const flat = text.replace(/\s+/g, " ").trim();
  if (flat.length <= 300) return flat;
  const cut = flat.slice(0, 300);
  const space = cut.lastIndexOf(" ");
  return (space > 200 ? cut.slice(0, space) : cut) + "…";
}

/** The oval you fill in on an answer sheet; the button's label says the rest. */
function Oval() {
  return <span className="mark-oval" aria-hidden="true" />;
}

export default function QuestionItem({
  question,
  number,
  result,
  onMark,
}: Props) {
  const parsed = useMemo(() => parseQuestion(question.text), [question.text]);
  const context = useMemo(
    () => (question.context ? parseQuestion(question.context).blocks : null),
    [question.context],
  );
  const account = useAccount();
  const [saveError, setSaveError] = useState(false);
  // The printed image didn't load (the API went away, or the file is
  // missing): show the extracted text instead of a broken image.
  const [imageFailed, setImageFailed] = useState(false);
  const image = useRef<HTMLImageElement>(null);
  // An image in the server's HTML can fail before React is listening.
  useEffect(() => {
    const img = image.current;
    if (img && img.complete && img.naturalWidth === 0) setImageFailed(true);
  }, []);
  const saved = account.saved.has(question.id);
  // The full-screen viewer, and the button that opened it (focus goes back
  // there when it closes).
  const [zoomed, setZoomed] = useState(false);
  const zoomButton = useRef<HTMLButtonElement>(null);
  const alt =
    "Question " +
    number +
    (context ? ", below the setup it shares with earlier questions" : "") +
    ": " +
    altText(question.text);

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
          {/* Two digits, as an answer sheet numbers its rows. */}
          <span className="question-number">
            {String(number).padStart(2, "0")}
          </span>
          {/* Keyed, so it fades in again whenever the mark changes. */}
          {marked && (
            <span key={marked.value} className="question-status">
              {marked.status}
            </span>
          )}
        </div>
        {question.topics.length > 0 && (
          <p className="question-topics">On {question.topics.join(", ")}</p>
        )}
        {onMark && (
          <div
            className="marks no-print"
            role="group"
            aria-label={"How did question " + number + " go?"}
          >
            {MARKS.map((m) => (
              <button
                key={m.value}
                type="button"
                className={m.className}
                aria-pressed={result === m.value}
                onClick={() => onMark(result === m.value ? null : m.value)}
              >
                <Oval />
                {m.label}
              </button>
            ))}
          </div>
        )}
        {account.status === "signed-in" && (
          <button
            type="button"
            className="text-button save-button no-print"
            aria-pressed={saved}
            onClick={toggleSave}
          >
            {saved ? "Saved" : "Save for later"}
            {saveError && (
              <span className="sr-note"> (could not save, try again)</span>
            )}
          </button>
        )}
      </div>
      <div className="question-body">
        {question.image_url && !imageFailed ? (
          <>
            {/* The question as printed: matrices, maths and figures survive
                here, unlike in the extracted text. */}
            <div className="question-paper">
              <img
                ref={image}
                className="question-image"
                src={imageUrl(question.image_url)}
                alt={alt}
                width={question.image_width ?? undefined}
                height={question.image_height ?? undefined}
                loading={number <= 2 ? "eager" : "lazy"}
                decoding="async"
                onError={() => setImageFailed(true)}
                // A tap on the image opens the viewer too; the Enlarge
                // button below is the way in for keyboards and screen readers.
                onClick={() => setZoomed(true)}
                // The first question is usually the largest thing on screen: fetch it first.
                {...(number === 1 ? { fetchPriority: "high" as const } : {})}
              />
            </div>
            <div
              className="question-tools no-print"
              style={
                question.image_width
                  ? { maxWidth: question.image_width + "px" }
                  : undefined
              }
            >
              <details className="question-as-text">
                <summary>Show as text</summary>
                {context && <SharedSetup blocks={context} />}
                <QuestionText blocks={parsed.blocks} />
              </details>
              <button
                ref={zoomButton}
                type="button"
                className="question-zoom"
                aria-haspopup="dialog"
                onClick={() => setZoomed(true)}
              >
                <svg
                  aria-hidden="true"
                  width="14"
                  height="14"
                  viewBox="0 0 14 14"
                >
                  <path
                    d="M1 5V1h4M9 1h4v4M13 9v4H9M5 13H1V9"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="1.6"
                  />
                </svg>
                Enlarge<span className="sr-note"> question {number}</span>
              </button>
            </div>
            {zoomed && (
              <ImageViewer
                src={imageUrl(question.image_url)}
                alt={alt}
                title={"Question " + number}
                width={question.image_width}
                height={question.image_height}
                onClose={() => {
                  setZoomed(false);
                  zoomButton.current?.focus();
                }}
              />
            )}
          </>
        ) : (
          <>
            {context && <SharedSetup blocks={context} />}
            {parsed.marks && (
              <span className="question-marks">
                {formatMarks(parsed.marks)}
              </span>
            )}
            <QuestionText blocks={parsed.blocks} />
          </>
        )}
      </div>
    </article>
  );
}
