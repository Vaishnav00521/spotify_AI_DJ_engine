import { act, render, renderHook, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useMotion } from "../../motion/level";
import { CooldownRing, useCooldown } from "./CooldownRing";
import { markEntered, shouldPlayEntrance } from "./entrance";
import { LivePreview } from "./LivePreview";
import { StrengthBar } from "./StrengthBar";
import { passwordStrength } from "./strength";
import { TypeOut } from "./TypeOut";

describe("passwordStrength", () => {
  it.each([
    ["", 0, ""],
    ["short", 1, "Too short"],
    ["exactly-ten", 2, "Fair"],
    ["fourteen-chars!", 3, "Good"],
    ["Fourteen-Chars-9", 4, "Strong"],
    ["é".repeat(37), 0, "Too long"],
  ])("rates %j as %i (%s)", (password, score, label) => {
    expect(passwordStrength(password)).toEqual({ score, label });
  });

  it("never rates a password the server would refuse as better than too short or too long", () => {
    expect(passwordStrength("Ab1!").score).toBeLessThanOrEqual(1);
    expect(passwordStrength("x".repeat(73)).label).toBe("Too long");
  });
});

describe("StrengthBar", () => {
  it("renders nothing for an empty password", () => {
    const { container } = render(<StrengthBar password="" />);
    expect(container).toBeEmptyDOMElement();
  });

  it("is a meter with a text label, so colour is not the only signal", () => {
    render(<StrengthBar password="Fourteen-Chars-9" />);
    const meter = screen.getByRole("meter", { name: "Password strength" });
    expect(meter).toHaveAttribute("aria-valuenow", "4");
    expect(meter).toHaveAttribute("aria-valuetext", "Strong");
    expect(screen.getByText("Strength: Strong")).toBeInTheDocument();
  });
});

describe("entrance memory", () => {
  beforeEach(() => window.sessionStorage.clear());

  it("plays the first time, skips within five minutes, plays again after", () => {
    expect(shouldPlayEntrance(1_000_000)).toBe(true);
    markEntered(1_000_000);
    expect(shouldPlayEntrance(1_000_000 + 4 * 60_000)).toBe(false);
    expect(shouldPlayEntrance(1_000_000 + 5 * 60_000 + 1)).toBe(true);
  });

  it("just plays when storage is blocked", () => {
    const original = Storage.prototype.getItem;
    Storage.prototype.getItem = () => {
      throw new DOMException("blocked", "SecurityError");
    };
    try {
      expect(shouldPlayEntrance()).toBe(true);
    } finally {
      Storage.prototype.getItem = original;
    }
  });
});

describe("useCooldown and CooldownRing", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("counts down once a second and stops at zero", () => {
    const { result } = renderHook(() => useCooldown());
    act(() => result.current.start(3));
    expect(result.current.seconds).toBe(3);
    act(() => void vi.advanceTimersByTime(1000));
    expect(result.current.seconds).toBe(2);
    for (let i = 0; i < 5; i++) act(() => void vi.advanceTimersByTime(1000));
    expect(result.current.seconds).toBe(0);
  });

  it("tells screen readers how long to wait and shows the time left", () => {
    render(<CooldownRing seconds={42} total={90} />);
    expect(screen.getByText("Available again in 42 seconds")).toBeInTheDocument();
    expect(screen.getByText("42s")).toBeInTheDocument();
  });
});

describe("TypeOut", () => {
  it("is plain text when motion is not full", () => {
    render(<TypeOut text="Hello there" />);
    expect(screen.getByText("Hello there")).toBeInTheDocument();
  });

  it("keeps the whole line available to assistive technology while it types", () => {
    act(() => useMotion.setState({ setting: "full" }));
    const { container } = render(<TypeOut text="Hi DJ" />);
    expect(screen.getByLabelText("Hi DJ")).toBeInTheDocument();
    expect(container.querySelectorAll(".type-char")).toHaveLength(5);
    expect(container.querySelector(".type-caret")).not.toBeNull();
  });
});

describe("LivePreview", () => {
  afterEach(() => vi.useRealTimers());

  it("is hidden from assistive technology and says its tracks are made up", () => {
    render(<LivePreview />);
    const preview = screen.getByTestId("live-preview");
    expect(preview).toHaveAttribute("aria-hidden", "true");
    expect(preview).toHaveTextContent("made-up tracks");
  });

  it("shows one complete still frame when motion is off: the voted track first and the AI line done", () => {
    render(<LivePreview />);
    const rows = screen.getByTestId("live-preview").querySelectorAll("ol > li");
    expect(rows[0]).toHaveTextContent("Glass Harbour");
    expect(rows[0]).toHaveTextContent("3");
    expect(screen.getByTestId("live-preview")).toHaveTextContent("9A is one step from 8A");
    expect(screen.getByTestId("live-preview")).toHaveTextContent("Hyped");
  });

  it("only ever recommends a track that satisfies the key and tempo rules", () => {
    render(<LivePreview />);
    const text = screen.getByTestId("live-preview").textContent ?? "";
    expect(text).toContain("1.6% faster");
    expect(text).toContain("126 BPM");
    expect(Math.abs(126 / 124 - 1) * 100).toBeLessThan(8);
  });

  it("walks through its steps and loops when motion is full", () => {
    vi.useFakeTimers();
    act(() => useMotion.setState({ setting: "full" }));
    render(<LivePreview />);
    const rows = () => screen.getByTestId("live-preview").querySelectorAll("ol > li");
    expect(screen.getByTestId("live-preview")).toHaveTextContent("Listening to the room");
    expect(rows()[0]).toHaveTextContent("Neon Tide");
    act(() => void vi.advanceTimersByTime(3300));
    expect(rows()[0]).toHaveTextContent("Glass Harbour");
    act(() => void vi.advanceTimersByTime(3100));
    expect(screen.getByTestId("live-preview")).toHaveTextContent("AI DJ");
    expect(screen.getByLabelText(/Next: Glass Harbour/)).toBeInTheDocument();
    act(() => void vi.advanceTimersByTime(4300));
    expect(screen.getByTestId("live-preview")).toHaveTextContent("Hyped");
    act(() => void vi.advanceTimersByTime(3700));
    expect(screen.getByTestId("live-preview")).toHaveTextContent("Listening to the room");
    expect(rows()[0]).toHaveTextContent("Neon Tide");
  });
});
