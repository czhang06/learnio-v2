"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import WakePanel from "@/components/WakePanel";
import { apiUrl } from "@/lib/api";
import { lowerCurtain, raiseCurtain } from "@/lib/curtain";

/** Rendered when the server could not reach the API in time: the free tier
 * sleeps after 15 minutes idle. Covers the screen, polls until the API
 * answers, then reloads the page's data; the panel fades out over the real
 * page once it arrives. */
export default function ApiWaking() {
  const router = useRouter();
  useEffect(() => {
    // The root layout's copy of the panel takes over from this one, so it can
    // stay up while this page is replaced.
    raiseCurtain();
    let stopped = false;
    async function poll() {
      while (!stopped) {
        try {
          const res = await fetch(apiUrl("/api/health"), { cache: "no-store" });
          if (res.ok) {
            // Still mounted after this? The page's own requests were slower
            // than the health check: refresh again on the next round.
            router.refresh();
            await new Promise((r) => setTimeout(r, 5000));
            continue;
          }
        } catch {
          // still asleep
        }
        await new Promise((r) => setTimeout(r, 3000));
      }
    }
    void poll();
    return () => {
      stopped = true;
      // Unmounted: the refreshed page has replaced this one. Fade out.
      lowerCurtain();
    };
  }, [router]);

  // Server-rendered, so the panel is there from the first paint.
  return <WakePanel />;
}
