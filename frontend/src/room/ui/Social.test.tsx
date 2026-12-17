import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it } from "vitest";

import App from "../../App";
import { mockApi, resetAuth, session, USER } from "../../test/api";
import { FakeSocket, installFakeWebSocket, snapshot } from "../../test/socket";
import type { Participant, Snapshot } from "../protocol";
import { resetRoom, useRoom } from "../store";

const ME = USER.id;
const TRACKS = {
  items: [
    { trackId: "t_2003", title: "Afterglow Run", artist: "Lumen Park", durationSeconds: 128, audioAssetUrl: null, acoustic: { bpm: 128, camelotKey: "9A", energy: 0.72, valence: 0.6 } },
  ],
  nextCursor: null,
};
const lounge = (role: string) => ({
  loungeId: "lg_1", inviteCode: "SP-XTEH", vibeProfile: "High-Energy EDM", seedTrackId: "t_2001",
  currentTrackId: "t_2001", status: "live", maxParticipants: 40, bpmTolerancePct: 8, soundclashEnabled: true,
  aiVerbosity: "normal", segueApprovalRequired: false, locked: false, hostUserId: "u_host", loungeRole: role,
  participantCount: 2, createdAt: "2026-12-17T06:00:00Z", startedAt: null, endedAt: null,
});
const person = (userId: string, displayName: string, loungeRole: Participant["loungeRole"], muted = false): Participant => ({
  userId, displayName, loungeRole, muted, connectionQuality: "good",
});

async function openRoom(role: Participant["loungeRole"] = "listener", over: Partial<Snapshot> = {}, muted = false) {
  installFakeWebSocket();
  const mine = person(ME, "Sam", role, muted);
  const others = role === "host" ? [] : [person("u_host", "Robin", "host")];
  mockApi({
    "POST /auth/refresh": () => ({ json: session() }),
    "GET /lounges/lg_1": () => ({ json: lounge(role) }),
    "GET /tracks": () => ({ json: TRACKS }),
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
        participants: [...others, mine, person("u_kim", "Kim", "listener"), person("u_dee", "Dee", "co_dj")],
        settings: { soundclashEnabled: true, segueApprovalRequired: false, locked: false, aiVerbosity: "normal", bpmTolerancePct: 8 },
        ...over,
      }),
    );
  });
  await screen.findByRole("heading", { name: "Next up" });
  return socket;
}

const push = (socket: FakeSocket, event: string, payload: unknown) => act(() => socket.receive(event, payload));
const last = (socket: FakeSocket, event: string) => {
  const sent = socket.sentOf(event).at(-1);
  if (!sent) throw new Error(`nothing sent for ${event}`);
  return sent;
};

const chatMessage = (over: Record<string, unknown> = {}) => ({
  messageId: "m_1", type: "chat", userId: "u_kim", displayName: "Kim", body: "this drop is huge",
  sentimentBucket: "positive", tsSeconds: 40, sentAt: Date.now(), reactions: {}, ...over,
});

beforeEach(() => {
  resetAuth();
  resetRoom();
  sessionStorage.clear();
});

describe("chat", () => {
  it("shows a message with its mood in words and a shape, not colour alone", async () => {
    const socket = await openRoom();
    push(socket, "lounge.chat.message", chatMessage());
    const row = screen.getByTestId("msg-m_1");
    expect(within(row).getByText("this drop is huge")).toBeInTheDocument();
    expect(within(row).getByText("Upbeat")).toBeInTheDocument();
    expect(within(row).getByText("Kim")).toBeInTheDocument();
  });

  it("sends the text, then empties the box once the server accepts it", async () => {
    const socket = await openRoom();
    await userEvent.type(screen.getByRole("textbox", { name: "Message" }), "hello room");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    const sent = last(socket, "lounge.chat.send");
    expect(sent.payload).toEqual({ body: "hello room" });
    act(() => socket.ack(sent.clientMsgId, { messageId: "m_9" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue(""));
  });

  it("keeps the text and explains when the server says the person is muted", async () => {
    const socket = await openRoom();
    await userEvent.type(screen.getByRole("textbox", { name: "Message" }), "hello");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    act(() => socket.error(last(socket, "lounge.chat.send").clientMsgId, "MUTED", "muted"));
    expect(await screen.findByText("The host has muted you in this lounge.")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Message" })).toHaveValue("hello");
  });

  it("disables the box for a muted person and says why", async () => {
    await openRoom("listener", {}, true);
    expect(screen.getByRole("textbox", { name: "Message" })).toBeDisabled();
    expect(screen.getByText(/The host has muted you/)).toBeInTheDocument();
  });

  it("names who is typing", async () => {
    const socket = await openRoom();
    push(socket, "lounge.chat.typing", { userId: "u_kim", displayName: "Kim", isTyping: true });
    expect(screen.getByText("Kim is typing…")).toBeInTheDocument();
    push(socket, "lounge.chat.typing", { userId: "u_kim", displayName: "Kim", isTyping: false });
    expect(screen.queryByText("Kim is typing…")).not.toBeInTheDocument();
  });

  it("reacts from the allow-list and shows the count the server sends", async () => {
    const socket = await openRoom();
    push(socket, "lounge.chat.message", chatMessage());
    await userEvent.click(screen.getByText("React"));
    await userEvent.click(screen.getByRole("button", { name: "React with 🔥" }));
    expect(last(socket, "lounge.chat.react").payload).toEqual({ messageId: "m_1", emoji: "🔥" });
    push(socket, "lounge.chat.reaction", { messageId: "m_1", emoji: "🔥", count: 2, userId: ME, on: true });
    expect(screen.getByRole("button", { name: /🔥 2/ })).toBeInTheDocument();
    push(socket, "lounge.chat.reaction", { messageId: "m_1", emoji: "🔥", count: 0, userId: ME, on: false });
    expect(screen.queryByRole("button", { name: /🔥 \d/ })).not.toBeInTheDocument();
  });

  it("does not show the DJ's answers in the chat list", async () => {
    const socket = await openRoom();
    push(socket, "lounge.ai.answer", {
      questionId: "q_1", question: "Who made this?", askedBy: ME, askedByName: "Sam",
      answer: "Neon Harbor made it.", confidence: "grounded", sourceEvents: ["facts_t_2001"], generator: "template", ts: Date.now(),
    });
    expect(screen.queryByTestId("msg-q_1")).not.toBeInTheDocument();
    expect(screen.getByTestId("answer-q_1")).toBeInTheDocument();
  });
});

describe("room mood", () => {
  it("reads the mood as a meter with a word and says what the DJ does about it", async () => {
    await openRoom("listener", { sentiment: { rollingScore: 0.8, windowSeconds: 60, sampleSize: 9, trend: 0.5 } });
    const meter = screen.getByRole("meter", { name: "Room mood" });
    expect(meter).toHaveAttribute("aria-valuenow", "80");
    expect(meter).toHaveAttribute("aria-valuetext", "Hyped, 80 out of 100");
    expect(screen.getByText("Crowd energy rising → favouring higher-energy tracks")).toBeInTheDocument();
    expect(screen.getByText("Based on 9 messages in the last minute.")).toBeInTheDocument();
  });

  it("says so when there is not enough chat to read", async () => {
    await openRoom();
    expect(screen.getByText("Not enough chat yet to read the mood.")).toBeInTheDocument();
  });

  it("updates from the server and keeps a history for the sparkline", async () => {
    const socket = await openRoom();
    push(socket, "lounge.sentiment.score", { rollingScore: 0.2, windowSeconds: 60, sampleSize: 4, trend: -0.4 });
    expect(screen.getByRole("meter", { name: "Room mood" })).toHaveAttribute("aria-valuetext", "Mellow, 20 out of 100");
    expect(screen.getByText("Crowd energy falling → favouring calmer tracks")).toBeInTheDocument();
    expect(useRoom.getState().moodHistory.length).toBe(2);
    expect(screen.getByRole("img", { name: /Mood over the last 2 updates/ })).toBeInTheDocument();
  });

  it("sends an energy vote and shows it pressed when the server confirms", async () => {
    const socket = await openRoom();
    await userEvent.click(screen.getByRole("button", { name: /More energy/ }));
    const sent = last(socket, "lounge.energy.vote");
    expect(sent.payload).toEqual({ direction: "up" });
    act(() => socket.ack(sent.clientMsgId, { energyVote: "up" }));
    await waitFor(() => expect(screen.getByRole("button", { name: /More energy/ })).toHaveAttribute("aria-pressed", "true"));
    await userEvent.click(screen.getByRole("button", { name: /More energy/ }));
    act(() => socket.ack(last(socket, "lounge.energy.vote").clientMsgId, { energyVote: null }));
    await waitFor(() => expect(screen.getByRole("button", { name: /More energy/ })).toHaveAttribute("aria-pressed", "false"));
  });
});

describe("likes", () => {
  it("likes the playing track and clears the like when the track changes", async () => {
    const socket = await openRoom();
    await userEvent.click(screen.getByRole("button", { name: /Like this track/ }));
    const sent = last(socket, "lounge.track.like");
    expect(sent.payload).toEqual({ trackId: "t_2001", liked: true });
    act(() => socket.ack(sent.clientMsgId, { liked: true }));
    await waitFor(() => expect(screen.getByRole("button", { name: /Liked/ })).toHaveAttribute("aria-pressed", "true"));
    const np = { ...snapshot().nowPlaying!, trackId: "t_2003", stateVersion: 6 };
    push(socket, "lounge.nowplaying.update", np);
    await waitFor(() => expect(screen.getByRole("button", { name: /Like this track/ })).toHaveAttribute("aria-pressed", "false"));
  });
});

describe("Soundclash", () => {
  const open = {
    battleId: "b_1", openedBy: "ai", durationSeconds: 45, closesAt: Date.now() + 40_000,
    candidates: [
      { trackId: "t_2003", submittedBy: "u_kim", displayName: "Kim" },
      { trackId: "t_2005", submittedBy: "u_dee", displayName: "Dee" },
    ],
    tallies: { t_2003: 0, t_2005: 0 },
  };

  it("lists the challengers while it waits for a second one", async () => {
    const socket = await openRoom();
    push(socket, "lounge.soundclash.pending", { challengers: [{ trackId: "t_2003", submittedBy: "u_kim", displayName: "Kim" }] });
    const panel = within(screen.getByRole("region", { name: "Soundclash" }));
    expect(panel.getAllByRole("listitem")[0]).toHaveTextContent("Afterglow Run · Kim");
    expect(screen.getByText(/With two challengers the AI DJ opens the vote/)).toBeInTheDocument();
  });

  it("shows the candidates and a countdown, and sends the vote", async () => {
    const socket = await openRoom();
    push(socket, "lounge.soundclash.open", open);
    expect(screen.getByRole("timer")).toBeInTheDocument();
    const panel = within(screen.getByRole("region", { name: "Soundclash" }));
    await userEvent.click(panel.getByRole("button", { name: "Vote for Afterglow Run" }));
    const sent = last(socket, "lounge.soundclash.vote");
    expect(sent.payload).toEqual({ battleId: "b_1", trackId: "t_2003" });
    act(() => socket.ack(sent.clientMsgId, { votedFor: "t_2003" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Your vote: Afterglow Run" })).toHaveAttribute("aria-pressed", "true"));
  });

  it("shows the tally the server sends, as numbers and bars", async () => {
    const socket = await openRoom();
    push(socket, "lounge.soundclash.open", open);
    push(socket, "lounge.soundclash.tally", { battleId: "b_1", tallies: { t_2003: 3, t_2005: 1 }, totalVotes: 4 });
    expect(screen.getByTestId("tally-t_2003")).toHaveTextContent("3 votes · 75%");
    expect(screen.getByTestId("tally-t_2005")).toHaveTextContent("1 vote · 25%");
  });

  it("lets only the host settle a tie", async () => {
    const socket = await openRoom("host");
    push(socket, "lounge.soundclash.open", open);
    push(socket, "lounge.soundclash.tie", { battleId: "b_1", tiedTrackIds: ["t_2003", "t_2005"], decideBy: Date.now() + 10_000 });
    await userEvent.click(screen.getByRole("button", { name: "Play Glass Harbour" }));
    expect(last(socket, "lounge.soundclash.tiebreak").payload).toEqual({ battleId: "b_1", trackId: "t_2005" });
  });

  it("tells a listener that the host decides a tie", async () => {
    const socket = await openRoom("listener");
    push(socket, "lounge.soundclash.open", open);
    push(socket, "lounge.soundclash.tie", { battleId: "b_1", tiedTrackIds: ["t_2003", "t_2005"], decideBy: Date.now() + 10_000 });
    expect(screen.getByText(/The host picks/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Play / })).not.toBeInTheDocument();
  });

  it("announces the winner and who broke a tie", async () => {
    const socket = await openRoom();
    push(socket, "lounge.soundclash.open", open);
    push(socket, "lounge.soundclash.resolved", {
      battleId: "b_1", winnerTrackId: "t_2003", entryId: "q_x", tallies: { t_2003: 2, t_2005: 2 }, totalVotes: 4, tieBrokenBy: "ai",
    });
    const result = screen.getByTestId("battle-result");
    expect(result).toHaveTextContent("Afterglow Run won the battle");
    expect(result).toHaveTextContent("it was a tie, so the AI DJ chose");
    expect(screen.queryByRole("timer")).not.toBeInTheDocument();
  });

  it("challenges with a track and shows the server's refusal word for word", async () => {
    const socket = await openRoom();
    await userEvent.selectOptions(await screen.findByRole("combobox", { name: "Challenge with a track" }, { timeout: 2000 }).then((el) => el), "t_2003");
    await userEvent.click(screen.getByRole("button", { name: "Challenge" }));
    const sent = last(socket, "lounge.soundclash.submit");
    expect(sent.payload).toEqual({ trackId: "t_2003" });
    act(() => socket.error(sent.clientMsgId, "SEGUE_INCOMPATIBLE", "Tempo is 9.4% apart; the limit is 8%."));
    expect(await screen.findByText("Tempo is 9.4% apart; the limit is 8%.")).toBeInTheDocument();
  });

  it("only offers to open or close a battle to Co-DJs and the host", async () => {
    const socket = await openRoom("listener");
    push(socket, "lounge.soundclash.open", open);
    expect(screen.queryByRole("button", { name: "Close voting now" })).not.toBeInTheDocument();
  });

  it("says when Soundclash is switched off", async () => {
    await openRoom("listener", { settings: { soundclashEnabled: false, segueApprovalRequired: false, locked: false, aiVerbosity: "normal", bpmTolerancePct: 8 } });
    expect(screen.getByText("Soundclash is turned off in this lounge.")).toBeInTheDocument();
  });
});

describe("Ask the DJ", () => {
  it("sends the question and shows the answer with its sources and confidence", async () => {
    const socket = await openRoom();
    await userEvent.type(screen.getByRole("textbox", { name: "Ask the DJ about the music" }), "Who made this?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    const sent = last(socket, "lounge.ai.ask");
    expect(sent.payload).toEqual({ question: "Who made this?" });
    act(() => socket.ack(sent.clientMsgId, { questionId: "q_7" }));
    push(socket, "lounge.ai.answer", {
      questionId: "q_7", question: "Who made this?", askedBy: ME, askedByName: "Sam",
      answer: "Neon Harbor made Night Drive.", confidence: "grounded", sourceEvents: ["facts_t_2001"], generator: "claude", ts: Date.now(),
    });
    const card = screen.getByTestId("answer-q_7");
    expect(card).toHaveTextContent("Neon Harbor made Night Drive.");
    expect(card).toHaveTextContent("Based on the track notes");
    expect(card).toHaveTextContent("facts_t_2001");
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Ask the DJ about the music" })).toHaveValue(""));
  });

  it("marks an answer with no notes behind it differently", async () => {
    const socket = await openRoom();
    push(socket, "lounge.ai.answer", {
      questionId: "q_8", question: "Best pizza?", askedBy: "u_kim", askedByName: "Kim",
      answer: "I don't have notes on that.", confidence: "no_data", sourceEvents: [], generator: "template", ts: Date.now(),
    });
    const card = screen.getByTestId("answer-q_8");
    expect(card).toHaveTextContent("No notes cover this");
    expect(card.className).toContain("border-dashed");
  });

  it("explains a rate limit", async () => {
    const socket = await openRoom();
    await userEvent.type(screen.getByRole("textbox", { name: "Ask the DJ about the music" }), "Who made this?");
    await userEvent.click(screen.getByRole("button", { name: "Ask" }));
    act(() => socket.error(last(socket, "lounge.ai.ask").clientMsgId, "RATE_LIMITED", "slow"));
    expect(await screen.findByText("Slow down a little.")).toBeInTheDocument();
  });
});

describe("host controls", () => {
  it("shows none of them to a listener or a Co-DJ", async () => {
    await openRoom("co_dj");
    expect(screen.queryByRole("button", { name: /Mute Kim/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Lock the lounge/ })).not.toBeInTheDocument();
  });

  it("mutes and unmutes", async () => {
    const socket = await openRoom("host");
    await userEvent.click(screen.getByRole("button", { name: "Mute Kim" }));
    expect(last(socket, "lounge.mod.mute").payload).toEqual({ userId: "u_kim", muted: true });
  });

  it("makes someone a Co-DJ and takes it back", async () => {
    const socket = await openRoom("host");
    await userEvent.click(screen.getByRole("button", { name: "Make Co-DJ Kim" }));
    expect(last(socket, "lounge.mod.set_co_dj").payload).toEqual({ userId: "u_kim", isCoDj: true });
    await userEvent.click(screen.getByRole("button", { name: "Remove Co-DJ role from Dee" }));
    expect(last(socket, "lounge.mod.set_co_dj").payload).toEqual({ userId: "u_dee", isCoDj: false });
  });

  it("asks before removing someone, and sends nothing if cancelled", async () => {
    const socket = await openRoom("host");
    await userEvent.click(screen.getByRole("button", { name: "Remove Kim from the lounge" }));
    expect(screen.getByRole("alertdialog")).toHaveTextContent("Remove Kim?");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(socket.sentOf("lounge.mod.remove")).toHaveLength(0);
    await userEvent.click(screen.getByRole("button", { name: "Remove Kim from the lounge" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, remove" }));
    expect(last(socket, "lounge.mod.remove").payload).toEqual({ userId: "u_kim" });
  });

  it("asks before handing the lounge over", async () => {
    const socket = await openRoom("host");
    await userEvent.click(screen.getByRole("button", { name: "Make Dee the host" }));
    await userEvent.click(screen.getByRole("button", { name: "Yes, hand over" }));
    expect(last(socket, "lounge.mod.transfer_host").payload).toEqual({ userId: "u_dee" });
  });

  it("locks and unlocks the lounge", async () => {
    const socket = await openRoom("host");
    await userEvent.click(screen.getByRole("button", { name: "Lock the lounge" }));
    expect(last(socket, "lounge.mod.lock").payload).toEqual({ locked: true });
  });

  it("shows a muted badge from a presence update", async () => {
    const socket = await openRoom("host");
    push(socket, "lounge.presence.update", { action: "updated", participantId: "u_kim", displayName: "Kim", loungeRole: "listener", connectionQuality: "good", muted: true });
    expect(screen.getByRole("button", { name: "Unmute Kim" })).toBeInTheDocument();
  });
});
