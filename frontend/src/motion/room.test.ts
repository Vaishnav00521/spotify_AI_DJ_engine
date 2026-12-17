import { describe, expect, it } from "vitest";

import { clashLean } from "../App";
import { moodKey } from "../room/ui/mood";
import { coverColors, coverSpec, keyHue } from "../room/ui/cover";
import { CONFETTI_COUNT, CONFETTI_MS, confettiAlpha, createConfetti, stepConfetti } from "../room/ui/confettiMath";
import { ringFraction } from "../room/ui/CountdownRing";
import { addBubbles, MAX_BUBBLES, newReactions, reactionTotals } from "../room/ui/reactions";
import { tugShare } from "../room/ui/TugBar";
import { breathBeat, createFieldState, energyGain, ringColor, roomOrigin, contractRings } from "./fields";
import { overtakers } from "./hooks";
import { moodBlobs } from "./variants";

const seeded = () => {
  let x = 7;
  return () => {
    x = (x * 16807) % 2147483647;
    return x / 2147483647;
  };
};

describe("procedural cover art", () => {
  it("takes its hue from the Camelot number and its mood from the letter", () => {
    expect(keyHue("1A")).toEqual({ hue: 0, minor: true });
    expect(keyHue("8A")).toEqual({ hue: 210, minor: true });
    expect(keyHue("12B")).toEqual({ hue: 330, minor: false });
    expect(keyHue("9b")).toEqual({ hue: 240, minor: false });
  });

  it("falls back to a fixed hue for a key it cannot read", () => {
    expect(keyHue("13A").hue).toBe(262);
    expect(keyHue("").hue).toBe(262);
    expect(keyHue("8C").hue).toBe(262);
  });

  it("is the same picture for the same facts, and differs between keys", () => {
    const a = { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 };
    expect(coverSpec(a)).toEqual(coverSpec({ ...a }));
    expect(coverColors(coverSpec(a))).not.toEqual(coverColors(coverSpec({ ...a, camelotKey: "3B" })));
  });

  it("draws more rings for a faster track, within limits", () => {
    const base = { camelotKey: "8A", energy: 0.5, valence: 0.5 };
    expect(coverSpec({ ...base, bpm: 40 }).rings).toBe(3);
    expect(coverSpec({ ...base, bpm: 220 }).rings).toBe(9);
    expect(coverSpec({ ...base, bpm: 140 }).rings).toBeGreaterThan(coverSpec({ ...base, bpm: 90 }).rings);
  });

  it("keeps energy inside 0 to 1 for the energy ring", () => {
    expect(coverSpec({ bpm: 120, camelotKey: "8A", energy: 4, valence: 0.5 }).energy).toBe(1);
    expect(coverSpec({ bpm: 120, camelotKey: "8A", energy: -1, valence: 0.5 }).energy).toBe(0);
  });

  it("makes minor keys darker than major keys", () => {
    const minor = coverSpec({ bpm: 120, camelotKey: "5A", energy: 0.5, valence: 0.5 });
    const major = coverSpec({ bpm: 120, camelotKey: "5B", energy: 0.5, valence: 0.5 });
    expect(minor.lightness).toBeLessThan(major.lightness);
  });
});

describe("queue overtaking", () => {
  it("names the row that climbed past another", () => {
    expect(overtakers(["a", "b", "c"], ["a", "c", "b"])).toEqual(["c"]);
    expect(overtakers(["a", "b", "c"], ["c", "a", "b"])).toEqual(["c"]);
  });

  it("does not count rows that only shifted because a row above was removed", () => {
    expect(overtakers(["a", "b", "c"], ["b", "c"])).toEqual([]);
  });

  it("does not count a new row as a climber", () => {
    expect(overtakers(["a", "b"], ["a", "new", "b"])).toEqual([]);
  });

  it("is empty when nothing changed", () => {
    expect(overtakers(["a", "b"], ["a", "b"])).toEqual([]);
  });
});

describe("floating reactions", () => {
  const msg = (messageId: string, reactions: Record<string, number>) => ({ messageId, reactions });

  it("sees only reactions that grew", () => {
    const before = reactionTotals([msg("m1", { "🔥": 1 })]);
    const after = reactionTotals([msg("m1", { "🔥": 3, "❤️": 1 }), msg("m2", { "🔥": 1 })]);
    expect(newReactions(before, after)).toEqual([
      { emoji: "🔥", count: 3 },
      { emoji: "❤️", count: 1 },
    ]);
  });

  it("collapses a burst of the same emoji across messages into one bubble with a count", () => {
    const after = reactionTotals([msg("m1", { "🔥": 2 }), msg("m2", { "🔥": 2 })]);
    expect(newReactions({}, after)).toEqual([{ emoji: "🔥", count: 4 }]);
  });

  it("ignores reactions that were removed", () => {
    expect(newReactions({ "m1|🔥": 2 }, { "m1|🔥": 1 })).toEqual([]);
  });

  it("never keeps more than twelve bubbles, dropping the oldest", () => {
    const first = Array.from({ length: 10 }, (_, i) => ({ emoji: `e${i}`, count: 1 }));
    let bubbles = addBubbles([], first, 1, seeded());
    bubbles = addBubbles(bubbles, Array.from({ length: 6 }, (_, i) => ({ emoji: `f${i}`, count: 1 })), 11, seeded());
    expect(bubbles).toHaveLength(MAX_BUBBLES);
    expect(bubbles[0]?.emoji).toBe("e4");
    expect(bubbles.at(-1)?.emoji).toBe("f5");
    expect(new Set(bubbles.map((b) => b.id)).size).toBe(MAX_BUBBLES);
  });
});

describe("Soundclash bars", () => {
  it("splits the tug-of-war by votes and sits in the middle with none", () => {
    expect(tugShare(0, 0)).toBe(50);
    expect(tugShare(3, 1)).toBe(75);
    expect(tugShare(0, 4)).toBe(0);
    expect(tugShare(5, 0)).toBe(100);
  });

  it("shrinks the countdown ring and never leaves 0 to 1", () => {
    expect(ringFraction(45, 45)).toBe(1);
    expect(ringFraction(15, 60)).toBe(0.25);
    expect(ringFraction(0, 45)).toBe(0);
    expect(ringFraction(90, 45)).toBe(1);
    expect(ringFraction(5, 0)).toBe(0);
  });

  it("leans the backdrop toward whoever leads, and stays level with no votes", () => {
    expect(clashLean({ a: 0, b: 0 }, ["a", "b"])).toBe(0);
    expect(clashLean({ a: 1, b: 3 }, ["a", "b"])).toBe(0.5);
    expect(clashLean({ a: 3, b: 1 }, ["a", "b"])).toBe(-0.5);
    expect(clashLean({ a: 2, b: 2 }, ["a", "b"])).toBe(0);
    expect(clashLean(undefined, ["a", "b"])).toBe(0);
    expect(clashLean({ a: 1 }, ["a"])).toBe(0);
  });
});

describe("confetti", () => {
  it("makes about forty pieces in palette colours only", () => {
    const pieces = createConfetti(300, 200, seeded());
    expect(pieces).toHaveLength(CONFETTI_COUNT);
    expect(CONFETTI_COUNT).toBe(40);
    expect(new Set(pieces.map((p) => p.color)).size).toBeLessThanOrEqual(4);
    for (const piece of pieces) expect(piece.color).toMatch(/^#[0-9a-f]{6}$/i);
  });

  it("pulls pieces down over time and slows their sideways drift", () => {
    const pieces = createConfetti(300, 200, seeded());
    const first = { ...pieces[0]! };
    stepConfetti(pieces, 100);
    expect(pieces[0]!.vy).toBeGreaterThan(first.vy);
    expect(Math.abs(pieces[0]!.vx)).toBeLessThan(Math.abs(first.vx));
  });

  it("fades out by the end of 1.2 seconds", () => {
    expect(CONFETTI_MS).toBe(1200);
    expect(confettiAlpha(0)).toBe(1);
    expect(confettiAlpha(CONFETTI_MS)).toBe(0);
    expect(confettiAlpha(CONFETTI_MS * 2)).toBe(0);
  });
});

describe("room backdrop maths", () => {
  it("maps the mood score to the same three buckets as the label", () => {
    expect(moodKey(0.9)).toBe("hyped");
    expect(moodKey(0.65)).toBe("hyped");
    expect(moodKey(0.5)).toBe("steady");
    expect(moodKey(0.4)).toBe("mellow");
    expect(moodKey(0.1)).toBe("mellow");
  });

  it("has colours for hyped and mellow and none for steady", () => {
    expect(moodBlobs.steady).toHaveLength(0);
    expect(moodBlobs.hyped.length).toBeGreaterThan(0);
    expect(moodBlobs.mellow.length).toBeGreaterThan(0);
  });

  it("puts the rings behind the Now Playing column on a wide screen and the middle on a phone", () => {
    const wide = roomOrigin(1440, 900);
    expect(wide.x).toBeLessThan(720);
    expect(wide.y).toBeLessThanOrEqual(340);
    const phone = roomOrigin(375, 812);
    expect(phone.x).toBe(187.5);
  });

  it("scales ring strength with energy and leaves a typical track unchanged", () => {
    expect(energyGain(0.7)).toBeCloseTo(1, 5);
    expect(energyGain(1)).toBeGreaterThan(energyGain(0.2));
    expect(energyGain(5)).toBe(energyGain(1));
  });

  it("warms ring colour for happy tracks and cools it for sad ones", () => {
    expect(ringColor(0, 0, 0.8)).not.toBe(ringColor(0, 0, -0.8));
    expect(ringColor(0, 0, 0)).toBe(ringColor(0, 0));
    expect(ringColor(0, 1, 0)).toBe(ringColor(0, 1));
  });

  it("breathes slowly when nothing is playing and never spawns a beat ring", () => {
    const frames = [0, 700, 1400, 2100].map(breathBeat);
    for (const frame of frames) {
      expect(frame.pulse).toBeGreaterThanOrEqual(0);
      expect(frame.pulse).toBeLessThanOrEqual(1);
      expect(frame.index).toBe(0);
    }
    expect(new Set(frames.map((f) => f.pulse.toFixed(2))).size).toBeGreaterThan(1);
  });

  it("contracts rings inward when a lounge ends", () => {
    const state = createFieldState(800, 600, 0.3, seeded());
    contractRings(state, 6);
    expect(state.rings).toHaveLength(6);
    expect(state.rings.every((ring) => ring.inward === true)).toBe(true);
  });
});
