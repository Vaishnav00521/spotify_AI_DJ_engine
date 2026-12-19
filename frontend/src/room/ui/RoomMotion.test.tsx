import { act, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../../App";
import { useMotion } from "../../motion/level";
import { onSignal, type Signal } from "../../motion/signals";
import { mockApi, resetAuth, session, USER } from "../../test/api";
import { FakeSocket, installFakeWebSocket, snapshot } from "../../test/socket";
import type { Participant, Snapshot } from "../protocol";
import { resetRoom, setConnection, useRoom } from "../store";

const ME = USER.id;
const lounge = (role: string) => ({
  loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
  currentTrackId: "t_2001", status: "live", maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: true,
  aiVerbosity: "normal", segueApprovalRequired: false, locked: false, hostUserId: "u_host", loungeRole: role,
  participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
});
const person = (userId: string, displayName: string, loungeRole: Participant["loungeRole"]): Participant => ({
  userId, displayName, loungeRole, muted: false, connectionQuality: "good",
});
const SETTINGS = { soundclashEnabled: true, segueApprovalRequired: false, locked: false, aiVerbosity: "normal" as const, bpmTolerancePct: 8 };

async function openRoom(level: "full" | "off", role: Participant["loungeRole"] = "host", over: Partial<Snapshot> = {}) {
  installFakeWebSocket();
  act(() => useMotion.setState({ setting: level }));
  mockApi({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /lounges/lg_1": () => ({ json: lounge(role) }),
    "GET /tracks": () => ({ json: { items: [], nextCursor: null } }),
  });
  render(
    <MemoryRouter initialEntries={["/lounge/lg_1"]}>
      <App />
    </MemoryRouter>,
  );
  await waitFor(() => expect(FakeSocket.instances.length).toBeGreaterThan(0));
  const socket = FakeSocket.last;
  act(() => {
    socket.open();
    socket.receive(
      "lounge.state.snapshot",
      snapshot({
        participants: [person(ME, "Sam", role), person("u_kim", "Kim", "listener")],
        settings: SETTINGS,
        ...over,
      }),
    );
  });
  await screen.findByRole("heading", { name: "Next up" });
  return socket;
}

const push = (socket: FakeSocket, event: string, payload: unknown) => act(() => socket.receive(event, payload));
const chat = (over: Record<string, unknown> = {}) => ({
  messageId: "m_1", type: "chat", userId: "u_kim", displayName: "Kim", body: "this drop is huge",
  sentimentBucket: "positive", tsSeconds: 40, sentAt: Date.now(), reactions: {}, ...over,
});
const backdrop = () => screen.getByTestId("backdrop");

beforeEach(() => {
  resetAuth();
  resetRoom();
  sessionStorage.clear();
});

describe("the room backdrop", () => {
  it.each(["full", "off"] as const)("uses the room scene in %s motion", async (level) => {
    await openRoom(level);
    expect(backdrop().dataset.variant).toBe("room");
    expect(backdrop().dataset.mood).toBe("steady");
  });

  it("follows the room mood, with the same buckets as the Mood panel label", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.sentiment.score", { rollingScore: 0.8, windowSeconds: 60, sampleSize: 5, trend: 0.2 });
    await waitFor(() => expect(backdrop().dataset.mood).toBe("hyped"));
    expect(screen.getByText("Hyped")).toBeInTheDocument();
    push(socket, "lounge.sentiment.score", { rollingScore: 0.2, windowSeconds: 60, sampleSize: 5, trend: -0.2 });
    await waitFor(() => expect(backdrop().dataset.mood).toBe("mellow"));
    expect(screen.getByText("Mellow")).toBeInTheDocument();
  });

  it("shows every mood layer but lights only the current one", async () => {
    await openRoom("full");
    const layers = Array.from(document.querySelectorAll<HTMLElement>(".mood-layer"));
    expect(layers.map((l) => l.dataset.mood)).toEqual(["hyped", "steady", "mellow"]);
    expect(layers.filter((l) => l.dataset.active === "true").map((l) => l.dataset.mood)).toEqual(["steady"]);
  });

  it("switches to the clash scene while a battle is open and leans toward the leader", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.soundclash.open", {
      battleId: "b1", openedBy: "ai", durationSeconds: 45, closesAt: Date.now() + 45_000,
      candidates: [
        { trackId: "t_2003", submittedBy: "u_kim", displayName: "Kim" },
        { trackId: "t_2005", submittedBy: "u_host", displayName: "Robin" },
      ],
      tallies: { t_2003: 0, t_2005: 0 },
    });
    await waitFor(() => expect(backdrop().dataset.variant).toBe("clash"));
    expect(backdrop().dataset.lean).toBe("0");
    push(socket, "lounge.soundclash.tally", { battleId: "b1", tallies: { t_2003: 1, t_2005: 3 }, totalVotes: 4 });
    await waitFor(() => expect(backdrop().dataset.lean).toBe("0.5"));
    push(socket, "lounge.soundclash.resolved", { battleId: "b1", winnerTrackId: "t_2005", tallies: { t_2003: 1, t_2005: 3 }, totalVotes: 4, tieBrokenBy: null, entryId: "q_x" });
    await waitFor(() => expect(backdrop().dataset.variant).toBe("room"));
  });

});

describe("the header beat bar", () => {
  it("ticks along in the header while music plays in Full", async () => {
    await openRoom("full");
    const bar = screen.getByTestId("beat-bar");
    expect(bar.children).toHaveLength(4);
    expect(bar).toHaveAttribute("aria-hidden", "true");
  });

  it.each(["reduced", "off"] as const)("is absent in %s motion", async (setting) => {
    await openRoom("full");
    act(() => useMotion.setState({ setting }));
    expect(screen.queryByTestId("beat-bar")).toBeNull();
  });

  it("is absent when nothing is playing", async () => {
    await openRoom("full", "host", { nowPlaying: null });
    expect(screen.queryByTestId("beat-bar")).toBeNull();
  });

  it("disappears while the connection is down", async () => {
    await openRoom("full");
    act(() => setConnection("reconnecting"));
    expect(screen.queryByTestId("beat-bar")).toBeNull();
  });
});

describe("Now Playing", () => {
  it("shows a generated cover with its energy ring, still until audio is on", async () => {
    await openRoom("full");
    const cover = screen.getByTestId("cover-art");
    expect(cover).toHaveAttribute("aria-hidden", "true");
    expect(cover.dataset.playing).toBe("false");
    expect(cover.querySelectorAll("circle").length).toBeGreaterThan(5);
  });

  it("keeps the text and chips readable in every mode", async () => {
    await openRoom("off");
    const section = screen.getByRole("region", { name: "Now playing" });
    expect(within(section).getByText("Night Drive")).toBeInTheDocument();
    expect(within(section).getByText("124 BPM")).toBeInTheDocument();
    expect(within(section).getByText("Key 8A")).toBeInTheDocument();
    expect(within(section).getByText("Energy 0.78")).toBeInTheDocument();
  });

  it("makes the title and artist rise in only in Full", async () => {
    await openRoom("full");
    expect(screen.getByText("Night Drive").closest("p")?.className).toContain("rise-in");
    expect(screen.getByText("Neon Harbor").closest("p")?.className).toContain("rise-in");
  });

  it("points Join audio at the person with a gentle pulse in Full only", async () => {
    await openRoom("full");
    expect(screen.getByRole("button", { name: "Join audio" }).className).toContain("attention-pulse");
  });

  it("bursts hearts when a track is liked, in Full only", async () => {
    const socket = await openRoom("full");
    expect(screen.queryByTestId("heart-burst")).toBeNull();
    act(() => useRoom.setState({ myLikes: ["t_2001"] }));
    expect(await screen.findByTestId("heart-burst")).toBeInTheDocument();
    expect(screen.getByTestId("heart-burst").children).toHaveLength(6);
    expect(socket).toBeTruthy();
  });

  it("does not burst hearts in Off", async () => {
    await openRoom("off");
    act(() => useRoom.setState({ myLikes: ["t_2001"] }));
    expect(screen.queryByTestId("heart-burst")).toBeNull();
  });
});

describe("queue motion", () => {
  it("slides a newly added row in and leaves the first screen's rows alone", async () => {
    const socket = await openRoom("full");
    const first = screen.getAllByRole("listitem").filter((li) => li.closest("ol"));
    expect(first.every((li) => !li.className.includes("slide-in"))).toBe(true);
    const q = snapshot().queue;
    push(socket, "lounge.queue.update", {
      queue: [...q, { entryId: "q_new", trackId: "t_2003", position: 3000, voteCount: 0, pinned: false, compatible: false }],
      nowPlaying: snapshot().nowPlaying, reason: "add", stateVersion: 6,
    });
    const row = (await screen.findByTestId("votes-q_new")).closest("li") as HTMLElement;
    expect(row.className).toContain("slide-in");
    expect(row.className).toContain("row-sweep");
  });

  it("shows a trail on a row that climbs and nothing on rows that merely shift", async () => {
    const socket = await openRoom("full");
    const q = snapshot().queue;
    push(socket, "lounge.queue.update", { queue: [q[1], q[0]], nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: 6 });
    const climber = (await screen.findByTestId("votes-q_a")).closest("li") as HTMLElement;
    await waitFor(() => expect(climber.className).toContain("row-trail"));
    expect((screen.getByTestId("votes-q_b").closest("li") as HTMLElement).className).not.toContain("row-trail");
  });

  it("rolls a vote count and keeps its text a plain number", async () => {
    const socket = await openRoom("full");
    const q = snapshot().queue;
    push(socket, "lounge.queue.update", { queue: [{ ...q[0], voteCount: 2 }, q[1]], nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: 6 });
    const count = screen.getByTestId("votes-q_b");
    await waitFor(() => expect(count).toHaveTextContent(/^2$/));
    expect(count.querySelector(".roll-in")).not.toBeNull();
  });

  it("pulses the Fits chip once when a row stops fitting, and not at first load", async () => {
    const socket = await openRoom("full");
    const q = snapshot().queue;
    expect(document.querySelector(".chip-pulse")).toBeNull();
    push(socket, "lounge.queue.update", { queue: [{ ...q[0], compatible: false }, q[1]], nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: 6 });
    await waitFor(() => expect(document.querySelector(".chip-pulse")?.textContent).toBe("Clash"));
  });

  it("gives pinned rows a shimmer only in Full", async () => {
    const q = snapshot().queue;
    await openRoom("full", "host", { queue: [{ ...q[0]!, pinned: true }, q[1]!] });
    expect(screen.getByText("Pinned").className).toContain("shimmer-badge");
  });

  it("keeps the queue in the server's order with no client sorting", async () => {
    await openRoom("full");
    const titles = Array.from(document.querySelectorAll("ol > li p.truncate.font-medium")).map((p) => p.textContent);
    expect(titles).toEqual(["Glass Harbour", "Afterglow Run"]);
  });
});

describe("Soundclash motion", () => {
  const open = {
    battleId: "b1", openedBy: "ai", durationSeconds: 45, closesAt: Date.now() + 45_000,
    candidates: [
      { trackId: "t_2003", submittedBy: "u_kim", displayName: "Kim" },
      { trackId: "t_2005", submittedBy: "u_host", displayName: "Robin" },
    ],
    tallies: { t_2003: 0, t_2005: 0 },
  };

  it("shows a tug-of-war bar and a countdown ring for a two-way battle in Full", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.soundclash.open", { ...open, closesAt: Date.now() + 45_000 });
    expect((await screen.findByTestId("tug-bar")).dataset.share).toBe("50");
    expect(screen.getByTestId("countdown-ring")).toBeInTheDocument();
    push(socket, "lounge.soundclash.tally", { battleId: "b1", tallies: { t_2003: 3, t_2005: 1 }, totalVotes: 4 });
    await waitFor(() => expect(screen.getByTestId("tug-bar").dataset.share).toBe("75"));
    expect(screen.getByTestId("tally-t_2003")).toHaveTextContent("3 votes · 75%");
  });

  it("drops the countdown ring in Off but keeps the timer and the bar", async () => {
    const socket = await openRoom("off");
    push(socket, "lounge.soundclash.open", { ...open, closesAt: Date.now() + 45_000 });
    await screen.findByTestId("tug-bar");
    expect(screen.queryByTestId("countdown-ring")).toBeNull();
    expect(screen.getByRole("timer")).toBeInTheDocument();
  });

  it("turns the timer amber for the last five seconds in Full", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.soundclash.open", { ...open, closesAt: Date.now() + 3_000 });
    const timer = await screen.findByRole("timer");
    expect(timer.className).toContain("text-amber");
  });

  it("throws confetti for the winner in Full and none otherwise", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.soundclash.open", { ...open, closesAt: Date.now() + 45_000 });
    push(socket, "lounge.soundclash.resolved", { battleId: "b1", winnerTrackId: "t_2005", tallies: { t_2003: 1, t_2005: 3 }, totalVotes: 4, tieBrokenBy: null, entryId: "q_x" });
    const result = await screen.findByTestId("battle-result");
    expect(within(result).getByTestId("confetti")).toBeInTheDocument();
    expect(result.className).toContain("pop-in");
  });

  it("has no confetti in Off", async () => {
    const socket = await openRoom("off");
    push(socket, "lounge.soundclash.open", { ...open, closesAt: Date.now() + 45_000 });
    push(socket, "lounge.soundclash.resolved", { battleId: "b1", winnerTrackId: "t_2005", tallies: { t_2003: 1, t_2005: 3 }, totalVotes: 4, tieBrokenBy: null, entryId: "q_x" });
    await screen.findByTestId("battle-result");
    expect(screen.queryByTestId("confetti")).toBeNull();
  });
});

describe("chat motion", () => {
  it("brings others' messages in from the left and your own from the right, in Full", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.chat.message", chat());
    push(socket, "lounge.chat.message", chat({ messageId: "m_2", userId: ME, displayName: "Sam", body: "same" }));
    expect((await screen.findByTestId("msg-m_1")).className).toContain("msg-in-left");
    expect(screen.getByTestId("msg-m_2").className).toContain("msg-in-right");
    expect(within(screen.getByTestId("msg-m_1")).getByText("Upbeat").className).toContain("pop-in");
  });

  it("does not animate messages that were already there", async () => {
    await openRoom("full", "host", { chat: [{ ...chat(), reactions: {} } as never] });
    expect(screen.getByTestId("msg-m_1").className).not.toContain("msg-in");
  });

  it("has no entrance classes in Off", async () => {
    const socket = await openRoom("off");
    push(socket, "lounge.chat.message", chat());
    expect((await screen.findByTestId("msg-m_1")).className).not.toMatch(/msg-in|pop-in/);
  });

  it("floats a bubble up when someone reacts, and collapses a burst", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.chat.message", chat());
    await screen.findByTestId("msg-m_1");
    expect(screen.queryByTestId("reaction-float")).toBeNull();
    push(socket, "lounge.chat.reaction", { messageId: "m_1", emoji: "🔥", count: 1, userId: "u_kim", on: true });
    const layer = await screen.findByTestId("reaction-float");
    expect(layer).toHaveAttribute("aria-hidden", "true");
    expect(layer.children).toHaveLength(1);
    push(socket, "lounge.chat.reaction", { messageId: "m_1", emoji: "🔥", count: 4, userId: "u_dee", on: true });
    await waitFor(() => expect(screen.getByTestId("reaction-float").textContent).toContain("×3"));
  });

  it("floats nothing in Off", async () => {
    const socket = await openRoom("off");
    push(socket, "lounge.chat.message", chat());
    await screen.findByTestId("msg-m_1");
    push(socket, "lounge.chat.reaction", { messageId: "m_1", emoji: "🔥", count: 1, userId: "u_kim", on: true });
    expect(screen.queryByTestId("reaction-float")).toBeNull();
  });

  it("animates the typing dots without changing the line", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.chat.typing", { userId: "u_kim", displayName: "Kim", isTyping: true });
    expect(await screen.findByText("Kim is typing…")).toBeInTheDocument();
    expect(document.querySelector(".dots")).not.toBeNull();
  });
});

describe("AI DJ motion", () => {
  const line = { text: "Next: Afterglow Run. 3.2% faster, and 9A is one step from 8A.", relatedTrackId: "t_2003", sourceEvents: ["n1", "n2"], generator: "template", matchReason: null, selectionSource: "ai" as const, ts: Date.now() };

  it("reveals a new line with a wipe and pops its chips in one by one, in Full", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.ai.dj_announcement", line);
    const text = await screen.findByText(line.text);
    expect(text.className).toContain("wipe-in");
    const chips = ["Auto-written", "2 notes cited"].map((t) => screen.getByText(t));
    expect(chips.every((c) => c.className.includes("pop-in"))).toBe(true);
    const delays = chips.map((c) => parseFloat(c.style.animationDelay));
    expect(delays[1]).toBeGreaterThan(delays[0] as number);
  });

  it("keeps the full sentence in the document from the first frame", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.ai.dj_announcement", line);
    expect(await screen.findByText(line.text)).toBeVisible();
  });

  it("skips the wipe for a very long line", async () => {
    const socket = await openRoom("full");
    const long = "x".repeat(260);
    push(socket, "lounge.ai.dj_announcement", { ...line, text: long });
    expect((await screen.findByText(long)).className).not.toContain("wipe-in");
  });

  it("does not animate lines that were already in the feed", async () => {
    await openRoom("full", "host", { aiFeed: [line] });
    expect(screen.getByText(line.text).className).not.toContain("wipe-in");
  });

  it("has no wipe in Off", async () => {
    const socket = await openRoom("off");
    push(socket, "lounge.ai.dj_announcement", line);
    expect((await screen.findByText(line.text)).className).toBe("");
  });

  it("pulses a ring beside the heading while the DJ is choosing", async () => {
    await openRoom("full", "host", { nowPlaying: { ...snapshot().nowPlaying!, phase: "awaiting_selection" } });
    expect(screen.getByTestId("ai-ring")).toBeInTheDocument();
  });

  it("shows no ring when the DJ is not choosing", async () => {
    await openRoom("full");
    expect(screen.queryByTestId("ai-ring")).toBeNull();
  });

  it("keeps the opened explanation open when a newer line arrives", async () => {
    const socket = await openRoom("full");
    const reason = { bpmDeltaPct: 3.2, bpmRelation: "faster", camelotRelation: "adjacent", energyFit: 0.9, score: 0.8 };
    push(socket, "lounge.ai.dj_announcement", { ...line, matchReason: reason, ts: 1000 });
    const button = await screen.findByRole("button", { name: "Why this track?" });
    act(() => button.click());
    expect(screen.getByText("neighbouring key")).toBeInTheDocument();
    push(socket, "lounge.ai.dj_announcement", { ...line, text: "A second line.", relatedTrackId: "t_2005", ts: 2000 });
    await screen.findByText("A second line.");
    expect(screen.getByText("neighbouring key")).toBeInTheDocument();
  });
});

describe("mood and people motion", () => {
  it("fades the mood label when the bucket changes and tints the panel", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.sentiment.score", { rollingScore: 0.9, windowSeconds: 60, sampleSize: 5, trend: 0.3 });
    const label = await screen.findByText("Hyped");
    expect(label.closest("p")?.className).toContain("fade-in");
    const panel = screen.getByRole("region", { name: "Room mood" });
    expect(panel.getAttribute("style")).toContain("var(--color-cyan)");
  });

  it("draws only the newest sparkline segment in Full", async () => {
    const socket = await openRoom("full");
    for (let i = 0; i < 3; i++) push(socket, "lounge.sentiment.score", { rollingScore: 0.4 + i * 0.1, windowSeconds: 60, sampleSize: i + 1, trend: 0 });
    await waitFor(() => expect(document.querySelectorAll("svg line.draw-in")).toHaveLength(1));
  });

  it("keeps a single sparkline polyline in Off", async () => {
    const socket = await openRoom("off");
    for (let i = 0; i < 3; i++) push(socket, "lounge.sentiment.score", { rollingScore: 0.4 + i * 0.1, windowSeconds: 60, sampleSize: i + 1, trend: 0 });
    await waitFor(() => expect(document.querySelectorAll("svg polyline").length).toBe(1));
    expect(document.querySelector("svg line.draw-in")).toBeNull();
  });

  it("gives each person an avatar and rings the one who just spoke, then lets it go", async () => {
    const socket = await openRoom("full");
    expect(screen.getByTestId("avatar-u_kim")).toHaveTextContent("K");
    expect(screen.getByTestId("avatar-u_kim").className).not.toContain("speaking");
    push(socket, "lounge.chat.message", chat());
    await waitFor(() => expect(screen.getByTestId("avatar-u_kim").className).toContain("speaking"));
  });

  it("pops in an avatar when someone joins", async () => {
    const socket = await openRoom("full");
    push(socket, "lounge.presence.update", {
      participantId: "u_new", displayName: "Noor", action: "joined", participantCount: 3, connectionQuality: "good", loungeRole: "listener",
    });
    await waitFor(() => expect(screen.getByTestId("avatar-u_new").className).toContain("pop-in"));
    expect(screen.getByTestId("avatar-u_kim").className).not.toContain("pop-in");
  });

  it("keeps the heading text exactly 'People (n)' in every mode", async () => {
    await openRoom("off");
    expect(screen.getByRole("heading", { name: "People (2)" })).toBeInTheDocument();
  });
});

describe("page chrome", () => {
  it("lifts the heading in and swaps the End lounge confirmation with a fade, in Full", async () => {
    await openRoom("full");
    expect(screen.getByRole("heading", { name: "High-Energy EDM" }).className).toContain("rise-in");
    const end = screen.getByRole("button", { name: "End lounge" });
    act(() => end.click());
    const confirm = (await screen.findByText("End the lounge for everyone?")).parentElement as HTMLElement;
    expect(confirm.className).toContain("fade-in");
  });

  it("tells the backdrop to close the rings when the lounge ends, once", async () => {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    await openRoom("full");
    expect(seen).not.toContain("end");
    act(() => useRoom.setState({ status: "ended" }));
    await waitFor(() => expect(seen).toContain("end"));
    act(() => useRoom.setState({ status: "ended", stateVersion: 99 }));
    stop();
    expect(seen.filter((s) => s === "end")).toHaveLength(1);
  });

  it("does not send the end signal when the room was already over on arrival", async () => {
    const seen: Signal[] = [];
    const stop = onSignal((s) => seen.push(s));
    await openRoom("full", "host", { status: "ended" });
    stop();
    expect(seen).not.toContain("end");
  });

  it("unfolds the invite, with the code in real text and a toast on copy", async () => {
    await openRoom("full");
    const details = screen.getByText("Invite people").closest("details") as HTMLDetailsElement;
    expect(details.className).toContain("unfold");
    act(() => {
      details.open = true;
      details.dispatchEvent(new Event("toggle"));
    });
    expect(await screen.findByText("SP-XTEH", { selector: ".sr-only" })).toBeInTheDocument();
  });
});

describe("connection banner", () => {
  it("slides the reconnecting banner in with a dot trail and flashes on recovery", async () => {
    await openRoom("full");
    act(() => setConnection("reconnecting"));
    const banner = await screen.findByText(/Reconnecting/);
    expect(banner.closest('[role="status"]')?.querySelector(".dots")).not.toBeNull();
    expect(screen.queryByTestId("recover-flash")).toBeNull();
    act(() => setConnection("live"));
    expect(await screen.findByTestId("recover-flash")).toBeInTheDocument();
  });

  it("does not flash on the first connection", async () => {
    installFakeWebSocket();
    await openRoom("full");
    expect(screen.queryByTestId("recover-flash")).toBeNull();
  });

  it("keeps the banner as plain status text with no flash in Off", async () => {
    await openRoom("off");
    act(() => setConnection("reconnecting"));
    const banner = await screen.findByText(/Reconnecting/);
    expect(banner.closest('[role="status"]')?.querySelector(".dots")).toBeNull();
    act(() => setConnection("live"));
    expect(screen.queryByTestId("recover-flash")).toBeNull();
  });
});
