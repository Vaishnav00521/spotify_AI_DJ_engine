import { describe, expect, it } from "vitest";

import { DRIFT_LIMIT_SECONDS, expectedPosition, formatClock, inOutro, needsSeek } from "./sync";
import type { NowPlaying } from "./protocol";

const np = (over: Partial<NowPlaying> = {}): NowPlaying => ({
  trackId: "t_2001", startedAt: 1_000_000, durationSeconds: 214, currentTs: 0, phase: "playing", stateVersion: 1, ...over,
});

describe("server clock", () => {
  it("uses the server's time: client time plus the offset", () => {
    expect(expectedPosition(np(), 1_030_000, 0)).toBe(30);
    expect(expectedPosition(np(), 1_030_000, 5_000)).toBe(35);
    expect(expectedPosition(np(), 1_030_000, -5_000)).toBe(25);
  });

  it("stays inside the track", () => {
    expect(expectedPosition(np(), 900_000, 0)).toBe(0);
    expect(expectedPosition(np(), 9_000_000, 0)).toBe(214);
  });

  it("seeks only when drift passes 750 ms", () => {
    expect(DRIFT_LIMIT_SECONDS).toBe(0.75);
    expect(needsSeek(30.0, 30.7)).toBe(false);
    expect(needsSeek(30.0, 30.75)).toBe(false);
    expect(needsSeek(30.0, 30.76)).toBe(true);
    expect(needsSeek(31.0, 30.0)).toBe(true);
  });

  it("is in the outro for the last 20 seconds, or when the server says so", () => {
    expect(inOutro(np(), 193)).toBe(false);
    expect(inOutro(np(), 194)).toBe(true);
    expect(inOutro(np({ phase: "outro" }), 10)).toBe(true);
  });

  it("formats m:ss", () => {
    expect(formatClock(0)).toBe("0:00");
    expect(formatClock(65.9)).toBe("1:05");
    expect(formatClock(-3)).toBe("0:00");
  });
});
