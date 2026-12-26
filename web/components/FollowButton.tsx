"use client";

import { useEffect, useRef, useState } from "react";
import { useAccount } from "@/lib/account";

export default function FollowButton({ code }: { code: string }) {
  const account = useAccount();
  const [busy, setBusy] = useState(false);
  // Just followed, with the pointer or focus still on the button: keep saying
  // "Following" rather than flipping straight to "Unfollow", which reads as if
  // the click did the opposite. Pointing at it again offers Unfollow.
  const [fresh, setFresh] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  // Cleared once the pointer is over anything else. A document listener, not
  // onPointerLeave: the label under the pointer is replaced on click, and
  // Chrome then never sends the button a pointerleave.
  useEffect(() => {
    if (!fresh) return;
    function onOver(e: PointerEvent) {
      if (!button.current?.contains(e.target as Node)) setFresh(false);
    }
    document.addEventListener("pointerover", onOver);
    return () => document.removeEventListener("pointerover", onOver);
  }, [fresh]);
  if (account.status !== "signed-in") return null;
  const following = account.following.has(code);

  async function toggle() {
    if (busy) return;
    setBusy(true);
    try {
      await account.follow(code, !following);
      setFresh(!following);
    } finally {
      setBusy(false);
    }
  }

  return (
    <button
      ref={button}
      type="button"
      className="btn-quiet btn-small follow-button"
      aria-pressed={following}
      // aria-disabled rather than disabled: a disabled button drops focus and
      // stops getting pointer events, which would strand the "fresh" state.
      aria-disabled={busy || undefined}
      data-fresh={fresh || undefined}
      onClick={toggle}
      onBlur={() => setFresh(false)}
    >
      {following ? (
        // Hover or focus shows what a click does; the toggle state (aria-pressed)
        // tells screen readers the same.
        <>
          <span className="follow-now">Following</span>
          <span className="follow-undo" aria-hidden="true">
            Unfollow
          </span>
        </>
      ) : (
        "Follow this course"
      )}
    </button>
  );
}
