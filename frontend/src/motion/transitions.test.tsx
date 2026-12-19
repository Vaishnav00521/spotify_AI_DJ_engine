import { readFileSync } from "node:fs";
import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import { AppNav } from "../components/AppNav";
import { TrackCard } from "../components/tracks/TrackCard";
import { useAuth } from "../state/auth";
import { trackFixture, USER } from "../test/api";
import { useMotion } from "./level";
import { Panel } from "./Panel";

const css = readFileSync("src/index.css", "utf8");
const level = (setting: "full" | "reduced" | "off") => act(() => useMotion.setState({ setting }));

beforeEach(() => {
  useAuth.setState({ status: "authenticated", user: USER as never });
});

describe("Panel", () => {
  it("is a labelled region in every mode", () => {
    for (const mode of ["off", "reduced", "full"] as const) {
      level(mode);
      const { unmount } = render(
        <Panel labelledBy="x-heading" delay={0.2}>
          <h2 id="x-heading">Things</h2>
        </Panel>,
      );
      expect(screen.getByRole("region", { name: "Things" })).toBeInTheDocument();
      unmount();
    }
  });

  it("can be translucent and carry its own style", () => {
    level("off");
    render(
      <Panel labelledBy="y-heading" translucent style={{ boxShadow: "0 0 4px red" }}>
        <h2 id="y-heading">Glow</h2>
      </Panel>,
    );
    const region = screen.getByRole("region", { name: "Glow" });
    expect(region.className).toContain("bg-surface/85");
    expect(region.style.boxShadow).toBe("0 0 4px red");
  });

  it("is opaque by default", () => {
    level("off");
    render(
      <Panel labelledBy="z-heading">
        <h2 id="z-heading">Plain</h2>
      </Panel>,
    );
    const region = screen.getByRole("region", { name: "Plain" });
    expect(region.className).not.toContain("bg-surface/85");
    expect(region.className).toContain("bg-surface");
  });
});

describe("the navigation highlight", () => {
  function nav(path: string) {
    return render(
      <MemoryRouter initialEntries={[path]}>
        <AppNav />
      </MemoryRouter>,
    );
  }

  it("slides between pages with a shared highlight in Full, on the current page only", () => {
    level("full");
    nav("/library");
    const pills = document.querySelectorAll(".nav-pill");
    expect(pills).toHaveLength(1);
    expect(screen.getByRole("link", { name: "Library" }).contains(pills[0] as Element)).toBe(true);
    expect(screen.getByRole("link", { name: "Library" })).toHaveAttribute("aria-current", "page");
  });

  it("uses a plain background in Off and no highlight element", () => {
    level("off");
    nav("/liked");
    expect(document.querySelectorAll(".nav-pill")).toHaveLength(0);
    expect(screen.getByRole("link", { name: "Liked" }).className).toContain("bg-raised");
  });

  it("marks exactly one page as current", () => {
    level("reduced");
    nav("/");
    expect(screen.getAllByRole("link").filter((l) => l.getAttribute("aria-current") === "page")).toHaveLength(1);
  });
});

describe("track cards entering a list", () => {
  const track = trackFixture("t_1", "One", "Someone");

  function card(index?: number) {
    render(
      <MemoryRouter>
        <ul>
          <TrackCard track={track} {...(index === undefined ? {} : { index })} />
        </ul>
      </MemoryRouter>,
    );
    return screen.getByRole("listitem");
  }

  it("rise in one after another in Full", () => {
    level("full");
    const first = card(0);
    expect(first.className).toContain("rise-in");
    const delays = [0, 1, 2].map((i) => {
      const { unmount } = render(
        <MemoryRouter>
          <ul>
            <TrackCard track={track} index={i} />
          </ul>
        </MemoryRouter>,
      );
      const li = screen.getAllByRole("listitem").at(-1) as HTMLElement;
      const delay = parseFloat(li.style.animationDelay);
      unmount();
      return delay;
    });
    expect(delays[1]).toBeGreaterThan(delays[0] as number);
    expect(delays[2]).toBeGreaterThan(delays[1] as number);
  });

  it("stop getting later after the eighth, so a long list never waits", () => {
    level("full");
    const late = card(30);
    const ninth = parseFloat(late.style.animationDelay);
    expect(ninth).toBeLessThan(0.5);
  });

  it("do nothing when there is no index or motion is off", () => {
    level("full");
    expect(card().className).not.toContain("rise-in");
    level("off");
    document.body.innerHTML = "";
    expect(card(3).className).not.toContain("rise-in");
  });
});

describe("the stylesheet's base transitions", () => {
  it("sits in the base layer, so Tailwind's own transitions still win", () => {
    expect(css).toMatch(/@layer base \{\s*a,\s*summary,\s*button \{[^}]*transition-property/);
  });

  it("is switched off in Off by the existing blanket rule", () => {
    expect(css).toMatch(/\[data-motion="off"\] \*,[\s\S]*?transition: none !important/);
  });
});
