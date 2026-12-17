import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { judgeWindow, median, resetMonitor, subscribeFrame, TARGET_FRAME_MS } from "./clock";
import { useMotion } from "./level";

describe("median", () => {
  it("handles empty, odd and even lists", () => {
    expect(median([])).toBe(0);
    expect(median([5, 1, 3])).toBe(3);
    expect(median([4, 1, 3, 2])).toBe(2.5);
  });
});

describe("judgeWindow", () => {
  const fast = Array.from({ length: 60 }, () => 16.7);
  const slow = Array.from({ length: 60 }, () => TARGET_FRAME_MS + 10);

  it("steps down only after three slow windows in a row", () => {
    let bad = 0;
    for (let i = 1; i <= 3; i++) {
      const verdict = judgeWindow(slow, bad);
      bad = verdict.bad;
      expect(verdict.stepDown).toBe(i === 3);
    }
  });

  it("forgives a slow window followed by a fast one", () => {
    const first = judgeWindow(slow, 0);
    expect(first.bad).toBe(1);
    expect(judgeWindow(fast, first.bad)).toEqual({ bad: 0, stepDown: false });
  });
});

describe("the shared frame loop", () => {
  let queue: FrameRequestCallback[];
  let now: number;

  beforeEach(() => {
    queue = [];
    now = 1000;
    useMotion.setState({ quality: 1 });
    resetMonitor();
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => queue.push(cb));
    vi.stubGlobal("cancelAnimationFrame", () => {
      queue = [];
    });
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  function frame(deltaMs: number) {
    now += deltaMs;
    const callbacks = queue;
    queue = [];
    for (const callback of callbacks) callback(now);
  }

  it("runs every subscriber from one loop and stops when the last one leaves", () => {
    const a = vi.fn();
    const b = vi.fn();
    const offA = subscribeFrame(a);
    const offB = subscribeFrame(b);
    frame(16);
    expect(a).toHaveBeenCalledTimes(1);
    expect(b).toHaveBeenCalledTimes(1);
    offA();
    frame(16);
    expect(a).toHaveBeenCalledTimes(1);
    expect(b).toHaveBeenCalledTimes(2);
    offB();
    expect(queue).toHaveLength(0);
  });

  it("lowers the quality after about three seconds of slow frames", () => {
    const off = subscribeFrame(() => undefined);
    for (let i = 0; i < 60 * 3 + 2; i++) frame(40);
    expect(useMotion.getState().quality).toBe(0.5);
    off();
  });

  it("does not count a stall (a hidden tab coming back) as slowness", () => {
    const off = subscribeFrame(() => undefined);
    for (let i = 0; i < 200; i++) frame(i % 10 === 0 ? 2000 : 16);
    expect(useMotion.getState().quality).toBe(1);
    off();
  });
});
