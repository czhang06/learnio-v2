"use client";

import { useSyncExternalStore } from "react";

/**
 * The full-screen "waking up" panel lives in the root layout, so it stays up
 * while the page behind it is swapped for the real one, then fades away.
 * Pages raise it while the API is asleep and lower it once it answers.
 */
let raised = false;
const listeners = new Set<() => void>();

function set(next: boolean) {
  if (raised === next) return;
  raised = next;
  listeners.forEach((l) => l());
}

export const raiseCurtain = () => set(true);
export const lowerCurtain = () => set(false);

export function useCurtain(): boolean {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => raised,
    () => false
  );
}
