import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeSocket, snapshot } from "../test/socket";
import { RoomClient, RoomError, backoffMs, type RoomClientOptions } from "./client";
import { resetRoom, useRoom } from "./store";

let token: string | null = "tok-1";
let tokenListener: ((t: string | null) => void) | null = null;
let ids = 0;
const memory = new Map<string, string>();

function make(over: Partial<RoomClientOptions> = {}) {
  const client = new RoomClient({
    loungeId: "lg_1",
    wsUrl: "ws://api.test",
    getToken: () => token,
    refreshToken: async () => token,
    subscribeToken: (l) => {
      tokenListener = l;
      return () => (tokenListener = null);
    },
    createSocket: (url, protocols) => new FakeSocket(url, protocols),
    storage: { getItem: (k) => memory.get(k) ?? null, setItem: (k, v) => void memory.set(k, v) },
    newId: () => `id-${++ids}-padding`,
    random: () => 0.5,
    ...over,
  });
  return client;
}

function goLive(client: RoomClient) {
  client.start();
  const socket = FakeSocket.last;
  socket.open();
  socket.receive("lounge.state.snapshot", snapshot());
  return socket;
}

beforeEach(() => {
  vi.useFakeTimers();
  FakeSocket.reset();
  memory.clear();
  token = "tok-1";
  ids = 0;
  resetRoom();
});
afterEach(() => vi.useRealTimers());

describe("connecting", () => {
  it("sends the token as a subprotocol and keeps it out of the URL", () => {
    make().start();
    const s = FakeSocket.last;
    expect(s.protocols).toEqual(["bearer", "tok-1"]);
    expect(s.url).toMatch(/^ws:\/\/api\.test\/ws\/lounges\/lg_1\?sessionId=/);
    expect(s.url).not.toContain("tok-1");
    expect(useRoom.getState().connection).toBe("connecting");
  });

  it("becomes live when the snapshot arrives, not when the socket opens", () => {
    const c = make();
    c.start();
    FakeSocket.last.open();
    expect(useRoom.getState().connection).toBe("connecting");
    FakeSocket.last.receive("lounge.state.snapshot", snapshot());
    expect(useRoom.getState().connection).toBe("live");
    expect(useRoom.getState().queue).toHaveLength(2);
  });

  it("reuses the same sessionId across reconnects and new clients in one tab", () => {
    const a = make();
    a.start();
    const first = new URL(FakeSocket.last.url).searchParams.get("sessionId");
    a.stop();
    const b = make();
    b.start();
    expect(new URL(FakeSocket.last.url).searchParams.get("sessionId")).toBe(first);
    expect(first).toMatch(/^[A-Za-z0-9-]{8,64}$/);
  });

  it("ignores garbage and unknown events without breaking", () => {
    const s = goLive(make());
    s.onmessage?.({ data: "{broken" });
    s.receive("lounge.something.new", { a: 1 });
    expect(useRoom.getState().connection).toBe("live");
  });
});

describe("reconnecting", () => {
  it("backs off with jitter, doubling up to 15 s", () => {
    expect(backoffMs(0, () => 0)).toBe(250);
    expect(backoffMs(0, () => 1)).toBe(500);
    expect(backoffMs(3, () => 1)).toBe(4000);
    expect(backoffMs(20, () => 1)).toBe(15000);
    expect(backoffMs(20, () => 0)).toBe(7500);
  });

  it("reconnects after an unexpected drop, then goes live on the new snapshot", () => {
    goLive(make());
    FakeSocket.last.serverClose(1006);
    expect(useRoom.getState().connection).toBe("reconnecting");
    expect(useRoom.getState().queue).toHaveLength(2);
    expect(FakeSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(400);
    expect(FakeSocket.instances).toHaveLength(2);
    FakeSocket.last.open();
    FakeSocket.last.receive("lounge.state.snapshot", snapshot({ stateVersion: 9 }));
    expect(useRoom.getState().connection).toBe("live");
    expect(useRoom.getState().stateVersion).toBe(9);
  });

  it("keeps trying with growing delays while the server is down", () => {
    make().start();
    const gaps: number[] = [];
    for (let i = 0; i < 4; i++) {
      FakeSocket.last.serverClose(1006);
      const before = FakeSocket.instances.length;
      let waited = 0;
      while (FakeSocket.instances.length === before && waited < 20_000) {
        vi.advanceTimersByTime(50);
        waited += 50;
      }
      gaps.push(waited);
    }
    expect(gaps[3]).toBeGreaterThan(gaps[0] ?? 0);
  });

  it("a slow-client close (1013) also reconnects", () => {
    goLive(make());
    FakeSocket.last.serverClose(1013);
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.instances).toHaveLength(2);
  });

  it("stop() ends everything: no more reconnects", () => {
    const c = make();
    goLive(c);
    FakeSocket.last.serverClose(1006);
    c.stop();
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.instances).toHaveLength(1);
    expect(useRoom.getState().connection).toBe("idle");
  });
});

describe("close codes that must not retry", () => {
  it.each([
    [4410, "ended"],
    [4403, "forbidden"],
    [4409, "full"],
    [4000, "error"],
  ] as const)("%i stops and says why", (code, reason) => {
    goLive(make());
    FakeSocket.last.serverClose(code);
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.instances).toHaveLength(1);
    expect(useRoom.getState().connection).toBe("closed");
    expect(useRoom.getState().closedReason).toBe(reason);
  });

  it("4401 asks for a fresh token once and reconnects with it", async () => {
    const refresh = vi.fn(async () => {
      token = "tok-2";
      return "tok-2";
    });
    goLive(make({ refreshToken: refresh }));
    FakeSocket.last.serverClose(4401);
    await vi.advanceTimersByTimeAsync(0);
    expect(refresh).toHaveBeenCalledOnce();
    expect(FakeSocket.instances).toHaveLength(2);
    expect(FakeSocket.last.protocols).toEqual(["bearer", "tok-2"]);
  });

  it("4401 with no session left means signed out, with no retry loop", async () => {
    goLive(make({ refreshToken: async () => null }));
    FakeSocket.last.serverClose(4401);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(FakeSocket.instances).toHaveLength(1);
    expect(useRoom.getState().closedReason).toBe("signed_out");
  });
});

describe("token refresh", () => {
  it("sends lounge.auth.refresh on the open socket when the session renews", () => {
    const s = goLive(make());
    tokenListener?.("tok-new-0123456789");
    const sent = s.sentOf("lounge.auth.refresh");
    expect(sent).toHaveLength(1);
    expect(sent[0]?.payload).toEqual({ accessToken: "tok-new-0123456789" });
  });

  it("does nothing when the socket is not open", () => {
    const c = make();
    c.start();
    tokenListener?.("tok-new-0123456789");
    expect(FakeSocket.last.sentOf("lounge.auth.refresh")).toHaveLength(0);
  });
});

describe("actions", () => {
  it("a vote shows at once and resolves on the ack", async () => {
    const c = make();
    const s = goLive(c);
    const done = c.vote("q_b");
    expect(useRoom.getState().myVotes).toEqual(["q_b"]);
    const sent = s.sentOf("lounge.queue.vote");
    expect(sent[0]?.payload).toEqual({ entryId: "q_b" });
    s.ack(sent[0]?.clientMsgId ?? null, { voted: true });
    await expect(done).resolves.toMatchObject({ voted: true });
    expect(useRoom.getState().myVotes).toEqual(["q_b"]);
  });

  it("a refused vote rejects with the code and is rolled back", async () => {
    const c = make();
    const s = goLive(c);
    const done = c.vote("q_b");
    const assertion = expect(done).rejects.toMatchObject({ code: "RATE_LIMITED" });
    s.error(s.sentOf("lounge.queue.vote")[0]?.clientMsgId ?? null, "RATE_LIMITED", "Too many votes");
    await assertion;
    expect(useRoom.getState().myVotes).toEqual([]);
    expect(useRoom.getState().queue.find((q) => q.entryId === "q_b")?.voteCount).toBe(1);
  });

  it("a vote while offline fails at once and leaves nothing behind", async () => {
    const c = make();
    c.start();
    await expect(c.vote("q_b")).rejects.toBeInstanceOf(RoomError);
    expect(useRoom.getState().myVotes).toEqual([]);
  });

  it("a vote that gets no answer times out and rolls back", async () => {
    const c = make({ ackTimeoutMs: 1000 });
    goLive(c);
    const done = c.vote("q_b");
    const assertion = expect(done).rejects.toMatchObject({ code: "TIMEOUT" });
    await vi.advanceTimersByTimeAsync(1001);
    await assertion;
    expect(useRoom.getState().myVotes).toEqual([]);
  });

  it("a drop with a vote in flight rolls it back", async () => {
    const c = make();
    const s = goLive(c);
    const done = c.vote("q_b");
    const assertion = expect(done).rejects.toMatchObject({ code: "DISCONNECTED" });
    s.serverClose(1006);
    await assertion;
    expect(useRoom.getState().myVotes).toEqual([]);
  });

  it("queue actions send the right events", async () => {
    const c = make();
    const s = goLive(c);
    void c.add("t_2003").catch(() => undefined);
    void c.promote("q_a").catch(() => undefined);
    void c.remove("q_a").catch(() => undefined);
    void c.approve("t_2003").catch(() => undefined);
    void c.reject("t_2003").catch(() => undefined);
    expect(s.sent.filter((m) => m.event !== "lounge.sync.ping").map((m) => [m.event, m.payload])).toEqual([
      ["lounge.queue.add", { trackId: "t_2003" }],
      ["lounge.queue.promote", { entryId: "q_a" }],
      ["lounge.queue.remove", { entryId: "q_a" }],
      ["lounge.segue.approve", { selectedTrackId: "t_2003" }],
      ["lounge.segue.reject", { selectedTrackId: "t_2003" }],
    ]);
    await vi.advanceTimersByTimeAsync(10_000);
  });
});

describe("clock sync", () => {
  it("pings on connect and every 10 s, reporting the last round trip", () => {
    let now = 1_000_000;
    const s = goLive(make({ now: () => now }));
    expect(s.sentOf("lounge.sync.ping")).toHaveLength(1);
    expect(s.sentOf("lounge.sync.ping")[0]?.payload).toEqual({ clientSentAt: 1_000_000 });
    now += 40;
    s.receive("lounge.sync.pong", { clientSentAt: 1_000_000, serverReceivedAt: 1_000_520 });
    now += 10_000;
    vi.advanceTimersByTime(10_000);
    expect(s.sentOf("lounge.sync.ping")[1]?.payload).toMatchObject({ rttMs: 40 });
  });

  it("estimates the server offset from the quickest exchange", () => {
    let now = 5_000;
    const s = goLive(make({ now: () => now }));
    now = 5_300;
    s.receive("lounge.sync.pong", { clientSentAt: 5_000, serverReceivedAt: 6_150 });
    now = 6_020;
    s.receive("lounge.sync.pong", { clientSentAt: 6_000, serverReceivedAt: 7_010 });
    expect(useRoom.getState().clockOffsetMs).toBe(1_000);
  });
});
