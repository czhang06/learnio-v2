"use client";

import type { CSSProperties, KeyboardEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "next-view-transitions";
import { usePathname } from "next/navigation";
import QuestionItem from "@/components/QuestionItem";
import { useCanEdit } from "@/lib/useCanEdit";
import { useAccount } from "@/lib/account";
import {
  errorMessage,
  imageUrl,
  listQuestions,
  listSaved,
  listTopics,
} from "@/lib/api";
import type { Question, QuestionPage } from "@/lib/api";
import { coursePath } from "@/lib/courses";

interface Props {
  course: string;
  /** From the server; null if it could not load them, then they load here. */
  topics: string[] | null;
  /** The topic filter, from the URL (?topic=). "" for all topics. */
  topic: string;
  /** The first page of questions, from the server; null to load it here. */
  initial: QuestionPage | null;
}

/** The query string for a view: a topic, and whether only saved questions show. */
function viewQuery(topic: string, saved: boolean): string {
  const params = new URLSearchParams();
  if (topic) params.set("topic", topic);
  if (saved) params.set("saved", "1");
  const q = params.toString();
  return q ? "?" + q : "";
}

/** Stagger for questions fading in: each starts a little after the last. */
const STAGGER_MS = 45;
const STAGGER_MAX = 6;

/**
 * The question bank. The first page arrives with the HTML. Changing the topic
 * happens here in the browser: every topic's first page is fetched in the
 * background once the page is idle (and again on hover), so most changes are
 * instant. One that isn't ready keeps the current questions on screen, faded,
 * until the new ones fade in. The topic stays in the URL (?topic=), so a
 * filtered bank can be refreshed and shared.
 */
export default function QuestionBank({
  course,
  topics: serverTopics,
  topic: initialTopic,
  initial,
}: Props) {
  const pathname = usePathname();
  const [topics, setTopics] = useState<string[] | null>(serverTopics);
  // First pages already fetched, by topic ("" for all topics).
  const cache = useRef(
    new Map<string, QuestionPage>(initial ? [[initialTopic, initial]] : []),
  );
  const inflight = useRef(new Map<string, Promise<QuestionPage>>());
  // The topic picked in the filter, and the topic whose questions are shown:
  // they differ while a topic that wasn't fetched yet is loading.
  const [picked, setPicked] = useState(initialTopic);
  const pickedRef = useRef(initialTopic);
  const [topic, setTopic] = useState(initialTopic);
  // The topic whose page `items` holds. The same as `topic`, except in the
  // saved view, where the topic filter narrows the saved list instead.
  const itemsTopic = useRef(initialTopic);
  const [items, setItems] = useState<Question[]>(initial?.items ?? []);
  const [cursor, setCursor] = useState<number | null>(
    initial?.next_cursor ?? null,
  );
  const [firstLoad, setFirstLoad] = useState(initial === null);
  const [switching, setSwitching] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // "Saved only": the signed-in visitor's saved questions in this course,
  // narrowed by the topic filter like the rest. Its own toggle, not a topic.
  const [savedOnly, setSavedOnly] = useState(false);
  const savedOnlyRef = useRef(false);
  const [savedItems, setSavedItems] = useState<Question[]>([]);
  const [savedLoading, setSavedLoading] = useState(false);
  // Questions shown by the server's HTML don't animate (that would only delay
  // the first paint); ones swapped or added here fade in, from this index on.
  const [animateFrom, setAnimateFrom] = useState<number | null>(null);

  const account = useAccount();
  const { canEdit } = useCanEdit();
  const signedIn = account.status === "signed-in";

  const fetchTopic = useCallback(
    (t: string): Promise<QuestionPage> => {
      const hit = cache.current.get(t);
      if (hit) return Promise.resolve(hit);
      let pending = inflight.current.get(t);
      if (!pending) {
        pending = listQuestions({
          courseCode: course,
          topic: t || undefined,
          after: null,
        })
          .then((page) => {
            cache.current.set(t, page);
            return page;
          })
          .finally(() => inflight.current.delete(t));
        inflight.current.set(t, pending);
      }
      return pending;
    },
    [course],
  );

  const show = useCallback((t: string, page: QuestionPage) => {
    itemsTopic.current = t;
    setTopic(t);
    setItems(page.items);
    setCursor(page.next_cursor ?? null);
    setAnimateFrom(0);
    setSwitching(false);
    setFirstLoad(false);
  }, []);

  // The server could not load the questions in time (the API was waking up).
  useEffect(() => {
    if (initial !== null) return;
    fetchTopic(initialTopic)
      .then(
        (page) =>
          pickedRef.current === initialTopic && show(initialTopic, page),
      )
      .catch((err) => {
        setError(errorMessage(err));
        setFirstLoad(false);
      });
  }, [initial, initialTopic, fetchTopic, show]);

  useEffect(() => {
    if (serverTopics !== null) return;
    let cancelled = false;
    listTopics(course)
      .then((t) => !cancelled && setTopics(t))
      .catch(() => !cancelled && setTopics([]));
    return () => {
      cancelled = true;
    };
  }, [course, serverTopics]);

  // Once the page is idle, fetch every topic's first page, one at a time, and
  // warm the image of its first question, so changing topic is instant.
  useEffect(() => {
    if (!topics || firstLoad) return;
    let stopped = false;
    const idle =
      window.requestIdleCallback ??
      ((cb: () => void) => window.setTimeout(cb, 300));
    const handle = idle(async () => {
      for (const t of [""].concat(topics)) {
        if (stopped) return;
        try {
          const page = await fetchTopic(t);
          const first = page.items.find((q) => q.image_url);
          if (first?.image_url) new Image().src = imageUrl(first.image_url);
        } catch {
          return; // the API is struggling; topics still load when picked
        }
      }
    });
    return () => {
      stopped = true;
      if (window.cancelIdleCallback && typeof handle === "number")
        window.cancelIdleCallback(handle);
    };
  }, [topics, firstLoad, fetchTopic]);

  async function choose(next: string) {
    if (next === pickedRef.current) return;
    pickedRef.current = next;
    setPicked(next);
    setError(null);
    // Keep the URL in step without asking the server for a new page.
    window.history.replaceState(
      null,
      "",
      pathname + viewQuery(next, savedOnlyRef.current),
    );
    // Saved only: the saved list is already here, the topic just narrows it.
    // The topic's own page is fetched quietly for when Saved only goes off.
    if (savedOnlyRef.current) {
      setTopic(next);
      setAnimateFrom(0);
      void fetchTopic(next).catch(() => undefined);
      return;
    }
    await showTopic(next);
  }

  /** Show a topic's questions, from the cache or fetched; on failure, put the
   * filter back on the topic still shown. */
  async function showTopic(next: string) {
    const hit = cache.current.get(next);
    if (hit) {
      show(next, hit);
      return;
    }
    setSwitching(true);
    try {
      const page = await fetchTopic(next);
      if (pickedRef.current === next && !savedOnlyRef.current)
        show(next, page);
    } catch (err) {
      if (pickedRef.current !== next || savedOnlyRef.current) return;
      // Put the filter back on the topic still shown, so the picked oval
      // never claims questions that aren't on screen.
      const shownTopic = itemsTopic.current;
      pickedRef.current = shownTopic;
      setPicked(shownTopic);
      setTopic(shownTopic);
      window.history.replaceState(
        null,
        "",
        pathname + viewQuery(shownTopic, false),
      );
      setSwitching(false);
      const name = next ? "questions on " + next : "all questions";
      setError("Couldn't load " + name + ". " + errorMessage(err));
    }
  }

  /** Turn Saved only on or off. Saved questions change as you save and
   * unsave, so they're fetched afresh each time it goes on. */
  async function toggleSaved(on: boolean) {
    if (on === savedOnlyRef.current) return;
    setError(null);
    savedOnlyRef.current = on;
    setSavedOnly(on);
    window.history.replaceState(
      null,
      "",
      pathname + viewQuery(pickedRef.current, on),
    );
    if (!on) {
      setSavedLoading(false);
      // Back to the bank, on the topic picked meanwhile.
      if (itemsTopic.current !== pickedRef.current)
        await showTopic(pickedRef.current);
      else {
        setTopic(itemsTopic.current);
        setAnimateFrom(0);
      }
      return;
    }
    setSavedLoading(true);
    try {
      const list = await listSaved(course);
      if (!savedOnlyRef.current) return;
      setSavedItems(list);
      setTopic(pickedRef.current);
      setAnimateFrom(0);
    } catch (err) {
      if (!savedOnlyRef.current) return;
      savedOnlyRef.current = false;
      setSavedOnly(false);
      window.history.replaceState(
        null,
        "",
        pathname + viewQuery(pickedRef.current, false),
      );
      setError("Couldn't load your saved questions. " + errorMessage(err));
    } finally {
      setSavedLoading(false);
    }
  }

  async function showMore() {
    const t = topic;
    setLoadingMore(true);
    setError(null);
    try {
      const page = await listQuestions({
        courseCode: course,
        topic: t || undefined,
        after: cursor,
      });
      if (pickedRef.current !== t) return;
      setAnimateFrom(items.length);
      setItems((prev) => prev.concat(page.items));
      setCursor(page.next_cursor ?? null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoadingMore(false);
    }
  }

  const options = [""].concat(topics ?? []);

  // Opened with ?saved=1 (a refresh or a link): show the saved questions once
  // signed in. Signing out leaves the saved view.
  useEffect(() => {
    if (
      signedIn &&
      new URLSearchParams(window.location.search).get("saved") === "1"
    )
      void toggleSaved(true);
    if (account.status === "guest" && savedOnlyRef.current)
      void toggleSaved(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signedIn, account.status]);
  function onTopicKey(e: KeyboardEvent<HTMLDivElement>) {
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[
      e.key
    ];
    if (!step && e.key !== "Home" && e.key !== "End") return;
    e.preventDefault();
    const i = options.indexOf(picked);
    const next =
      e.key === "Home"
        ? 0
        : e.key === "End"
          ? options.length - 1
          : (i + (step ?? 0) + options.length) % options.length;
    void choose(options[next]);
    const group = e.currentTarget;
    requestAnimationFrame(() =>
      (
        group.querySelectorAll("button")[next] as HTMLButtonElement | undefined
      )?.focus(),
    );
  }
  const warm = (t: string) => {
    void fetchTopic(t).catch(() => undefined);
  };

  // The saved view shows once its list has arrived; until then the bank
  // stays on screen, faded, as when a topic loads.
  const savedView = savedOnly && !savedLoading;
  const busy = switching || savedLoading;
  // In the saved view, a question unsaved here leaves the list at once.
  const shown = savedView
    ? savedItems.filter(
        (q) => account.saved.has(q.id) && (!topic || q.topics.includes(topic)),
      )
    : items;
  const filtered = topic !== "";
  const empty = !firstLoad && !busy && shown.length === 0 && !error;
  const topicsReady = topics !== null;
  const showFilters = !topicsReady || options.length > 1 || signedIn;

  return (
    <section aria-label="Questions" className={showFilters ? "bank" : undefined}>
      {!topicsReady && (
        <div className="filters filters-loading" aria-hidden="true" />
      )}
      {topicsReady && showFilters && (
        <section className="filters" aria-label="Filter questions">
          <div>
            {/* The label row is always a toggle's height, so Saved only
                appearing once the session is known moves nothing. */}
            <div className="filter-head">
              {options.length > 1 && (
                <p id="qb-topic" className="filter-name">
                  Topic
                </p>
              )}
              {signedIn && (
                <button
                  type="button"
                  className="saved-toggle"
                  aria-pressed={savedOnly}
                  onClick={() => void toggleSaved(!savedOnly)}
                >
                  <span className="saved-toggle-star" aria-hidden="true" />
                  Saved only
                </button>
              )}
            </div>
            {/* One tab stop for the whole group; arrow keys move between topics. */}
            {options.length > 1 && (
              <div
                className="options"
                role="radiogroup"
                aria-labelledby="qb-topic"
                onKeyDown={onTopicKey}
              >
                {options.map((t) => (
                  <button
                    key={t}
                    type="button"
                    role="radio"
                    aria-checked={picked === t}
                    tabIndex={picked === t ? 0 : -1}
                    className="option"
                    onClick={() => void choose(t)}
                    onPointerEnter={() => warm(t)}
                    onFocus={() => warm(t)}
                  >
                    {t || "All topics"}
                  </button>
                ))}
              </div>
            )}
          </div>
        </section>
      )}

      <div>
        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}

        {empty && !filtered && !savedOnly && (
          <div className="empty">
            <p className="empty-title">No questions yet</p>
            {canEdit ? (
              <p>
                <Link
                  className="text-button"
                  href={coursePath(course, "upload")}
                >
                  Upload a past exam
                </Link>{" "}
                and its questions will appear here, laid out as they were
                printed.
              </p>
            ) : (
              <p>No past exams have been added to this course yet.</p>
            )}
          </div>
        )}
        {empty && savedView && !filtered && (
          <div className="empty">
            <p className="empty-title">Nothing saved in this course yet</p>
            <p>
              Use Save for later on any question and it will wait for you here.
            </p>
          </div>
        )}
        {empty && savedView && filtered && (
          <div className="empty">
            <p className="empty-title">Nothing saved on {topic}</p>
            <p>
              <button
                type="button"
                className="text-button"
                onClick={() => void choose("")}
              >
                Show saved questions on every topic
              </button>
            </p>
          </div>
        )}
        {empty && filtered && !savedOnly && (
          <div className="empty">
            <p className="empty-title">No questions on this topic yet</p>
            <p>
              <button
                type="button"
                className="text-button"
                onClick={() => void choose("")}
              >
                Show all topics
              </button>
            </p>
          </div>
        )}

        <h2 id="question-list" className="sr-note" tabIndex={-1}>
          {(savedView ? "Saved questions" : "Questions") +
            (filtered ? " on " + topic : "")}
        </h2>
        {firstLoad ? (
          // Nothing to show yet: placeholder cards stand in for the list, so
          // nothing jumps when the questions arrive.
          <div className="sheet" aria-hidden="true">
            {[0, 1, 2].map((i) => (
              <div key={i} className="question-skeleton" />
            ))}
          </div>
        ) : (
          shown.length > 0 && (
            // While another topic loads, the current questions stay, faded.
            <div
              className={"sheet" + (busy ? " is-stale" : "")}
              aria-busy={busy}
            >
              {busy && (
                <div className="sheet-progress" aria-hidden="true" />
              )}
              {/* Keyed by topic, so a new topic's list fades in from the top. */}
              <ol
                key={topic + (savedView ? "|saved" : "")}
                className="questions"
              >
                {shown.map((q, i) => {
                  const fade = animateFrom !== null && i >= animateFrom;
                  const style = fade
                    ? ({
                        animationDelay:
                          Math.min(i - animateFrom, STAGGER_MAX) * STAGGER_MS +
                          "ms",
                      } as CSSProperties)
                    : undefined;
                  return (
                    <li
                      key={q.id}
                      className={fade ? "q-enter" : undefined}
                      style={style}
                    >
                      <QuestionItem question={q} number={i + 1} />
                    </li>
                  );
                })}
              </ol>
            </div>
          )
        )}

        <div className="below-sheet" aria-live="polite">
          {(firstLoad || busy) && (
            <p className="sr-note">Loading questions…</p>
          )}
          {loadingMore && <p className="muted">Loading more questions…</p>}
          {!firstLoad && !busy && !savedView && !loadingMore && cursor !== null && (
            <button
              type="button"
              className="btn-quiet"
              onClick={() => void showMore()}
            >
              Show more questions
            </button>
          )}
        </div>
      </div>
    </section>
  );
}
