"use client";

import { useAccount } from "@/lib/account";

/**
 * Sign in, or the signed-in person's name and a way out. The slot sits at the
 * right end of the top bar and keeps a Sign in button's width while the
 * session loads, so nothing in the bar moves when it fills in.
 */
export default function AccountMenu() {
  const account = useAccount();
  const pending =
    account.status === "loading" ||
    (account.status === "guest" && account.canSignIn === null);
  let content = null;
  if (pending) {
    content = (
      <span
        className="btn-quiet btn-small account-placeholder"
        aria-hidden="true"
      >
        Sign in
      </span>
    );
  } else if (account.status === "guest") {
    if (account.canSignIn)
      content = (
        <button
          type="button"
          className="btn-quiet btn-small"
          onClick={account.signIn}
        >
          Sign in
        </button>
      );
  } else {
    const name = account.me?.name || account.me?.email || "Account";
    content = (
      <div className="account">
        {account.me?.picture ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            className="avatar"
            src={account.me.picture}
            alt=""
            width={24}
            height={24}
            referrerPolicy="no-referrer"
          />
        ) : (
          <span className="avatar avatar-initial" aria-hidden="true">
            {name.slice(0, 1).toUpperCase()}
          </span>
        )}
        <span className="account-name wide-only">{name}</span>
        <button type="button" className="text-button" onClick={account.signOut}>
          Sign out
        </button>
      </div>
    );
  }
  return <div className="account-slot">{content}</div>;
}
