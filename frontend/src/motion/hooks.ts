import { useEffect, useRef, useState, type RefObject } from "react";

import { useBeatSource } from "./beat";
import { subscribeFrame } from "./clock";
import { useMotionLevel } from "./level";

export function useChanged<T>(value: T, ms = 900): boolean {
  const previous = useRef(value);
  const [changed, setChanged] = useState(false);
  useEffect(() => {
    if (Object.is(previous.current, value)) return;
    previous.current = value;
    setChanged(true);
    const id = window.setTimeout(() => setChanged(false), ms);
    return () => window.clearTimeout(id);
  }, [value, ms]);
  return changed;
}

export function useNewKeys(keys: readonly string[], ms = 1100, ready = true): ReadonlySet<string> {
  const seen = useRef<Set<string> | null>(null);
  const armed = useRef(false);
  if (!armed.current) {
    seen.current = new Set(keys);
    armed.current = ready;
  }
  const [fresh, setFresh] = useState<ReadonlySet<string>>(new Set());
  const signature = keys.join("|");
  useEffect(() => {
    const known = seen.current as Set<string>;
    const added = keys.filter((key) => !known.has(key));
    if (added.length === 0) return;
    for (const key of added) known.add(key);
    setFresh((before) => new Set([...before, ...added]));
    const id = window.setTimeout(() => setFresh((before) => new Set([...before].filter((key) => !added.includes(key)))), ms);
    return () => window.clearTimeout(id);
  }, [signature, ms]);
  return fresh;
}

export function overtakers(before: readonly string[], after: readonly string[]): string[] {
  const common = after.filter((key) => before.includes(key));
  const earlier = before.filter((key) => common.includes(key));
  return common.filter((key, index) => index < earlier.indexOf(key));
}

export function useOvertakers(keys: readonly string[], ms = 1000): ReadonlySet<string> {
  const previous = useRef<readonly string[]>(keys);
  const [moved, setMoved] = useState<ReadonlySet<string>>(new Set());
  const signature = keys.join("|");
  useEffect(() => {
    const before = previous.current;
    previous.current = keys;
    const up = overtakers(before, keys);
    if (up.length === 0) return;
    setMoved(new Set(up));
    const id = window.setTimeout(() => setMoved(new Set()), ms);
    return () => window.clearTimeout(id);
  }, [signature, ms]);
  return moved;
}

export function useBeatVar(ref: RefObject<HTMLElement | null>): void {
  const source = useBeatSource();
  const level = useMotionLevel();
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    if (level !== "full" || !source) {
      element.style.setProperty("--beat", "0");
      return;
    }
    return subscribeFrame(() => {
      element.style.setProperty("--beat", source.frame(Date.now()).pulse.toFixed(3));
    });
  }, [ref, source, level]);
}
