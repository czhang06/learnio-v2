"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import type { ReactNode } from "react";
import {
  SessionProvider,
  getProviders,
  signIn,
  signOut,
  useSession,
} from "next-auth/react";
import {
  getMe,
  listSaved,
  setApiToken,
  setFollowing,
  setSaved,
} from "@/lib/api";
import type { Me } from "@/lib/api";
import { SESSION_REFRESH_SECONDS } from "@/lib/session";

interface Account {
  /** "loading" until the session is known; "guest" also when accounts are not set up. */
  status: "loading" | "guest" | "signed-in";
  me: Me | null;
  following: Set<string>;
  saved: Set<number>;
  /** Whether sign-in is set up (no providers, or NextAuth not configured,
   * is false); null until the providers are known. */
  canSignIn: boolean | null;
  follow: (code: string, on: boolean) => Promise<void>;
  save: (questionId: number, on: boolean) => Promise<void>;
  signIn: () => void;
  signOut: () => void;
}

const AccountContext = createContext<Account | null>(null);

export function useAccount(): Account {
  const account = useContext(AccountContext);
  if (!account) throw new Error("useAccount needs <Providers> above it");
  return account;
}

function AccountProvider({ children }: { children: ReactNode }) {
  const { data: session, status } = useSession();
  const token = session?.apiToken ?? null;
  // Set during render, not in an effect: children's effects run before ours,
  // and their first requests should already carry the token.
  setApiToken(token);

  const [me, setMe] = useState<Me | null>(null);
  const [canSignIn, setCanSignIn] = useState<boolean | null>(null);
  const [providerIds, setProviderIds] = useState<string[]>([]);

  useEffect(() => {
    let cancelled = false;
    getProviders()
      .then((p) => {
        if (cancelled) return;
        const ids = Object.keys(p ?? {});
        setProviderIds(ids);
        setCanSignIn(ids.length > 0);
      })
      .catch(() => !cancelled && setCanSignIn(false));
    return () => {
      cancelled = true;
    };
  }, []);
  const [saved, setSavedIds] = useState<Set<number>>(new Set());
  // Saves made before the first list of saved questions arrives, so that list can't undo them.
  const edits = useRef<Map<number, boolean> | null>(null);
  const signedIn = status === "authenticated" && token !== null;

  useEffect(() => {
    if (!signedIn) {
      setMe(null);
      setSavedIds(new Set());
      return;
    }
    let cancelled = false;
    getMe()
      .then((m) => !cancelled && setMe(m))
      .catch(() => !cancelled && setMe(null));
    edits.current = new Map();
    listSaved()
      .then((qs) => {
        if (cancelled) return;
        // A save or unsave made while this list was loading wins over it.
        const ids = new Set(qs.map((q) => q.id));
        edits.current?.forEach((on, id) => (on ? ids.add(id) : ids.delete(id)));
        edits.current = null;
        setSavedIds(ids);
      })
      .catch(() => {
        edits.current = null;
      });
    return () => {
      cancelled = true;
    };
    // Re-run only when the person changes, not on every token refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signedIn, session?.user?.email]);

  const follow = useCallback(async (code: string, on: boolean) => {
    await setFollowing(code, on);
    setMe(await getMe());
  }, []);

  const save = useCallback(async (questionId: number, on: boolean) => {
    edits.current?.set(questionId, on);
    setSavedIds((prev) => {
      const next = new Set(prev);
      if (on) next.add(questionId);
      else next.delete(questionId);
      return next;
    });
    try {
      await setSaved(questionId, on);
    } catch (err) {
      edits.current?.set(questionId, !on);
      setSavedIds((prev) => {
        const next = new Set(prev);
        if (on) next.delete(questionId);
        else next.add(questionId);
        return next;
      });
      throw err;
    }
  }, []);

  const value = useMemo<Account>(
    () => ({
      status:
        status === "loading" ? "loading" : signedIn ? "signed-in" : "guest",
      me,
      following: new Set((me?.courses ?? []).map((c) => c.code)),
      saved,
      canSignIn,
      follow,
      save,
      // With Google as the only way in, go straight to Google's account
      // picker; otherwise to our sign-in page, which lists the options.
      signIn: () =>
        void (providerIds.length === 1 && providerIds[0] === "google"
          ? signIn("google", { callbackUrl: window.location.href })
          : signIn(undefined, { callbackUrl: window.location.href })),
      signOut: () => void signOut(),
    }),
    [status, signedIn, me, saved, canSignIn, providerIds, follow, save],
  );
  return (
    <AccountContext.Provider value={value}>{children}</AccountContext.Provider>
  );
}

export default function Providers({ children }: { children: ReactNode }) {
  return (
    <SessionProvider
      refetchInterval={SESSION_REFRESH_SECONDS}
      refetchOnWindowFocus
    >
      <AccountProvider>{children}</AccountProvider>
    </SessionProvider>
  );
}
