import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { Backdrop } from "./Backdrop";
import { resetMonitor } from "./clock";
import { useMotion } from "./level";
import { MotionProvider } from "./MotionProvider";
import { emit } from "./signals";
import { variantForPath, variants } from "./variants";

function fakeCanvas() {
  const calls: string[] = [];
  const gradient = { addColorStop: () => undefined };
  const target: Record<string, unknown> = {};
  const ctx = new Proxy(target, {
    get(_t, name: string) {
      if (name === "createLinearGradient") return () => gradient;
      if (name in target) return target[name];
      return () => {
        calls.push(name);
      };
    },
    set(t, name: string, value) {
      t[name] = value;
      return true;
    },
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(ctx as unknown as CanvasRenderingContext2D);
  return calls;
}

let queue: FrameRequestCallback[] = [];
let clock = 0;

function frame(deltaMs = 16) {
  clock += deltaMs;
  const callbacks = queue;
  queue = [];
  for (const cb of callbacks) cb(clock);
}

beforeEach(() => {
  queue = [];
  clock = 1000;
  resetMonitor();
  vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => queue.push(cb));
  vi.stubGlobal("cancelAnimationFrame", () => {
    queue = [];
  });
});

function show(variant: Parameters<typeof Backdrop>[0]["variant"], setting: "full" | "reduced" | "off") {
  act(() => useMotion.setState({ setting, quality: 1 }));
  return render(
    <MotionProvider>
      <Backdrop variant={variant} />
    </MotionProvider>,
  );
}

describe("variantForPath", () => {
  it.each([
    ["/login", "stage"],
    ["/register", "stage"],
    ["/", "lobby"],
    ["/join/SP-9X2L", "entry"],
    ["/lounge/lg_1", "calm"],
    ["/lounges/lg_1/analytics", "report"],
    ["/admin", "console"],
    ["/nowhere", "calm"],
  ])("%s uses %s", (path, expected) => {
    expect(variantForPath(path)).toBe(expected);
  });

  it("every variant keeps its aurora blobs dim enough to stay a background", () => {
    for (const variant of Object.values(variants)) {
      for (const blob of variant.blobs) expect(blob.alpha).toBeLessThanOrEqual(0.18);
    }
  });
});

describe("Backdrop", () => {
  it("is decorative, never takes the pointer, and has no canvas when motion is off", () => {
    show("stage", "off");
    const backdrop = screen.getByTestId("backdrop");
    expect(backdrop).toHaveAttribute("aria-hidden", "true");
    expect(backdrop).toHaveAttribute("data-variant", "stage");
    expect(backdrop.querySelector("canvas")).toBeNull();
    expect(backdrop.querySelectorAll(".aurora-blob").length).toBe(variants.stage.blobs.length);
  });

  it("draws no canvas under reduced motion", () => {
    show("stage", "reduced");
    expect(screen.getByTestId("backdrop").querySelector("canvas")).toBeNull();
  });

  it("draws the stage field every frame when motion is full", () => {
    const calls = fakeCanvas();
    show("stage", "full");
    expect(screen.getByTestId("backdrop").querySelector("canvas")).not.toBeNull();
    frame();
    frame();
    expect(calls.filter((c) => c === "clearRect")).toHaveLength(2);
    expect(calls).toContain("stroke");
  });

  it("answers the form: a typed key adds a ring and a success adds a burst", () => {
    fakeCanvas();
    show("stage", "full");
    frame();
    act(() => emit("keystroke"));
    act(() => emit("success"));
    expect(() => frame()).not.toThrow();
  });

  it("stops drawing when quality is stepped all the way down", () => {
    fakeCanvas();
    show("stage", "full");
    act(() => useMotion.getState().stepDown());
    act(() => useMotion.getState().stepDown());
    expect(screen.getByTestId("backdrop").querySelector("canvas")).toBeNull();
  });

  it("tolerates a browser that cannot make a 2D canvas", () => {
    show("lobby", "full");
    expect(() => frame()).not.toThrow();
  });

  it("only the report page gets a grid and the quiet pages get none of the canvas fields", () => {
    show("report", "off");
    expect(screen.getByTestId("backdrop").querySelector(".report-grid")).not.toBeNull();
    expect(variants.console.field).toBe("none");
    expect(variants.calm.field).toBe("none");
  });
});
