"use client";

import { useEffect, useState } from "react";
import WakePanel from "@/components/WakePanel";
import { useCurtain } from "@/lib/curtain";

const FADE_MS = 500;

/** The waking-up panel, kept in the root layout so it outlives the page
 * swap behind it and can fade out over the real page. */
export default function WakeCurtain() {
  const raised = useCurtain();
  const [shown, setShown] = useState(false);
  useEffect(() => {
    if (raised) {
      setShown(true);
      return;
    }
    const t = setTimeout(() => setShown(false), FADE_MS);
    return () => clearTimeout(t);
  }, [raised]);
  if (!raised && !shown) return null;
  return <WakePanel leaving={!raised} />;
}
