import { beforeEach, describe, expect, it } from "vitest";

import { snapshot } from "../test/socket";
import { applyMessage, optimisticVote, resetRoom, rollbackVote, useRoom } from "./store";
import type { QueueItem, ServerMessage } from "./protocol";

const item = (entryId: string, trackId: string, voteCount = 0): QueueItem => ({ entryId, trackId, position: 1, voteCount, pinned: false, compatible: true });
const apply = (m: ServerMessage) => applyMessage(m, Date.now());
const load = (over = {}) => apply({ event: "lounge.state.snapshot", payload: snapshot(over) });

beforeEach(() => resetRoom());

describe("the room store", () => {
  it("keeps the queue in exactly the order the server sent, even when votes say otherwise", () => {
    load({ queue: [item("q_1", "t_2005", 0), item("q_2", "t_2003", 9)] });
    expect(useRoom.getState().queue.map((q) => q.entryId)).toEqual(["q_1", "q_2"]);
  });

  it("applies a queue update only when its version is newer", () => {
    load({ stateVersion: 5 });
    const update = (v: number, ids: string[]): ServerMessage => ({
      event: "lounge.queue.update",
      payload: { queue: ids.map((id) => item(id, "t_2003")), nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: v },
    });
    apply(update(4, ["old"]));
    apply(update(5, ["same"]));
    expect(useRoom.getState().queue.map((q) => q.entryId)).toEqual(["q_b", "q_a"]);
    apply(update(6, ["new_1", "new_2"]));
    expect(useRoom.getState().queue.map((q) => q.entryId)).toEqual(["new_1", "new_2"]);
    expect(useRoom.getState().stateVersion).toBe(6);
    apply(update(6, ["dup"]));
    expect(useRoom.getState().queue.map((q) => q.entryId)).toEqual(["new_1", "new_2"]);
  });

  it("learns the tracks an update names, so a track added after the snapshot has a title and audio", () => {
    load({ stateVersion: 5 });
    expect(useRoom.getState().tracks["t_2099"]).toBeUndefined();
    const facts = { title: "Fresh Cut", artist: "New Act", durationSeconds: 90, audioUrl: "/media/tracks/t_2099.ogg", acoustic: { bpm: 124, camelotKey: "8A", energy: 0.7, valence: 0.6 } };
    apply({ event: "lounge.queue.update", payload: { queue: [item("q_new", "t_2099")], nowPlaying: snapshot().nowPlaying, reason: "add", stateVersion: 6, tracks: { t_2099: facts } } });
    expect(useRoom.getState().tracks["t_2099"]?.title).toBe("Fresh Cut");
    expect(useRoom.getState().tracks["t_2003"]).toBeDefined();
  });

  it("an update with no tracks leaves the known ones alone", () => {
    load({ stateVersion: 5 });
    const before = useRoom.getState().tracks;
    apply({ event: "lounge.queue.update", payload: { queue: [], nowPlaying: snapshot().nowPlaying, reason: "vote", stateVersion: 6 } });
    expect(useRoom.getState().tracks).toBe(before);
  });

  it("a snapshot always replaces everything, even with a lower version (the server restarted)", () => {
    load({ stateVersion: 50 });
    load({ stateVersion: 2, queue: [item("only", "t_2003")] });
    expect(useRoom.getState().stateVersion).toBe(2);
    expect(useRoom.getState().queue).toHaveLength(1);
  });

  it("clears a pending segue when the track changes", () => {
    load({ segue: { selectedTrackId: "t_2003", selectionSource: "ai", matchReason: null, transitionScript: "x", generator: "template", approved: false, needsApproval: true, autoApprovesAt: null } });
    const next = { ...snapshot().nowPlaying!, trackId: "t_2003", startedAt: 9, stateVersion: 7 };
    apply({ event: "lounge.queue.update", payload: { queue: [], nowPlaying: next, reason: "segue", stateVersion: 7 } });
    expect(useRoom.getState().segue).toBeNull();
    expect(useRoom.getState().nowPlaying?.trackId).toBe("t_2003");
  });

  it("tracks presence: join, quality change, leave", () => {
    load();
    const base = { participantId: "u_new", displayName: "Kai", participantCount: 3, loungeRole: "listener" as const };
    apply({ event: "lounge.presence.update", payload: { ...base, action: "joined", connectionQuality: "good" } });
    expect(useRoom.getState().participants.map((p) => p.displayName)).toContain("Kai");
    apply({ event: "lounge.presence.update", payload: { ...base, action: "quality", connectionQuality: "poor" } });
    expect(useRoom.getState().participants.find((p) => p.userId === "u_new")?.connectionQuality).toBe("poor");
    apply({ event: "lounge.presence.update", payload: { ...base, action: "left", connectionQuality: "good" } });
    expect(useRoom.getState().participants.map((p) => p.userId)).not.toContain("u_new");
  });

  it("keeps the last 20 announcements", () => {
    load();
    for (let i = 0; i < 25; i++) {
      apply({ event: "lounge.ai.dj_announcement", payload: { text: `line ${i}`, relatedTrackId: "t_2003", sourceEvents: [], generator: "template", matchReason: null, selectionSource: "ai", ts: i } });
    }
    const feed = useRoom.getState().aiFeed;
    expect(feed).toHaveLength(20);
    expect(feed[0]?.text).toBe("line 5");
    expect(feed.at(-1)?.text).toBe("line 24");
  });

  describe("optimistic votes", () => {
    it("shows the vote at once and the ack confirms it", () => {
      load();
      optimisticVote("m1", "q_b");
      expect(useRoom.getState().myVotes).toEqual(["q_b"]);
      expect(useRoom.getState().queue.find((q) => q.entryId === "q_b")?.voteCount).toBe(2);
      apply({ event: "lounge.ack", payload: { clientMsgId: "m1", voted: true } });
      expect(useRoom.getState().myVotes).toEqual(["q_b"]);
      expect(useRoom.getState().pendingVotes).toEqual({});
    });

    it("a refusal puts the button and the count back", () => {
      load();
      optimisticVote("m1", "q_b");
      apply({ event: "lounge.error", payload: { clientMsgId: "m1", code: "RATE_LIMITED", message: "slow" } });
      expect(useRoom.getState().myVotes).toEqual([]);
      expect(useRoom.getState().queue.find((q) => q.entryId === "q_b")?.voteCount).toBe(1);
    });

    it("taking a vote back is optimistic too, and rolls back to voted", () => {
      load({ myVotes: ["q_a"] });
      optimisticVote("m2", "q_a");
      expect(useRoom.getState().myVotes).toEqual([]);
      expect(useRoom.getState().queue.find((q) => q.entryId === "q_a")?.voteCount).toBe(2);
      rollbackVote("m2");
      expect(useRoom.getState().myVotes).toEqual(["q_a"]);
      expect(useRoom.getState().queue.find((q) => q.entryId === "q_a")?.voteCount).toBe(3);
    });

    it("a vote for an entry that has since left the queue is dropped by the next update", () => {
      load({ myVotes: ["q_a"] });
      apply({ event: "lounge.queue.update", payload: { queue: [item("q_b", "t_2005")], nowPlaying: snapshot().nowPlaying, reason: "segue", stateVersion: 6 } });
      expect(useRoom.getState().myVotes).toEqual([]);
    });
  });
});
