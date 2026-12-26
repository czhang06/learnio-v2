"use client";

import { useEffect, useRef, useState } from "react";
import { useAccount } from "@/lib/account";

/** A follow asked for before signing in, done once back and signed in. */
const PENDING = "learnio.follow_after_sign_in";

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
  // Back from signing in to follow this course: follow it.
  const signedIn = account.status === "signed-in";
  useEffect(() => {
    if (!signedIn) return;
    let pending: string | null = null;
    try {
      pending = window.sessionStorage.getItem(PENDING);
      if (pending) window.sessionStorage.removeItem(PENDING);
    } catch {
      return;
    }
    if (pending === code && !account.following.has(code))
      void account.follow(code, true).then(() => setFresh(true), () => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signedIn, code]);

  // Until the session is known, hold the button's place (invisibly), so the
  // tabs and questions below don't jump down when it appears.
  if (
    account.status === "loading" ||
    (account.status === "guest" && account.canSignIn === null)
  )
    return (
      <span
        className="btn-quiet btn-small follow-button follow-placeholder"
        aria-hidden="true"
      >
        Follow this course
      </span>
    );
  if (account.status === "guest") {
    if (!account.canSignIn) return null;
    // Following needs an account: sign in, and come back following it.
    return (
      <button
        type="button"
        className="btn-quiet btn-small follow-button"
        onClick={() => {
          try {
            window.sessionStorage.setItem(PENDING, code);
          } catch {
            // no storage: they follow by hand once back
          }
          account.signIn();
        }}
      >
        Follow this course
        <span className="sr-note"> (signs you in first)</span>
      </button>
    );
  }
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
