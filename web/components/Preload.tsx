"use client";

import { useEffect } from "react";

/** Downloads images the visitor is likely to need next (the first questions
 * of each course), once the current page has finished loading and the
 * browser is idle, so they show at once on the next page. */
export default function Preload({ images }: { images: string[] }) {
  useEffect(() => {
    let cancelled = false;
    const start = () => {
      const idle = window.requestIdleCallback ?? ((cb: () => void) => setTimeout(cb, 200));
      idle(() => {
        // One at a time, so they never compete with what the visitor does next.
        const next = (i: number) => {
          if (cancelled || i >= images.length) return;
          const img = new Image();
          img.onload = img.onerror = () => next(i + 1);
          img.src = images[i];
        };
        next(0);
      });
    };
    if (document.readyState === "complete") start();
    else window.addEventListener("load", start, { once: true });
    return () => {
      cancelled = true;
      window.removeEventListener("load", start);
    };
  }, [images]);
  return null;
}
