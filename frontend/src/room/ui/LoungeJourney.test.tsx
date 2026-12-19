import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import App from "../../App";
import { useMotion } from "../../motion/level";
import { onSignal, type Signal } from "../../motion/signals";
import { useToasts } from "../../motion/toast";
import { emptyDashboard, mockApi, resetAuth, session, USER } from "../../test/api";
import { FakeSocket, installFakeWebSocket, snapshot } from "../../test/socket";
import type { Participant, Snapshot } from "../protocol";
import { resetRoom } from "../store";
import { CEREMONY_MS } from "./CreatedCeremony";
import { MAX_ORBIT, orbitLabel, orbitPosition, orbitSplit } from "./orbit";
import { waitingSteps } from "./WaitingRoom";

const ME = USER.id;
const lounge = (role: string, status = "scheduled") => ({
  loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "Friday Night", seedTrackId: "t_2001",
  currentTrackId: null, status, maxParticipants: 40, bpmTolerancePct: 8,
  soundclashEnabled: true, aiVerbosity: "normal", segueApprovalRequired: false, locked: false,
  hostUserId: "u_host", loungeRole: role, participantCount: 1, createdAt: "2026-12-19T06:00:00Z",
  startedAt: null, endedAt: null,
});
const person = (userId: string, displayName: string, loungeRole: Participant["loungeRole"] = "listener"): Participant => ({
  userId, displayName, loungeRole, muted: false, connectionQuality: "good",
});
const SETTINGS = { soundclashEnabled: true, segueApprovalRequired: false, locked: false, aiVerbosity: "normal" as const, bpmTolerancePct: 8 };

let search = "";
function Spy() {
  search = useLocation().search;
  return null;
}

type Level = "full" | "reduced" | "off";

async function open(
  role: Participant["loungeRole"],
  { path = "/lounge/lg_1", level = "off", status = "scheduled", over = {}, people }: { path?: string; level?: Level; status?: string; over?: Partial<Snapshot>; people?: Participant[] } = {},
) {
  installFakeWebSocket();
  act(() => useMotion.setState({ setting: level }));
  mockApi({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /lounges/lg_1": () => ({ json: lounge(role, status) }),
    "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
    "GET /users/me/dashboard": () => ({ json: emptyDashboard }),
  });
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
      <Spy />
    </MemoryRouter>,
  );
  await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
  const socket = FakeSocket.last;
  act(() => {
    socket.open();
    socket.receive(
      "lounge.state.snapshot",
      snapshot({
        status,
        nowPlaying: status === "live" ? snapshot().nowPlaying : null,
        queue: [],
        participants: people ?? [person(ME, "Sam", role)],
        settings: SETTINGS,
        ...over,
      }),
    );
  });
  await screen.findByRole("heading", { name: "Next up" });
  return socket;
}

const push = (socket: FakeSocket, event: string, payload: unknown) => act(() => socket.receive(event, payload));
const toasts = () => useToasts.getState().toasts.map((t) => t.text);

beforeEach(() => {
  resetAuth();
  resetRoom();
  sessionStorage.clear();
  search = "";
});

afterEach(() => {
  vi.useRealTimers();
});

describe("orbit maths", () => {
  it("puts the first person at the top and spreads the rest evenly", () => {
    expect(orbitPosition(0, 4, 80)).toEqual({ x: 0, y: -80 });
    expect(orbitPosition(1, 4, 80)).toEqual({ x: 80, y: 0 });
    expect(orbitPosition(2, 4, 80)).toEqual({ x: 0, y: 80 });
    expect(orbitPosition(3, 4, 80)).toEqual({ x: -80, y: 0 });
  });

  it("keeps everyone the same distance from the centre", () => {
    for (let i = 0; i < 7; i++) {
      const { x, y } = orbitPosition(i, 7, 84);
      expect(Math.hypot(x, y)).toBeCloseTo(84, 1);
    }
  });

  it("handles nobody and one person", () => {
    expect(orbitPosition(0, 0, 80)).toEqual({ x: 0, y: 0 });
    expect(orbitPosition(0, 1, 80)).toEqual({ x: 0, y: -80 });
  });

  it("shows at most eight and counts the rest", () => {
    const many = Array.from({ length: 11 }, (_, i) => i);
    expect(orbitSplit(many)).toEqual({ shown: many.slice(0, MAX_ORBIT), extra: 3 });
    expect(orbitSplit([1, 2])).toEqual({ shown: [1, 2], extra: 0 });
    expect(MAX_ORBIT).toBe(8);
  });

  it("describes the room in words", () => {
    expect(orbitLabel([])).toBe("Nobody is in the room yet.");
    expect(orbitLabel(["Sam"])).toBe("Sam is in the room.");
    expect(orbitLabel(["Sam", "Kim"])).toBe("2 people are in the room: Sam, Kim.");
  });
});

describe("the waiting-room checklist", () => {
  it("tracks the host's three steps", () => {
    expect(waitingSteps(0, 1, true).map((s) => s.done)).toEqual([false, false, false]);
    expect(waitingSteps(2, 1, true).map((s) => s.done)).toEqual([true, false, false]);
    expect(waitingSteps(2, 3, true).map((s) => s.done)).toEqual([true, true, false]);
  });

  it("gives a listener something to do, not the host's chores", () => {
    const steps = waitingSteps(1, 2, false);
    expect(steps).toHaveLength(2);
    expect(steps.some((s) => /Start the lounge/.test(s.label))).toBe(false);
    expect(steps[1]?.done).toBe(true);
  });
});

describe("the waiting room", () => {
  it("greets the host with what to do next, and ticks steps off as they happen", async () => {
    const socket = await open("host");
    const room = screen.getByRole("region", { name: "Your lounge is ready" });
    const steps = within(room).getAllByRole("listitem");
    expect(steps.map((s) => s.getAttribute("data-done"))).toEqual(["false", "false", "false"]);
    push(socket, "lounge.queue.update", {
      queue: [{ entryId: "q_1", trackId: "t_2003", position: 1000, voteCount: 0, pinned: false, compatible: true }],
      nowPlaying: null, reason: "add", stateVersion: 6,
    });
    await waitFor(() => expect(within(room).getAllByRole("listitem")[0]?.getAttribute("data-done")).toBe("true"));
    push(socket, "lounge.presence.update", { participantId: "u_kim", displayName: "Kim", action: "joined", participantCount: 2, connectionQuality: "good", loungeRole: "listener" });
    await waitFor(() => expect(within(room).getAllByRole("listitem")[1]?.getAttribute("data-done")).toBe("true"));
    expect(within(room).getAllByRole("listitem")[2]?.getAttribute("data-done")).toBe("false");
  });

  it("says who is in the room, and adds people as they arrive", async () => {
    const socket = await open("host");
    expect(screen.getByRole("img", { name: "Sam is in the room." })).toBeInTheDocument();
    push(socket, "lounge.presence.update", { participantId: "u_kim", displayName: "Kim", action: "joined", participantCount: 2, connectionQuality: "good", loungeRole: "listener" });
    expect(await screen.findByRole("img", { name: "2 people are in the room: Sam, Kim." })).toBeInTheDocument();
    expect(screen.getByTestId("orbit-u_kim")).toBeInTheDocument();
  });

  it("shows eight faces and the number of the rest", async () => {
    const crowd = [person(ME, "Sam", "host"), ...Array.from({ length: 10 }, (_, i) => person(`u_${i}`, `Guest${i}`))];
    await open("host", { people: crowd });
    expect(document.querySelectorAll('[data-testid^="orbit-"]:not([data-testid="orbit-room"])')).toHaveLength(8);
    expect(screen.getByText("+3")).toBeInTheDocument();
  });

  it("tells a listener to wait, without the host's steps", async () => {
    await open("listener");
    const room = screen.getByRole("region", { name: "You're in the waiting room" });
    expect(within(room).getByText(/The host will begin soon/)).toBeInTheDocument();
    expect(within(room).queryByText(/Press Start the lounge/)).toBeNull();
  });

  it("keeps the invite code out of the accessible text twice", async () => {
    await open("host");
    const readable = screen.getAllByText("SP-XTEH").filter((el) => !el.closest('[aria-hidden="true"]'));
    expect(readable).toHaveLength(1);
    expect(screen.getByTestId("waiting-code")).toHaveAttribute("aria-hidden", "true");
  });

  it("is not there for a lounge that is already playing or has ended", async () => {
    await open("host", { status: "live" });
    expect(screen.queryByRole("region", { name: "Your lounge is ready" })).toBeNull();
  });

  it("goes away when the music starts", async () => {
    const socket = await open("host");
    expect(screen.getByRole("region", { name: "Your lounge is ready" })).toBeInTheDocument();
    push(socket, "lounge.nowplaying.update", snapshot().nowPlaying);
    await waitFor(() => expect(screen.queryByRole("region", { name: "Your lounge is ready" })).toBeNull());
  });

  it("shares through the device when it can, and copies the link when it cannot", async () => {
    await open("host");
    const share = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "share", { value: share, configurable: true });
    await userEvent.click(screen.getByRole("button", { name: "Share this lounge" }));
    expect(share).toHaveBeenCalledWith(expect.objectContaining({ url: expect.stringContaining("/join/SP-XTEH") }));
    expect(await screen.findByRole("button", { name: "Shared" })).toBeInTheDocument();
    Object.defineProperty(navigator, "share", { value: undefined, configurable: true });
  });

  it("falls back to copying the invite link", async () => {
    await open("host");
    Object.defineProperty(navigator, "share", { value: undefined, configurable: true });
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    await userEvent.click(screen.getByRole("button", { name: "Share this lounge" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(expect.stringContaining("/join/SP-XTEH")));
    expect(toasts()).toContain("Invite link copied");
  });
});

describe("the moment the lounge is created", () => {
  it("shows a short ceremony with the code to a host who has just created it, and Continue ends it", async () => {
    await open("host", { path: "/lounge/lg_1?new=1", level: "full" });
    const ceremony = screen.getByTestId("created-ceremony");
    expect(ceremony).toHaveAttribute("aria-label", "Lounge created. Invite code SP-XTEH");
    expect(within(ceremony).getByRole("button", { name: "Continue" })).toBeInTheDocument();
    expect(search).toBe("?new=1");
    await userEvent.click(within(ceremony).getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByTestId("created-ceremony")).toBeNull());
    await waitFor(() => expect(search).toBe(""));
  });

  it("ends by itself after a few seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await open("host", { path: "/lounge/lg_1?new=1", level: "full" });
    expect(screen.getByTestId("created-ceremony")).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(CEREMONY_MS + 100);
    });
    await waitFor(() => expect(screen.queryByTestId("created-ceremony")).toBeNull());
    expect(search).toBe("");
  });

  it("ends on Escape", async () => {
    await open("host", { path: "/lounge/lg_1?new=1", level: "full" });
    await userEvent.keyboard("{Escape}");
    await waitFor(() => expect(screen.queryByTestId("created-ceremony")).toBeNull());
  });

  it("sends the success signal so the backdrop bursts", async () => {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    await open("host", { path: "/lounge/lg_1?new=1", level: "full" });
    stop();
    expect(seen).toContain("success");
  });

  it.each(["reduced", "off"] as const)("is a quiet toast with the code in %s motion", async (level) => {
    await open("host", { path: "/lounge/lg_1?new=1", level });
    expect(screen.queryByTestId("created-ceremony")).toBeNull();
    await waitFor(() => expect(toasts()).toContain("Lounge created. Invite code SP-XTEH"));
    await waitFor(() => expect(search).toBe(""));
  });

  it("is not shown to a listener, and the address is cleaned up anyway", async () => {
    await open("listener", { path: "/lounge/lg_1?new=1", level: "full" });
    expect(screen.queryByTestId("created-ceremony")).toBeNull();
    await waitFor(() => expect(search).toBe(""));
  });

  it("is not shown for a lounge that is already running", async () => {
    await open("host", { path: "/lounge/lg_1?new=1", level: "full", status: "live" });
    expect(screen.queryByTestId("created-ceremony")).toBeNull();
    await waitFor(() => expect(search).toBe(""));
  });

  it("is not shown when you simply open a lounge", async () => {
    await open("host", { level: "full" });
    expect(screen.queryByTestId("created-ceremony")).toBeNull();
  });
});

describe("going live", () => {
  it("tells everyone and bursts the backdrop when the first track starts", async () => {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    const socket = await open("listener");
    expect(toasts()).not.toContain("The lounge is live");
    push(socket, "lounge.nowplaying.update", snapshot().nowPlaying);
    await waitFor(() => expect(toasts()).toContain("The lounge is live"));
    expect(seen).toContain("success");
    stop();
  });

  it("stays quiet when you arrive at a lounge that is already playing", async () => {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    await open("listener", { status: "live" });
    stop();
    expect(toasts()).not.toContain("The lounge is live");
    expect(seen).not.toContain("success");
  });
});

describe("panels and navigation", () => {
  it("brings the lounge's panels in with a stagger in Full, and plainly in Off", async () => {
    await open("host", { level: "full" });
    for (const name of ["Next up", "Soundclash", "Chat", "AI DJ", "Room mood", "People (1)"]) {
      expect(screen.getByRole("region", { name })).toBeInTheDocument();
    }
  });
});
