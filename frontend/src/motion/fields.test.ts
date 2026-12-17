import { describe, expect, it, vi } from "vitest";

import {
  burstRings,
  createFieldState,
  drawField,
  easeOutCubic,
  mixColor,
  particleCount,
  ribbonCount,
  ribbonY,
  spawnRings,
} from "./fields";

const seeded = () => {
  let x = 7;
  return () => {
    x = (x * 16807) % 2147483647;
    return x / 2147483647;
  };
};

function fakeContext() {
  const calls: string[] = [];
  const gradient = { addColorStop: vi.fn() };
  const target: Record<string, unknown> = {};
  const ctx = new Proxy(target, {
    get(_t, name: string) {
      if (name === "createLinearGradient") return () => gradient;
      if (name in target) return target[name];
      return (...args: unknown[]) => {
        calls.push(`${name}:${args.length}`);
      };
    },
    set(t, name: string, value) {
      t[name] = value;
      return true;
    },
  });
  return { ctx: ctx as unknown as CanvasRenderingContext2D, calls };
}

describe("colour and easing helpers", () => {
  it("mixes between two palette colours", () => {
    expect(mixColor("#000000", "#ffffff", 0)).toBe("rgb(0,0,0)");
    expect(mixColor("#000000", "#ffffff", 1)).toBe("rgb(255,255,255)");
    expect(mixColor("#000000", "#ffffff", 2)).toBe("rgb(255,255,255)");
  });

  it("eases out from 0 to 1", () => {
    expect(easeOutCubic(0)).toBe(0);
    expect(easeOutCubic(1)).toBe(1);
    expect(easeOutCubic(0.5)).toBeGreaterThan(0.5);
  });

  it("uses fewer ribbons and particles when quality drops", () => {
    expect(ribbonCount(1)).toBeGreaterThan(ribbonCount(0.5));
    expect(particleCount(1)).toBeGreaterThan(particleCount(0.5));
  });
});

describe("rings", () => {
  it("adds one ring per new beat and none while the beat has not changed", () => {
    const state = createFieldState(800, 600, 0.3, seeded());
    state.beat = { phase: 0, index: 4, bar: 0, pulse: 1 };
    spawnRings(state);
    expect(state.rings).toHaveLength(1);
    expect(state.rings[0]?.strong).toBe(true);
    spawnRings(state);
    expect(state.rings).toHaveLength(1);
    state.beat = { phase: 0, index: 5, bar: 1, pulse: 1 };
    spawnRings(state);
    expect(state.rings).toHaveLength(2);
    expect(state.rings[1]?.strong).toBe(false);
  });

  it("caps the number of rings that can exist at once", () => {
    const state = createFieldState(800, 600, 0.3, seeded());
    burstRings(state, 40);
    expect(state.rings.length).toBeLessThanOrEqual(12);
  });
});

describe("ribbons", () => {
  it("settle down when the privacy lull is on", () => {
    const state = createFieldState(1000, 600, 0.3, seeded());
    state.time = 2000;
    const spread = (calm: number) => {
      state.calm = calm;
      const ys = [100, 300, 500, 700].map((x) => ribbonY(1, x, state, 7));
      return Math.max(...ys) - Math.min(...ys);
    };
    expect(spread(1)).toBeLessThan(spread(0));
  });

  it("bend away from the pointer", () => {
    const state = createFieldState(1000, 600, 0.3, seeded());
    state.time = 1000;
    const rest = ribbonY(3, 500, state, 7);
    state.pointer = { x: 500, y: rest + 10, active: true };
    expect(ribbonY(3, 500, state, 7)).toBeLessThan(rest);
    state.pointer = { x: 500, y: rest - 10, active: true };
    expect(ribbonY(3, 500, state, 7)).toBeGreaterThan(rest);
  });
});

describe("drawField", () => {
  it.each(["signal", "rings", "dots"] as const)("draws the %s field without error and clears first", (kind) => {
    const { ctx, calls } = fakeContext();
    const state = createFieldState(1280, 800, 0.4, seeded());
    state.beat = { phase: 0.1, index: 3, bar: 3, pulse: 0.6 };
    state.time = 500;
    drawField(ctx, state, kind);
    expect(calls[0]).toBe("clearRect:4");
    expect(calls.some((c) => c.startsWith("stroke") || c.startsWith("fill"))).toBe(true);
  });

  it("draws rings inward when asked", () => {
    const { ctx } = fakeContext();
    const state = createFieldState(800, 600, 0.3, seeded());
    state.beat = { phase: 0, index: 1, bar: 1, pulse: 1 };
    expect(() => drawField(ctx, state, "rings", true)).not.toThrow();
  });
});
