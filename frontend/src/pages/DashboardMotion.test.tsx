import { act, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import App from "../App";
import { EmptyRecord } from "../motion/EmptyRecord";
import { useMotion } from "../motion/level";
import { useRise } from "../motion/rise";
import { onSignal, type Signal } from "../motion/signals";
import { SplitText, splitUnits } from "../motion/SplitText";
import { apiError, catalogue, emptyDashboard, mockApi, resetAuth, session, trackFixture } from "../test/api";
import { REASON_LABEL, summarySentence } from "./dashboard";
import { JoinRing } from "./JoinRing";

const HEALTH = { "GET /health": () => ({ json: { status: "ok", db: "ok" } }) };
const signedIn = { "POST /auth/refresh": () => ({ json: session() }) };

const LOUNGE_ROW = { loungeId: "lg_1", vibeProfile: "Lo-Fi Chill", loungeRole: "co_dj", participantCount: 12 };
const RECS = {
  modelVersion: "m1",
  strategy: "hybrid",
  items: [
    { trackId: "t_1", title: "Neon Tide", artist: "Lumen Park", score: 0.9, reason: { type: "similar_to", text: "Similar to Night Drive." } },
    { trackId: "t_2", title: "Slow Orbit", artist: "Pale Harbour", score: 0.7, reason: { type: "co_listeners", text: "Listeners like you play this." } },
    { trackId: "t_3", title: "Glass Harbour", artist: "Nova Circuit", score: 0.5, reason: { type: "popular", text: "Popular right now." } },
  ],
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

function full() {
  act(() => useMotion.setState({ setting: "full" }));
}

beforeEach(() => resetAuth());

describe("the summary line under the greeting", () => {
  it.each([
    [0, 0, "You are not in a live lounge."],
    [1, 0, "You are in 1 live lounge."],
    [2, 0, "You are in 2 live lounges."],
    [0, 1, "You are not in a live lounge. 1 past session below."],
    [2, 7, "You are in 2 live lounges. 7 past sessions below."],
  ])("with %i live and %i past says: %s", (live, past, text) => {
    expect(summarySentence(live, past)).toBe(text);
  });
});

describe("text splitting", () => {
  it("splits by word and keeps the spaces", () => {
    expect(splitUnits("Hi, Robin Lee", "word")).toEqual(["Hi,", " ", "Robin", " ", "Lee"]);
  });

  it("splits by character", () => {
    expect(splitUnits("SP-9", "char")).toEqual(["S", "P", "-", "9"]);
  });

  it("renders plain text when motion is off", () => {
    render(<h1><SplitText text="Hi, Robin" /></h1>);
    expect(screen.getByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    expect(document.querySelector(".rise-in")).toBeNull();
  });

  it("keeps the full text readable to a screen reader while it animates", () => {
    full();
    render(<h1><SplitText text="Hi, Robin" /></h1>);
    expect(screen.getByRole("heading", { name: "Hi, Robin" })).toBeInTheDocument();
    const pieces = document.querySelectorAll('[aria-hidden="true"].rise-in');
    expect(pieces.length).toBe(3);
    const delays = Array.from(pieces).map((p) => parseFloat((p as HTMLElement).style.animationDelay));
    expect(delays).toEqual([...delays].sort((a, b) => a - b));
    expect(new Set(delays).size).toBe(2);
  });
});

describe("staggered rise", () => {
  it("adds nothing unless motion is full", () => {
    const { result } = renderHook(() => useRise());
    expect(result.current(0)).toEqual({});
  });

  it("delays each item a little more than the last, with a cap", () => {
    full();
    const { result } = renderHook(() => useRise(0.2));
    const delay = (i: number) => parseFloat(String(result.current(i).style?.animationDelay));
    expect(result.current(0).className).toBe("rise-in");
    expect(delay(1)).toBeGreaterThan(delay(0));
    expect(delay(20)).toBe(delay(8));
  });

  it("slides in from the side when asked", () => {
    full();
    const { result } = renderHook(() => useRise(0, "x"));
    expect(result.current(0).className).toBe("slide-in");
  });
});

describe("dashboard motion", () => {
  it("says where you stand under the name, not what time it is", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    await screen.findByRole("heading", { name: "Hi, Robin" });
    expect(await screen.findByText("You are not in a live lounge.")).toBeInTheDocument();
    expect(screen.queryByText(/Good (morning|afternoon|evening)|Late night/)).toBeNull();
  });

  it("brings live lounges in one after another when motion is full, and not otherwise", async () => {
    const routes = {
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({
        json: { ...emptyDashboard, activeLounges: [LOUNGE_ROW, { ...LOUNGE_ROW, loungeId: "lg_2", vibeProfile: "Deep House" }] },
      }),
    };
    mockApi(routes);
    const { unmount } = renderAt("/");
    await screen.findByText("Lo-Fi Chill");
    const quiet = screen.getAllByRole("link", { name: "Rejoin" }).map((a) => a.closest("li") as HTMLElement);
    expect(quiet.every((li) => !li.classList.contains("rise-in"))).toBe(true);
    unmount();

    resetAuth();
    mockApi(routes);
    full();
    renderAt("/");
    await screen.findByText("Lo-Fi Chill");
    const lis = screen.getAllByRole("link", { name: "Rejoin" }).map((a) => a.closest("li") as HTMLElement);
    expect(lis.every((li) => li.classList.contains("rise-in") && li.classList.contains("card-lift"))).toBe(true);
    const [a, b] = lis.map((li) => parseFloat(li.style.animationDelay));
    expect(b).toBeGreaterThan(a as number);
  });

  it("keeps each live lounge to one focusable Rejoin link", async () => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: { ...emptyDashboard, activeLounges: [LOUNGE_ROW] } }),
    });
    full();
    renderAt("/");
    const list = (await screen.findByText("Lo-Fi Chill")).closest("li") as HTMLElement;
    const links = within(list).getAllByRole("link");
    expect(links).toHaveLength(1);
    expect(links[0]).toHaveAttribute("href", "/lounge/lg_1");
    expect(links[0]?.className).toContain("after:absolute");
    expect(list.querySelector(".eq")).toBeNull();
  });

  it("shows the record drawing in the empty state", async () => {
    mockApi({ ...signedIn, ...HEALTH, "GET /users/me/dashboard": () => ({ json: emptyDashboard }) });
    renderAt("/");
    const text = await screen.findByText(/not in a lounge yet/i);
    expect(text.parentElement?.querySelector("svg.text-violet")).not.toBeNull();
  });

  it("labels each suggestion with why it was suggested, using only fields the API sends", async () => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /recommendations/me": () => ({ json: RECS }),
      ...catalogue(trackFixture("t_1", "Neon Tide", "Lumen Park"), trackFixture("t_2", "Slow Orbit", "Pale Harbour"), trackFixture("t_3", "Glass Harbour", "Nova Circuit")),
    });
    renderAt("/");
    const first = (await screen.findByText("Neon Tide")).closest("li") as HTMLElement;
    expect(within(first).getByText(REASON_LABEL.similar_to)).toBeInTheDocument();
    const second = screen.getByText("Slow Orbit").closest("li") as HTMLElement;
    expect(within(second).getByText(REASON_LABEL.co_listeners)).toBeInTheDocument();
    const third = screen.getByText("Glass Harbour").closest("li") as HTMLElement;
    expect(within(third).getByText(REASON_LABEL.popular)).toBeInTheDocument();
    const suggestions = within(first.closest("ul") as HTMLElement);
    expect(suggestions.queryByText(/%/)).toBeNull();
    expect(first.style.getPropertyValue("--tone")).toBe("var(--color-violet)");
  });

  it("slides suggestions in from the side with a stagger when motion is full", async () => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
      "GET /recommendations/me": () => ({ json: RECS }),
      ...catalogue(trackFixture("t_1", "Neon Tide", "Lumen Park"), trackFixture("t_2", "Slow Orbit", "Pale Harbour"), trackFixture("t_3", "Glass Harbour", "Nova Circuit")),
    });
    full();
    renderAt("/");
    await screen.findByText("Neon Tide");
    const items = ["Neon Tide", "Slow Orbit", "Glass Harbour"].map((t) => screen.getByText(t).closest("li") as HTMLElement);
    expect(items.every((li) => li.classList.contains("slide-in"))).toBe(true);
    const delays = items.map((li) => parseFloat(li.style.animationDelay));
    expect(delays[1]).toBeGreaterThan(delays[0] as number);
    expect(delays[2]).toBeGreaterThan(delays[1] as number);
  });

  it("shows the taste numbers as plain values in every mode", async () => {
    mockApi({
      ...signedIn,
      ...HEALTH,
      "GET /users/me/dashboard": () => ({
        json: {
          ...emptyDashboard,
          tasteProfile: {
            sampleSize: 20,
            bpmRange: { min: 118, median: 124, max: 132 },
            topKeys: [{ camelotKey: "8A", share: 0.5 }],
            avgEnergy: 0.79,
            avgValence: 0.61,
          },
        },
      }),
    });
    full();
    renderAt("/");
    expect(await screen.findByText("118 to 132 BPM")).toBeInTheDocument();
    expect(screen.getAllByText("0.79").length).toBeGreaterThan(0);
  });
});

describe("the empty-state record", () => {
  it("is decorative", () => {
    render(<EmptyRecord />);
    expect(document.querySelector("svg")).toHaveAttribute("aria-hidden", "true");
  });
});

describe("join ring", () => {
  it("is hidden from assistive technology in both states", () => {
    const { rerender } = render(<JoinRing state="joining" />);
    expect(screen.getByTestId("join-ring")).toHaveAttribute("aria-hidden", "true");
    expect(document.querySelector(".ring-close")).not.toBeNull();
    expect(document.querySelectorAll(".ring-shard")).toHaveLength(0);
    rerender(<JoinRing state="failed" />);
    expect(document.querySelector(".ring-close")).toBeNull();
    expect(document.querySelectorAll(".ring-shard")).toHaveLength(8);
  });
});

describe("join page signals", () => {
  const routes = (join: () => unknown) => ({
    ...signedIn,
    ...HEALTH,
    "POST /lounges/join": join as never,
    "GET /lounges/lg_54291302": () => ({
      json: {
        loungeId: "lg_54291302", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
        currentTrackId: null, status: "scheduled", maxParticipants: 40, bpmTolerancePct: 8,
        soundclashEnabled: true, aiVerbosity: "normal", segueApprovalRequired: false, locked: false,
        hostUserId: "u1", loungeRole: "listener", participantCount: 1, createdAt: "2026-12-17T06:00:00Z",
        startedAt: null, endedAt: null,
      },
    }),
    "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
  });

  function collect(): { seen: Signal[]; stop: () => void } {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    return { seen, stop };
  }

  it("sends a success signal when the join works", async () => {
    mockApi(routes(() => ({ json: { loungeId: "lg_54291302", loungeRole: "listener", status: "scheduled" } })));
    const { seen, stop } = collect();
    renderAt("/join/SP-XTEH");
    await screen.findByRole("heading", { name: "High-Energy EDM" });
    stop();
    expect(seen).toContain("success");
    expect(seen).not.toContain("error");
  });

  it("sends an error signal and breaks the ring when the join fails", async () => {
    mockApi(routes(() => apiError(409, "LOUNGE_FULL", "full")));
    const { seen, stop } = collect();
    renderAt("/join/SP-XTEH");
    await screen.findByRole("alert");
    stop();
    expect(seen).toEqual(["error"]);
    expect(screen.getByTestId("join-ring")).toHaveAttribute("data-state", "failed");
  });

  it("shows the joining ring and code while the request is pending", async () => {
    let release: () => void = () => undefined;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    mockApi(
      routes(async () => {
        await gate;
        return { json: { loungeId: "lg_54291302", loungeRole: "listener", status: "scheduled" } };
      }),
    );
    renderAt("/join/SP-XTEH");
    const status = await screen.findByRole("status", { name: "Joining the lounge" });
    expect(within(status).getByRole("heading", { name: "Joining SP-XTEH…" })).toBeInTheDocument();
    expect(screen.getByTestId("join-ring")).toHaveAttribute("data-state", "joining");
    release();
    await screen.findByRole("heading", { name: "High-Energy EDM" });
  });

  it("still reads the code correctly while motion is full", async () => {
    full();
    mockApi(routes(() => apiError(404, "NOT_FOUND", "x")));
    const spy = vi.fn();
    const stop = onSignal(spy);
    renderAt("/join/SP-XTEH");
    await screen.findByRole("alert");
    stop();
    expect(spy).toHaveBeenCalledWith("error");
    expect(screen.getByRole("heading", { name: "Couldn't join" })).toBeInTheDocument();
  });
});
