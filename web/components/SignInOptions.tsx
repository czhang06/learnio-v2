"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { getProviders, signIn } from "next-auth/react";

type Providers = Awaited<ReturnType<typeof getProviders>>;

/** The ways in: Google, and in local development a username-only test account. */
export default function SignInOptions({
  callbackUrl,
}: {
  callbackUrl: string;
}) {
  const [providers, setProviders] = useState<Providers>(null);
  const [loaded, setLoaded] = useState(false);
  const [username, setUsername] = useState("");

  useEffect(() => {
    getProviders()
      .then(setProviders)
      .catch(() => setProviders(null))
      .finally(() => setLoaded(true));
  }, []);

  function dev(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void signIn("dev", { username, callbackUrl });
  }

  if (!loaded) return <p className="hint">Loading…</p>;
  if (!providers || Object.keys(providers).length === 0)
    return (
      <p className="notice">
        Sign-in isn&rsquo;t set up on this copy of LearnIO.
      </p>
    );

  return (
    <div className="signin-options">
      {providers.google && (
        <button
          type="button"
          className="btn signin-google"
          onClick={() => void signIn("google", { callbackUrl })}
        >
          <svg aria-hidden="true" width="18" height="18" viewBox="0 0 18 18">
            <path
              fill="#fff"
              d="M17.6 9.2c0-.6-.1-1.2-.2-1.7H9v3.3h4.8a4.1 4.1 0 0 1-1.8 2.7v2.2h2.9c1.7-1.6 2.7-3.9 2.7-6.5z"
            />
            <path
              fill="#fff"
              opacity=".85"
              d="M9 18c2.4 0 4.5-.8 5.9-2.2L12 13.6c-.8.5-1.8.9-3 .9-2.3 0-4.3-1.6-5-3.7H1v2.3A9 9 0 0 0 9 18z"
            />
            <path
              fill="#fff"
              opacity=".7"
              d="M4 10.7a5.4 5.4 0 0 1 0-3.4V5H1a9 9 0 0 0 0 8l3-2.3z"
            />
            <path
              fill="#fff"
              opacity=".85"
              d="M9 3.6c1.3 0 2.5.5 3.4 1.3l2.6-2.6A9 9 0 0 0 1 5l3 2.3c.7-2.1 2.7-3.7 5-3.7z"
            />
          </svg>
          Continue with Google
        </button>
      )}
      {providers.dev && (
        <form onSubmit={dev} className="signin-dev">
          <label htmlFor="signin-username" className="label">
            Test account <span className="hint">local development only</span>
          </label>
          <div className="signin-dev-row">
            <input
              id="signin-username"
              name="username"
              className="field"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="ada"
              autoComplete="off"
              autoCapitalize="none"
              spellCheck={false}
            />
            <button type="submit" className="btn-quiet">
              Use a test account
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
