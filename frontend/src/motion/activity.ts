import { useSyncExternalStore } from "react";

let count = 0;
const listeners = new Set<() => void>();

function notify(): void {
  for (const listener of listeners) listener();
}

export function beginActivity(): void {
  count += 1;
  notify();
}

export function endActivity(): void {
  count = Math.max(0, count - 1);
  notify();
}

export function activityCount(): number {
  return count;
}

export function resetActivity(): void {
  count = 0;
  notify();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function useBusy(): boolean {
  return useSyncExternalStore(subscribe, () => count > 0);
}
