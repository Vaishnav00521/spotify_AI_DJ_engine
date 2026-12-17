import { describe, expect, it } from "vitest";

import { parseServerMessage } from "./protocol";
import { snapshot } from "../test/socket";

const frame = (event: string, payload: unknown) => JSON.stringify({ event, payload });

describe("parseServerMessage", () => {
  it("accepts a snapshot and each known event", () => {
    expect(parseServerMessage(frame("lounge.state.snapshot", snapshot()))?.event).toBe("lounge.state.snapshot");
    expect(parseServerMessage(frame("lounge.queue.update", { queue: [], nowPlaying: null, reason: "vote", stateVersion: 2 }))?.event).toBe("lounge.queue.update");
    expect(parseServerMessage(frame("lounge.ack", { clientMsgId: "a" }))?.event).toBe("lounge.ack");
    expect(parseServerMessage(frame("lounge.sync.pong", { clientSentAt: 1, serverReceivedAt: 2 }))?.payload).toEqual({ clientSentAt: 1, serverReceivedAt: 2 });
  });

  it.each([
    ["not json", "{nope"],
    ["an array", "[]"],
    ["no payload", JSON.stringify({ event: "lounge.ack" })],
    ["a snapshot without a version", frame("lounge.state.snapshot", { queue: [], tracks: {} })],
    ["a queue update with a string version", frame("lounge.queue.update", { queue: [], stateVersion: "7" })],
    ["an ack without an id", frame("lounge.ack", {})],
    ["a pong without times", frame("lounge.sync.pong", { clientSentAt: 1 })],
    ["an unknown event", frame("lounge.chat.message", { text: "hi" })],
  ])("drops %s instead of passing it on", (_name, raw) => {
    expect(parseServerMessage(raw)).toBeNull();
  });
});
