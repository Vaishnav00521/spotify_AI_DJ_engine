import { beforeEach, describe, expect, it } from "vitest";

import { snapshot } from "../test/socket";
import { parseServerMessage, type ChatMessage, type ServerMessage } from "./protocol";
import {
  applyMessage,
  dismissBattleResult,
  resetRoom,
  setMyClashVote,
  setMyEnergyVote,
  setMyLike,
  useRoom,
} from "./store";

const frame = (event: string, payload: unknown) => JSON.stringify({ event, payload });
const apply = (m: ServerMessage, at = 1_000_000) => applyMessage(m, at);
const load = (over = {}) => apply({ event: "lounge.state.snapshot", payload: snapshot(over) });
const chat = (id: string, over: Partial<ChatMessage> = {}): ServerMessage => ({
  event: "lounge.chat.message",
  payload: { messageId: id, type: "chat", userId: "u_kim", displayName: "Kim", body: `msg ${id}`, sentimentBucket: "neutral", tsSeconds: 1, sentAt: 1, ...over },
});

beforeEach(() => resetRoom());

describe("parsing the Phase 3 events", () => {
  it.each([
    ["lounge.chat.message", { messageId: "m", body: "hi", type: "chat" }],
    ["lounge.chat.typing", { userId: "u", displayName: "K", isTyping: true }],
    ["lounge.chat.reaction", { messageId: "m", emoji: "🔥", count: 1, userId: "u", on: true }],
    ["lounge.sentiment.score", { rollingScore: 0.5, windowSeconds: 60, sampleSize: 0, trend: 0 }],
    ["lounge.soundclash.pending", { challengers: [] }],
    ["lounge.soundclash.open", { battleId: "b", openedBy: "ai", durationSeconds: 45, closesAt: 1, candidates: [], tallies: {} }],
    ["lounge.soundclash.tally", { battleId: "b", tallies: {}, totalVotes: 0 }],
    ["lounge.soundclash.tie", { battleId: "b", tiedTrackIds: [], decideBy: 1 }],
    ["lounge.soundclash.resolved", { battleId: "b", winnerTrackId: "t_1", entryId: "q", tallies: {}, totalVotes: 0, tieBrokenBy: null }],
    ["lounge.ai.answer", { questionId: "q", question: "?", answer: "a", confidence: "grounded", sourceEvents: [] }],
  ])("accepts %s", (event, payload) => {
    expect(parseServerMessage(frame(event, payload))?.event).toBe(event);
  });

  it.each([
    ["lounge.chat.message", { messageId: 5, body: "hi" }],
    ["lounge.chat.typing", { userId: "u", isTyping: "yes" }],
    ["lounge.chat.reaction", { messageId: "m", emoji: "🔥" }],
    ["lounge.sentiment.score", { rollingScore: "high", trend: 0 }],
    ["lounge.soundclash.pending", { challengers: "none" }],
    ["lounge.soundclash.open", { battleId: "b", candidates: [] }],
    ["lounge.soundclash.tally", { battleId: "b", tallies: [1] }],
    ["lounge.soundclash.tie", { battleId: "b" }],
    ["lounge.soundclash.resolved", { battleId: "b" }],
    ["lounge.ai.answer", { questionId: "q" }],
  ])("drops a malformed %s", (event, payload) => {
    expect(parseServerMessage(frame(event, payload))).toBeNull();
  });
});

describe("chat in the store", () => {
  it("takes the history from the snapshot and appends new messages in order", () => {
    load({ chat: [{ messageId: "old", type: "chat", userId: "u", displayName: "A", body: "x", sentimentBucket: null, tsSeconds: 1, sentAt: 1, reactions: {} }] });
    apply(chat("m1"));
    apply(chat("m2"));
    expect(useRoom.getState().chat.map((m) => m.messageId)).toEqual(["old", "m1", "m2"]);
  });

  it("ignores a message it already has", () => {
    load();
    apply(chat("m1"));
    apply(chat("m1"));
    expect(useRoom.getState().chat).toHaveLength(1);
  });

  it("keeps only the newest 200", () => {
    load();
    for (let i = 0; i < 230; i++) apply(chat(`m${i}`));
    const ids = useRoom.getState().chat.map((m) => m.messageId);
    expect(ids).toHaveLength(200);
    expect(ids[0]).toBe("m30");
    expect(ids.at(-1)).toBe("m229");
  });

  it("clears someone's typing line when their message arrives", () => {
    load();
    apply({ event: "lounge.chat.typing", payload: { userId: "u_kim", displayName: "Kim", isTyping: true } });
    expect(useRoom.getState().typing["u_kim"]).toBeDefined();
    apply(chat("m1"));
    expect(useRoom.getState().typing["u_kim"]).toBeUndefined();
  });

  it("expires typing four seconds after the signal", () => {
    load();
    apply({ event: "lounge.chat.typing", payload: { userId: "u_kim", displayName: "Kim", isTyping: true } }, 10_000);
    expect(useRoom.getState().typing["u_kim"]?.until).toBe(14_000);
  });

  it("sets and removes reaction counts on the right message only", () => {
    load();
    apply(chat("m1"));
    apply(chat("m2"));
    apply({ event: "lounge.chat.reaction", payload: { messageId: "m1", emoji: "🔥", count: 3, userId: "u", on: true } });
    expect(useRoom.getState().chat[0]?.reactions).toEqual({ "🔥": 3 });
    expect(useRoom.getState().chat[1]?.reactions).toEqual({});
    apply({ event: "lounge.chat.reaction", payload: { messageId: "m1", emoji: "🔥", count: 0, userId: "u", on: false } });
    expect(useRoom.getState().chat[0]?.reactions).toEqual({});
  });

  it("stores the DJ's answer as an ai_answer entry and does not store it twice", () => {
    load();
    const answer: ServerMessage = {
      event: "lounge.ai.answer",
      payload: { questionId: "q1", question: "Who?", askedBy: "u", askedByName: "Sam", answer: "Neon Harbor.", confidence: "grounded", sourceEvents: ["facts_t_2001"], generator: "template", ts: 5 },
    };
    apply(answer);
    apply(answer);
    const entries = useRoom.getState().chat;
    expect(entries).toHaveLength(1);
    expect(entries[0]).toMatchObject({ type: "ai_answer", body: "Neon Harbor.", confidence: "grounded", sourceEvents: ["facts_t_2001"] });
  });
});

describe("mood in the store", () => {
  it("records one history point per broadcast and keeps the newest 90", () => {
    load();
    for (let i = 0; i < 100; i++) {
      apply({ event: "lounge.sentiment.score", payload: { rollingScore: i / 100, windowSeconds: 60, sampleSize: i, trend: 0 } }, 2_000_000 + i);
    }
    const history = useRoom.getState().moodHistory;
    expect(history).toHaveLength(90);
    expect(history.at(-1)?.score).toBeCloseTo(0.99);
    expect(useRoom.getState().sentiment.sampleSize).toBe(99);
  });

  it("restores my energy vote and likes from a snapshot", () => {
    load({ myEnergyVote: "down", myLikes: ["t_2001"] });
    expect(useRoom.getState().myEnergyVote).toBe("down");
    expect(useRoom.getState().myLikes).toEqual(["t_2001"]);
  });

  it("forgets likes when the track changes", () => {
    load({ myLikes: ["t_2001"] });
    apply({ event: "lounge.nowplaying.update", payload: { ...snapshot().nowPlaying!, trackId: "t_2003", stateVersion: 9 } });
    expect(useRoom.getState().myLikes).toEqual([]);
  });

  it("has writers for my own vote and likes that never duplicate", () => {
    load();
    setMyEnergyVote("up");
    setMyLike("t_2001", true);
    setMyLike("t_2001", true);
    expect(useRoom.getState().myEnergyVote).toBe("up");
    expect(useRoom.getState().myLikes).toEqual(["t_2001"]);
    setMyLike("t_2001", false);
    expect(useRoom.getState().myLikes).toEqual([]);
  });
});

describe("Soundclash in the store", () => {
  const open: ServerMessage = {
    event: "lounge.soundclash.open",
    payload: {
      battleId: "b1", openedBy: "ai", durationSeconds: 45, closesAt: 99,
      candidates: [{ trackId: "t_2003", submittedBy: "u1", displayName: "Kim" }, { trackId: "t_2005", submittedBy: "u2", displayName: "Dee" }],
      tallies: { t_2003: 0, t_2005: 0 },
    },
  };

  it("goes from waiting, to open, to tied, to a result", () => {
    load();
    apply({ event: "lounge.soundclash.pending", payload: { challengers: [{ trackId: "t_2003", submittedBy: "u1", displayName: "Kim" }] } });
    expect(useRoom.getState().soundclash?.status).toBe("collecting");
    apply(open);
    expect(useRoom.getState().soundclash).toMatchObject({ status: "open", battleId: "b1", candidateTrackIds: ["t_2003", "t_2005"], myVote: null });
    apply({ event: "lounge.soundclash.tally", payload: { battleId: "b1", tallies: { t_2003: 2, t_2005: 2 }, totalVotes: 4 } });
    expect(useRoom.getState().soundclash?.tallies).toEqual({ t_2003: 2, t_2005: 2 });
    apply({ event: "lounge.soundclash.tie", payload: { battleId: "b1", tiedTrackIds: ["t_2003", "t_2005"], decideBy: 120 } });
    expect(useRoom.getState().soundclash).toMatchObject({ status: "tie", decideBy: 120 });
    apply({ event: "lounge.soundclash.resolved", payload: { battleId: "b1", winnerTrackId: "t_2005", entryId: "q", tallies: { t_2003: 2, t_2005: 2 }, totalVotes: 4, tieBrokenBy: "host" } });
    expect(useRoom.getState().soundclash).toBeNull();
    expect(useRoom.getState().lastBattle).toEqual({ battleId: "b1", winnerTrackId: "t_2005", tallies: { t_2003: 2, t_2005: 2 }, totalVotes: 4, tieBrokenBy: "host" });
    dismissBattleResult();
    expect(useRoom.getState().lastBattle).toBeNull();
  });

  it("ignores a tally for a battle that is not the current one", () => {
    load();
    apply(open);
    apply({ event: "lounge.soundclash.tally", payload: { battleId: "other", tallies: { t_2003: 9 }, totalVotes: 9 } });
    expect(useRoom.getState().soundclash?.tallies).toEqual({ t_2003: 0, t_2005: 0 });
  });

  it("records my vote only for the current battle", () => {
    load();
    apply(open);
    setMyClashVote("other", "t_2003");
    expect(useRoom.getState().soundclash?.myVote).toBeNull();
    setMyClashVote("b1", "t_2003");
    expect(useRoom.getState().soundclash?.myVote).toBe("t_2003");
  });

  it("clears the last result when a new battle opens", () => {
    load();
    apply(open);
    apply({ event: "lounge.soundclash.resolved", payload: { battleId: "b1", winnerTrackId: "t_2003", entryId: "q", tallies: {}, totalVotes: 1, tieBrokenBy: null } });
    expect(useRoom.getState().lastBattle).not.toBeNull();
    apply({ ...open, payload: { ...open.payload, battleId: "b2" } } as ServerMessage);
    expect(useRoom.getState().lastBattle).toBeNull();
  });

  it("restores an open battle from a snapshot for a late joiner", () => {
    load({ soundclash: { status: "open", battleId: "b1", candidateTrackIds: ["t_2003", "t_2005"], closesAt: 99, tallies: { t_2003: 1, t_2005: 0 }, myVote: "t_2003", challengers: [] } });
    expect(useRoom.getState().soundclash).toMatchObject({ status: "open", myVote: "t_2003" });
  });
});

describe("presence", () => {
  it("takes a mute from a presence update and drops someone who was removed", () => {
    load();
    apply({ event: "lounge.presence.update", payload: { action: "muted", participantCount: 2, participantId: "u_host", displayName: "Robin", loungeRole: "host", connectionQuality: "good", muted: true } });
    expect(useRoom.getState().participants.find((p) => p.userId === "u_host")?.muted).toBe(true);
    apply({ event: "lounge.presence.update", payload: { action: "removed", participantCount: 1, participantId: "u_host", displayName: "Robin", loungeRole: "host", connectionQuality: "good" } });
    expect(useRoom.getState().participants.find((p) => p.userId === "u_host")).toBeUndefined();
  });
});
