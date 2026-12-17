import { useMotion } from "./level";

type FrameCallback = (timeMs: number, deltaMs: number) => void;

export const TARGET_FRAME_MS = 1000 / 45;
const WINDOW = 60;
const BAD_WINDOWS_BEFORE_STEP_DOWN = 3;
const STALL_MS = 250;

const subscribers = new Set<FrameCallback>();
let handle = 0;
let previous = 0;
let samples: number[] = [];
let badWindows = 0;

export function median(values: number[]): number {
  if (values.length === 0) return 0;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? (sorted[mid] ?? 0) : ((sorted[mid - 1] ?? 0) + (sorted[mid] ?? 0)) / 2;
}

export function judgeWindow(deltas: number[], badSoFar: number): { bad: number; stepDown: boolean } {
  const slow = median(deltas) > TARGET_FRAME_MS;
  const bad = slow ? badSoFar + 1 : 0;
  return { bad, stepDown: bad >= BAD_WINDOWS_BEFORE_STEP_DOWN };
}

function monitor(delta: number): void {
  if (delta > STALL_MS) {
    samples = [];
    return;
  }
  samples.push(delta);
  if (samples.length < WINDOW) return;
  const verdict = judgeWindow(samples, badWindows);
  samples = [];
  badWindows = verdict.bad;
  if (verdict.stepDown) {
    badWindows = 0;
    useMotion.getState().stepDown();
  }
}

function tick(time: number): void {
  handle = requestAnimationFrame(tick);
  const delta = previous === 0 ? 16.7 : time - previous;
  previous = time;
  monitor(delta);
  for (const callback of subscribers) callback(time, delta);
}

function start(): void {
  if (handle !== 0 || document.hidden) return;
  previous = 0;
  handle = requestAnimationFrame(tick);
}

function stop(): void {
  if (handle !== 0) cancelAnimationFrame(handle);
  handle = 0;
  samples = [];
}

function onVisibility(): void {
  if (document.hidden) stop();
  else if (subscribers.size > 0) start();
}

export function subscribeFrame(callback: FrameCallback): () => void {
  if (subscribers.size === 0) document.addEventListener("visibilitychange", onVisibility);
  subscribers.add(callback);
  start();
  return () => {
    subscribers.delete(callback);
    if (subscribers.size === 0) {
      stop();
      document.removeEventListener("visibilitychange", onVisibility);
    }
  };
}

export function resetMonitor(): void {
  samples = [];
  badWindows = 0;
}
