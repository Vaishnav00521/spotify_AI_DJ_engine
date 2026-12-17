import { act, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { AnimatedNumber } from "./AnimatedNumber";
import { Equaliser } from "./Equaliser";
import { useMotion } from "./level";
import { LogoMark } from "./LogoMark";
import { MotionProvider } from "./MotionProvider";
import { Panel } from "./Panel";
import { Pressable } from "./Pressable";
import { Reveal, Stagger } from "./Reveal";
import { Skeleton } from "./Skeleton";
import { staggerDelay } from "./tokens";

function withMotion(setting: "full" | "reduced" | "off", ui: React.ReactNode) {
  act(() => useMotion.setState({ setting }));
  return render(<MotionProvider>{ui}</MotionProvider>);
}

describe("tokens", () => {
  it("staggers by 40 ms and stops growing after eight items", () => {
    expect(staggerDelay(0)).toBe(0);
    expect(staggerDelay(3)).toBeCloseTo(0.12);
    expect(staggerDelay(8)).toBeCloseTo(0.32);
    expect(staggerDelay(40)).toBeCloseTo(0.32);
  });
});

describe("MotionProvider", () => {
  it("publishes the motion level on the page so CSS can follow it", () => {
    withMotion("reduced", <p>hi</p>);
    expect(document.documentElement.dataset.motion).toBe("reduced");
    act(() => useMotion.setState({ setting: "off" }));
    expect(document.documentElement.dataset.motion).toBe("off");
  });

  it("follows the device setting when the choice is Auto", () => {
    const listeners: ((e: { matches: boolean }) => void)[] = [];
    window.matchMedia = ((query: string) => ({
      matches: true,
      media: query,
      addEventListener: (_: string, cb: (e: { matches: boolean }) => void) => listeners.push(cb),
      removeEventListener: () => undefined,
    })) as unknown as typeof window.matchMedia;
    act(() => useMotion.setState({ setting: "auto", osReduced: false }));
    render(<MotionProvider>x</MotionProvider>);
    expect(document.documentElement.dataset.motion).toBe("reduced");
    act(() => listeners.forEach((cb) => cb({ matches: false })));
    expect(document.documentElement.dataset.motion).toBe("full");
    Reflect.deleteProperty(window, "matchMedia");
  });
});

describe("Reveal and Stagger", () => {
  it("shows content straight away when motion is off", () => {
    withMotion("off", <Reveal>Hello</Reveal>);
    expect(screen.getByText("Hello")).toBeVisible();
  });

  it("keeps content in the page (hidden only visually) when motion is full", () => {
    withMotion("full", <Reveal>Hello</Reveal>);
    expect(screen.getByText("Hello")).toBeInTheDocument();
  });

  it("wraps each child of a Stagger once", () => {
    withMotion("off", <Stagger><p>a</p><p>b</p><p>c</p></Stagger>);
    expect(screen.getAllByText(/^[abc]$/)).toHaveLength(3);
  });
});

describe("Panel", () => {
  it("is a labelled region with the live ring only when live", () => {
    const { rerender } = withMotion("off", (
      <Panel labelledBy="h">
        <h2 id="h">Queue</h2>
      </Panel>
    ));
    const region = screen.getByRole("region", { name: "Queue" });
    expect(region).not.toHaveClass("live-ring");
    rerender(
      <MotionProvider>
        <Panel labelledBy="h" live>
          <h2 id="h">Queue</h2>
        </Panel>
      </MotionProvider>,
    );
    expect(screen.getByRole("region", { name: "Queue" })).toHaveClass("live-ring");
  });
});

describe("Pressable", () => {
  it("shows bars, announces the busy text and cannot be pressed twice while loading", () => {
    withMotion("off", <Pressable loading loadingText="Signing in">Sign in</Pressable>);
    const button = screen.getByRole("button", { name: "Signing in" });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute("aria-busy", "true");
    expect(screen.queryByText("Sign in")).toBeNull();
  });

  it("is a plain button when not loading", () => {
    withMotion("off", <Pressable>Go</Pressable>);
    const button = screen.getByRole("button", { name: "Go" });
    expect(button).toBeEnabled();
    expect(button).toHaveAttribute("type", "button");
    expect(button).not.toHaveAttribute("aria-busy");
  });
});

describe("Skeleton, Equaliser and LogoMark", () => {
  it("hides a decorative skeleton from assistive technology but keeps a status role", () => {
    render(
      <>
        <Skeleton className="a" />
        <Skeleton className="b" role="status" aria-label="Loading tracks" />
      </>,
    );
    expect(screen.getByRole("status", { name: "Loading tracks" })).toBeInTheDocument();
    expect(document.querySelector(".a")).toHaveAttribute("aria-hidden", "true");
  });

  it("only moves when told to, and is hidden from assistive technology", () => {
    const { container, rerender } = render(<Equaliser moving={false} />);
    const eq = container.querySelector(".eq");
    expect(eq).toHaveAttribute("data-moving", "false");
    expect(eq).toHaveAttribute("aria-hidden", "true");
    rerender(<Equaliser moving bpm={124} bars={5} />);
    expect(container.querySelectorAll(".eq-bar")).toHaveLength(5);
    expect(container.querySelector(".eq")).toHaveAttribute("data-moving", "true");
  });

  it("is decorative by default and an image when given a label", () => {
    const { container, rerender } = render(<LogoMark />);
    expect(container.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
    rerender(<LogoMark label="AI DJ Studio logo" bounceKey={2} entrance />);
    expect(screen.getByRole("img", { name: "AI DJ Studio logo" })).toBeInTheDocument();
    expect(container.querySelector(".logo-bounce")).not.toBeNull();
    expect(container.querySelectorAll(".logo-draw")).toHaveLength(4);
  });
});

describe("AnimatedNumber", () => {
  it("shows the plain value when motion is off", () => {
    const { rerender } = withMotion("off", <AnimatedNumber value={3} />);
    expect(screen.getByText("3")).toBeInTheDocument();
    rerender(<MotionProvider><AnimatedNumber value={9} /></MotionProvider>);
    expect(screen.getByText("9")).toBeInTheDocument();
  });

  it("counts to the new value when motion is full, while screen readers get the final number at once", async () => {
    const { rerender } = withMotion("full", <AnimatedNumber value={1} />);
    expect(screen.getByText("1", { selector: ".sr-only" })).toBeInTheDocument();
    rerender(<MotionProvider><AnimatedNumber value={7} /></MotionProvider>);
    expect(screen.getByText("7", { selector: ".sr-only" })).toBeInTheDocument();
    await waitFor(() => expect(document.querySelector("[aria-hidden='true']")?.textContent).toBe("7"), { timeout: 3000 });
  });
});
