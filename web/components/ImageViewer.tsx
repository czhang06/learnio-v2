"use client";

import { useEffect, useId, useRef, useState } from "react";
import type { CSSProperties } from "react";

interface Props {
  src: string;
  alt: string;
  /** "Question 3": the dialog's title. */
  title: string;
  /** The image's display size in CSS px (from the API), when known. */
  width?: number | null;
  height?: number | null;
  onClose: () => void;
}

/**
 * A question's printed image, full screen. A modal <dialog>: the page behind
 * is inert (so focus stays inside), Escape closes it, and the caller puts
 * focus back on the control that opened it. It opens large enough to read
 * (at least the image's display size, so a phone pans sideways); "Fit to
 * screen" shows the whole question at once. Pinch zoom is left to the
 * browser, and the raw image is one link away.
 */
export default function ImageViewer({
  src,
  alt,
  title,
  width,
  height,
  onClose,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const close = useRef<HTMLButtonElement>(null);
  const titleId = useId();
  const [fit, setFit] = useState(false);
  const stage = useRef<HTMLDivElement>(null);
  // Wider than the screen (a phone, at reading size): say it pans.
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const check = () => setWide(el.scrollWidth > el.clientWidth + 4);
    check();
    const observer = new ResizeObserver(check);
    observer.observe(el);
    const img = el.querySelector("img");
    img?.addEventListener("load", check);
    return () => {
      observer.disconnect();
      img?.removeEventListener("load", check);
    };
  }, [fit]);

  useEffect(() => {
    const d = dialog.current;
    if (!d) return;
    if (!d.open) d.showModal();
    close.current?.focus();
    // Escape fires "cancel" then "close"; the close button calls close().
    // "close" is queued, so one from a remount (React's strict mode runs
    // effects twice) can arrive after the dialog was opened again: ignore it.
    const onCloseEvent = () => {
      if (!d.open) onClose();
    };
    d.addEventListener("close", onCloseEvent);
    return () => {
      d.removeEventListener("close", onCloseEvent);
      if (d.open) d.close();
    };
    // Opened once per mount; onClose may change identity on re-render.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <dialog
      ref={dialog}
      className="viewer no-print"
      aria-labelledby={titleId}
      // A click on the backdrop area (outside the image) closes it, as on
      // most image viewers; the image itself toggles the zoom.
      onClick={(e) => {
        if (e.target === e.currentTarget) dialog.current?.close();
      }}
    >
      <div className="viewer-bar">
        <h2 id={titleId} className="viewer-title">
          {title}
        </h2>
        <button
          type="button"
          className="btn-quiet btn-small viewer-fit"
          aria-pressed={fit}
          onClick={() => setFit((f) => !f)}
        >
          Fit<span className="wide-only">&nbsp;to screen</span>
        </button>
        <a
          className="text-button viewer-raw"
          href={src}
          target="_blank"
          rel="noopener"
        >
          Open image
        </a>
        <button
          ref={close}
          type="button"
          className="viewer-close"
          onClick={() => dialog.current?.close()}
        >
          <svg aria-hidden="true" width="14" height="14" viewBox="0 0 14 14">
            <path
              d="M1 1l12 12M13 1L1 13"
              stroke="currentColor"
              strokeWidth="2"
              fill="none"
            />
          </svg>
          Close
        </button>
      </div>
      {wide && !fit && (
        <p className="viewer-hint">
          Drag sideways to read the rest, or turn your phone.
        </p>
      )}
      <div
        ref={stage}
        className="viewer-stage"
        data-fit={fit || undefined}
        onClick={(e) => {
          if (e.target === e.currentTarget) dialog.current?.close();
        }}
      >
        <div className="viewer-paper">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            className="viewer-image"
            src={src}
            alt={alt}
            width={width ?? undefined}
            height={height ?? undefined}
            style={
              width
                ? ({ "--w": width + "px" } as CSSProperties)
                : undefined
            }
            onClick={() => setFit((f) => !f)}
          />
        </div>
      </div>
    </dialog>
  );
}
