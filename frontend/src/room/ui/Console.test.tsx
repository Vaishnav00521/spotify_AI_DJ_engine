import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../../App";
import type { Snapshot } from "../protocol";
import { apiError, mockApi, resetAuth, session, USER } from "../../test/api";
import { FakeSocket, installFakeWebSocket, snapshot } from "../../test/socket";
import { resetRoom } from "../store";

const ME = USER.id;
const TRACKS = {
  items: [
    { trackId: "t_2003", title: "Afterglow Run", artist: "Lumen Park", durationSeconds: 128, audioAssetUrl: null, acoustic: { bpm: 128, camelotKey: "9A", energy: 0.72, valence: 0.6 } },
  ],
  nextCursor: null,
};
const lounge = (role: string, status = "live") => ({
  loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
  currentTrackId: "t_2001", status, maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: false,
  aiVerbosity: "normal", segueApprovalRequired: false, locked: false, hostUserId: "u_host", loungeRole: role,
  participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
});

function people(role: string): Snapshot["participants"] {
  return [
    { userId: "u_host", displayName: "Robin", loungeRole: "host", muted: false, connectionQuality: "good" },
    { userId: ME, displayName: "Sam", loungeRole: role as Snapshot["participants"][number]["loungeRole"], muted: false, connectionQuality: "good" },
  ];
}

async function openRoom(role = "listener", over: Partial<Snapshot> = {}, routes: Parameters<typeof mockApi>[0] = {}) {
  installFakeWebSocket();
  const api = mockApi({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /lounges/lg_1": () => ({ json: lounge(role) }),
    "GET /tracks": () => ({ json: TRACKS }),
    ...routes,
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
    socket.receive("lounge.state.snapshot", snapshot({ participants: people(role), ...over }));
  });
  await screen.findByRole("heading", { name: "Next up" });
  return { socket, api };
}

const push = (socket: FakeSocket, event: string, payload: unknown) => act(() => socket.receive(event, payload));

beforeEach(() => {
  resetAuth();
  resetRoom();
  sessionStorage.clear();
});

describe("the lounge console", () => {
  it("connects with the token as a subprotocol and shows what the server sent", async () => {
    const { socket } = await openRoom();
    expect(socket.protocols).toEqual(["bearer", "access-token-1"]);
    expect(screen.getByText("Night Drive")).toBeInTheDocument();
    expect(screen.getByText("Key 8A")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Track progress" })).toBeInTheDocument();
    expect(within(screen.getByRole("region", { name: /^People/ })).getByText("Robin")).toBeInTheDocument();
  });

  it("lists Next Up in the server's order, even when a lower row has more votes", async () => {
    await openRoom();
    const items = screen.getAllByRole("listitem").filter((li) => li.textContent?.match(/Glass Harbour|Afterglow Run/));
    expect(items[0]).toHaveTextContent("Glass Harbour");
    expect(items[1]).toHaveTextContent("Afterglow Run");
  });

  it("re-orders when the server says so, and not before", async () => {
    const { socket } = await openRoom();
    const q = snapshot().queue;
    push(socket, "lounge.queue.update", { queue: [q[1], q[0]], nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: 6 });
    const items = screen.getAllByRole("listitem").filter((li) => li.textContent?.match(/Glass Harbour|Afterglow Run/));
    expect(items[0]).toHaveTextContent("Afterglow Run");
  });

  it("marks each row Fits or Clash in words", async () => {
    const q = snapshot().queue.map((e, i) => ({ ...e, compatible: i === 0 }));
    await openRoom("listener", { queue: q });
    expect(screen.getByText("Fits")).toBeInTheDocument();
    expect(screen.getByText("Clash")).toBeInTheDocument();
  });

  describe("voting", () => {
    it("shows the vote at once and keeps it when the server confirms", async () => {
      const { socket } = await openRoom();
      const button = screen.getByRole("button", { name: "Vote for Glass Harbour" });
      await userEvent.click(button);
      expect(screen.getByTestId("votes-q_b")).toHaveTextContent("2");
      expect(screen.getByRole("button", { name: "Remove your vote for Glass Harbour" })).toHaveAttribute("aria-pressed", "true");
      const sent = socket.sentOf("lounge.queue.vote");
      expect(sent[0]?.payload).toEqual({ entryId: "q_b" });
      act(() => socket.ack(sent[0]?.clientMsgId ?? null, { voted: true }));
      expect(screen.getByTestId("votes-q_b")).toHaveTextContent("2");
    });

    it("puts the button back and says so when the server refuses", async () => {
      const { socket } = await openRoom();
      await userEvent.click(screen.getByRole("button", { name: "Vote for Glass Harbour" }));
      act(() => socket.error(socket.sentOf("lounge.queue.vote")[0]?.clientMsgId ?? null, "RATE_LIMITED", "Too many votes"));
      expect(await screen.findByRole("alert")).toHaveTextContent("Slow down a little.");
      expect(screen.getByTestId("votes-q_b")).toHaveTextContent("1");
      expect(screen.getByRole("button", { name: "Vote for Glass Harbour" })).toHaveAttribute("aria-pressed", "false");
    });

    it("is disabled while reconnecting, and the queue stays visible", async () => {
      const { socket } = await openRoom();
      act(() => socket.serverClose(1006));
      expect(await screen.findByText(/Reconnecting/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Vote for Glass Harbour" })).toBeDisabled();
      expect(screen.getByText("Glass Harbour")).toBeInTheDocument();
    });
  });

  describe("who sees which controls", () => {
    it("a listener sees no add, play next or remove", async () => {
      await openRoom("listener");
      expect(screen.queryByRole("button", { name: /Play .* next/ })).toBeNull();
      expect(screen.queryByRole("button", { name: /^Remove / })).toBeNull();
      expect(screen.queryByText("Add a track")).toBeNull();
      expect(screen.queryByRole("button", { name: "End lounge" })).toBeNull();
    });

    it("a co-DJ can add, promote and remove, but not end the lounge", async () => {
      const { socket } = await openRoom("co_dj");
      await userEvent.click(screen.getByRole("button", { name: "Play Afterglow Run next" }));
      expect(socket.sentOf("lounge.queue.promote")[0]?.payload).toEqual({ entryId: "q_a" });
      await userEvent.click(screen.getByRole("button", { name: "Remove Glass Harbour" }));
      expect(socket.sentOf("lounge.queue.remove")[0]?.payload).toEqual({ entryId: "q_b" });
      const picker = await screen.findByLabelText("Add a track");
      await waitFor(() => expect(picker).toBeEnabled());
      await userEvent.selectOptions(picker, "t_2003");
      await userEvent.click(screen.getByRole("button", { name: "Add" }));
      expect(socket.sentOf("lounge.queue.add")[0]?.payload).toEqual({ trackId: "t_2003" });
      expect(screen.queryByRole("button", { name: "End lounge" })).toBeNull();
    });

    it("the host can end the lounge, after confirming", async () => {
      const { api } = await openRoom("host", {}, { "POST /lounges/lg_1/end": () => ({ json: { status: "ended" } }) });
      await userEvent.click(screen.getByRole("button", { name: "End lounge" }));
      expect(api.count("POST /lounges/lg_1/end")).toBe(0);
      await userEvent.click(screen.getByRole("button", { name: "Yes, end it" }));
      await waitFor(() => expect(api.count("POST /lounges/lg_1/end")).toBe(1));
    });

    it("shows the server's reason when a queue change is refused", async () => {
      const { socket } = await openRoom("co_dj");
      await userEvent.click(screen.getByRole("button", { name: "Remove Glass Harbour" }));
      act(() => socket.error(socket.sentOf("lounge.queue.remove")[0]?.clientMsgId ?? null, "ROOM_FROZEN", "x"));
      expect(await screen.findByRole("alert")).toHaveTextContent("The host is away, so queue changes are paused.");
    });
  });

  describe("starting", () => {
    it("the host starts a lounge that has no music yet; others are told to wait", async () => {
      const { api } = await openRoom("host", { nowPlaying: null, queue: [], status: "scheduled" }, { "POST /lounges/lg_1/start": () => ({ json: { status: "live" } }) });
      expect(screen.getByText("The queue is empty. Add a track below.")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: "Start the lounge" }));
      await waitFor(() => expect(api.count("POST /lounges/lg_1/start")).toBe(1));
    });

    it("a listener sees a waiting message and no start button", async () => {
      await openRoom("listener", { nowPlaying: null, queue: [], status: "scheduled" });
      expect(screen.queryByRole("button", { name: "Start the lounge" })).toBeNull();
      expect(screen.getByText("The host will start the music.")).toBeInTheDocument();
    });

    it("shows a REST refusal beside the controls", async () => {
      await openRoom("host", { nowPlaying: null, queue: [], status: "scheduled" }, { "POST /lounges/lg_1/start": () => apiError(409, "INVALID_STATE", "The lounge has already ended.") });
      await userEvent.click(screen.getByRole("button", { name: "Start the lounge" }));
      expect(await screen.findByText("The lounge has already ended.")).toBeInTheDocument();
    });
  });

  describe("now playing", () => {
    it("says Mixing out in the outro and shows the amber state in words", async () => {
      const np = { ...snapshot().nowPlaying!, phase: "outro" as const, startedAt: Date.now() - 200_000 };
      await openRoom("listener", { nowPlaying: np });
      expect(screen.getByText("Mixing out")).toBeInTheDocument();
    });

    it("says it is waiting for a pick when nothing valid fits", async () => {
      const np = { ...snapshot().nowPlaying!, phase: "awaiting_selection" as const, startedAt: Date.now() - 214_000 };
      const { socket } = await openRoom("co_dj", { nowPlaying: np });
      expect(screen.getByText("Waiting for a pick")).toBeInTheDocument();
      push(socket, "lounge.system.message", { code: "NO_VALID_SEGUE", text: "x" });
      expect(screen.getByText("No track fits next. Pick one to keep the music going.")).toBeInTheDocument();
    });

    it("tells a listener that someone else must pick", async () => {
      const { socket } = await openRoom("listener");
      push(socket, "lounge.system.message", { code: "NO_VALID_SEGUE", text: "x" });
      expect(screen.getByText(/Waiting for a Co-DJ or the host to pick/)).toBeInTheDocument();
    });

    it("offers Join audio until the person starts it, then plays", async () => {
      await openRoom();
      const join = screen.getByRole("button", { name: "Join audio" });
      await userEvent.click(join);
      expect(HTMLMediaElement.prototype.play).toHaveBeenCalled();
      await waitFor(() => expect(screen.queryByRole("button", { name: "Join audio" })).toBeNull());
    });

    it("says so when a track has no audio file", async () => {
      const tracks = { ...snapshot().tracks, t_2001: { ...snapshot().tracks.t_2001!, audioUrl: null } };
      await openRoom("listener", { tracks });
      expect(screen.getByText(/no audio file/)).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Join audio" })).toBeNull();
    });
  });

  describe("the AI DJ", () => {
    const line = { text: "Smooth step up into Afterglow Run.", relatedTrackId: "t_2003", sourceEvents: ["evt_5561"], generator: "claude", selectionSource: "ai", ts: 1,
      matchReason: { bpmDeltaPct: 3.2, camelotRelation: "adjacent", energyFit: 0.81, bpmRelation: "same tempo", score: 0.82 } };

    it("announces new lines and explains the choice on request", async () => {
      const { socket } = await openRoom();
      expect(screen.getByText(/will introduce each next track/)).toBeInTheDocument();
      push(socket, "lounge.ai.dj_announcement", line);
      expect(screen.getByText("Smooth step up into Afterglow Run.")).toBeInTheDocument();
      expect(screen.getByText("1 note cited")).toBeInTheDocument();
      expect(screen.queryByText("Auto-written")).toBeNull();
      await userEvent.click(screen.getByRole("button", { name: "Why this track?" }));
      expect(screen.getByText("3.2% apart (same tempo)")).toBeInTheDocument();
      expect(screen.getByText("neighbouring key")).toBeInTheDocument();
    });

    it("labels template lines as auto-written and host picks as such", async () => {
      const { socket } = await openRoom();
      push(socket, "lounge.ai.dj_announcement", { ...line, generator: "template", sourceEvents: [], selectionSource: "host_override" });
      expect(screen.getByText("Auto-written")).toBeInTheDocument();
      expect(screen.getByText(/Picked by a host/)).toBeInTheDocument();
    });

    it("quiet mode explains the silence", async () => {
      await openRoom("listener", { settings: { ...snapshot().settings, aiVerbosity: "quiet" } });
      expect(screen.getByText(/quiet mode/)).toBeInTheDocument();
    });

    it("announcements sit in a polite live region", async () => {
      await openRoom();
      expect(document.querySelector('[aria-live="polite"]')).not.toBeNull();
    });
  });

  describe("segue approval", () => {
    const pending = { selectedTrackId: "t_2003", selectionSource: "ai", matchReason: null, transitionScript: "Up next: Afterglow Run.", generator: "template", approved: false, needsApproval: true, autoApprovesAt: Date.now() + 30_000 };

    it("a co-DJ approves or asks for another", async () => {
      const { socket } = await openRoom("co_dj");
      push(socket, "lounge.segue.pending", pending);
      const box = within(screen.getByTestId("pending-segue"));
      expect(box.getByRole("link", { name: "Afterglow Run (opens in a new tab)" })).toHaveAttribute("href", "/tracks/t_2003");
      expect(box.getByText(/- Lumen Park/)).toBeInTheDocument();
      await userEvent.click(box.getByRole("button", { name: "Approve" }));
      expect(socket.sentOf("lounge.segue.approve")[0]?.payload).toEqual({ selectedTrackId: "t_2003" });
      await userEvent.click(box.getByRole("button", { name: "Choose another" }));
      expect(socket.sentOf("lounge.segue.reject")[0]?.payload).toEqual({ selectedTrackId: "t_2003" });
    });

    it("a listener sees it is waiting, with no buttons", async () => {
      const { socket } = await openRoom("listener");
      push(socket, "lounge.segue.pending", pending);
      const box = within(screen.getByTestId("pending-segue"));
      expect(box.getByText(/Waiting for a Co-DJ or the host to approve/)).toBeInTheDocument();
      expect(box.queryByRole("button")).toBeNull();
    });

    it("explains a stale approval", async () => {
      const { socket } = await openRoom("co_dj");
      push(socket, "lounge.segue.pending", pending);
      await userEvent.click(screen.getByRole("button", { name: "Approve" }));
      act(() => socket.error(socket.sentOf("lounge.segue.approve")[0]?.clientMsgId ?? null, "STALE", "x"));
      expect(await screen.findByText("The choice changed. Look at the new one.")).toBeInTheDocument();
    });

    it("disappears once the next track starts", async () => {
      const { socket } = await openRoom("co_dj");
      push(socket, "lounge.segue.pending", pending);
      const next = { ...snapshot().nowPlaying!, trackId: "t_2003", startedAt: Date.now(), stateVersion: 6 };
      push(socket, "lounge.queue.update", { queue: [], nowPlaying: next, reason: "segue", stateVersion: 6 });
      expect(screen.queryByTestId("pending-segue")).toBeNull();
    });
  });

  describe("host away", () => {
    it("counts down the grace period and pauses queue changes", async () => {
      const { socket } = await openRoom("co_dj");
      push(socket, "lounge.host.status", { state: "host_disconnected", hostId: "u_host", graceEndsAt: Date.now() + 22_000 });
      expect(screen.getByText(/The host disconnected.* takes over in 2[123] s/)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Remove Glass Harbour" })).toBeDisabled();
      expect(screen.getByRole("button", { name: "Vote for Glass Harbour" })).toBeEnabled();
    });

    it("says the queue is paused when no one can take over, and clears when the host is back", async () => {
      const { socket } = await openRoom("listener");
      push(socket, "lounge.host.status", { state: "frozen", hostId: "u_host" });
      expect(screen.getByText(/Queue paused until the host returns/)).toBeInTheDocument();
      push(socket, "lounge.host.status", { state: "connected", hostId: "u_host" });
      expect(screen.queryByText(/Queue paused/)).toBeNull();
    });
  });

  describe("people", () => {
    it("shows who is here, with roles and connection in words, and follows joins and leaves", async () => {
      const { socket } = await openRoom();
      const people = within(screen.getByRole("heading", { name: /People/ }).closest("section")!);
      expect(people.getByText("Host")).toBeInTheDocument();
      expect(people.getAllByRole("img", { name: "Good connection" })).toHaveLength(2);
      push(socket, "lounge.presence.update", { participantId: "u_kai", displayName: "Kai", action: "joined", participantCount: 3, connectionQuality: "poor", loungeRole: "listener" });
      expect(people.getByText("Kai")).toBeInTheDocument();
      expect(people.getByRole("img", { name: "Poor connection" })).toBeInTheDocument();
      push(socket, "lounge.presence.update", { participantId: "u_kai", displayName: "Kai", action: "left", participantCount: 2, connectionQuality: "poor", loungeRole: "listener" });
      expect(people.queryByText("Kai")).toBeNull();
    });
  });

  describe("ending", () => {
    it("shows a full-page style message with a way out when the lounge ends", async () => {
      const { socket } = await openRoom();
      act(() => socket.serverClose(4410));
      const alert = await screen.findByRole("alert");
      expect(alert).toHaveTextContent("This lounge has ended.");
      expect(within(alert).getByRole("link", { name: "Back to the dashboard" })).toHaveAttribute("href", "/");
    });

    it("a role change by promotion shows the new controls without a reload", async () => {
      const { socket } = await openRoom("listener");
      expect(screen.queryByRole("button", { name: "Remove Glass Harbour" })).toBeNull();
      push(socket, "lounge.presence.update", { participantId: ME, displayName: "Sam", action: "role", participantCount: 2, connectionQuality: "good", loungeRole: "host" });
      expect(await screen.findByRole("button", { name: "Remove Glass Harbour" })).toBeInTheDocument();
    });
  });
});
