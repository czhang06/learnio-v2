"use client";

import type { ReactNode } from "react";
import { useCanEdit } from "@/lib/useCanEdit";

export interface Step {
  title: string;
  body: ReactNode;
}

/** Numbered steps, in the sheet's gutter numerals. */
export function Steps({ steps, start = 1 }: { steps: Step[]; start?: number }) {
  return (
    <ol className="guide-steps" start={start}>
      {steps.map((step, i) => (
        <li key={step.title} className="guide-step">
          <span className="guide-step-number" aria-hidden="true">
            {start + i}
          </span>
          <div>
            <h3 className="guide-step-title">{step.title}</h3>
            <p>{step.body}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

const ADMIN_STEPS: Step[] = [
  {
    title: "Add a course",
    body: (
      <>
        Use Add course in the top bar and list the topics the course covers,
        separated by commas. Those topics are what LearnIO tags questions with.
      </>
    ),
  },
  {
    title: "Upload a past exam",
    body: (
      <>
        Open the course&apos;s Upload tab and drop in the exam as a PDF. LearnIO
        reads the text, splits it into individual questions, keeps their layout
        and code blocks, and tags each one with the course&apos;s topics.
        Uploading the same exam twice doesn&apos;t create duplicates.
      </>
    ),
  },
];

const HEADINGS = ["1.", "2)", "Question 3", "4 (10 marks)"];

/**
 * Adding courses and exams. On the read-only demo visitors can do neither,
 * so they get a short note instead of steps they can't follow; an admin who
 * unlocked the demo, or anyone running their own copy, gets the steps.
 */
export default function GuideAdmin({
  readOnly,
  firstStep,
}: {
  readOnly: boolean;
  firstStep: number;
}) {
  const { canEdit } = useCanEdit();
  if (readOnly && !canEdit) {
    return (
      <section className="guide-section" aria-labelledby="demo-h">
        <h2 id="demo-h" className="guide-heading">
          Adding your own exams
        </h2>
        <p>
          The question bank on this demo is curated, so adding courses and
          uploading exams are turned off. To build a bank from your own
          course&apos;s exams, run LearnIO yourself from the{" "}
          <a
            className="text-button"
            href="https://github.com/czhang06/learnio-v2"
          >
            GitHub repo
          </a>
          .
        </p>
      </section>
    );
  }
  return (
    <>
      <section className="guide-part" aria-labelledby="admin-h">
        <h2 id="admin-h" className="guide-heading guide-part-heading">
          Adding your own exams
        </h2>
        <Steps steps={ADMIN_STEPS} start={firstStep} />
      </section>
      <section className="guide-section" aria-labelledby="pdf-h">
        <h2 id="pdf-h" className="guide-heading">
          What your PDF needs
        </h2>
        <ul className="guide-list">
          <li>
            Real text, not a scan. LearnIO reads the text inside the PDF and
            can&apos;t read photos or scanned pages. If you can select words in
            your PDF viewer, it will work.
          </li>
          <li>
            Each question starts on its own line with a heading like one of
            these:
            <span className="guide-headings">
              {HEADINGS.map((h) => (
                <code key={h}>{h}</code>
              ))}
            </span>
          </li>
          <li>20 MB or smaller.</li>
        </ul>
        <p className="muted">
          If an upload finds no questions, nothing is added and the error says
          so. Check the headings first.
        </p>
      </section>
    </>
  );
}
