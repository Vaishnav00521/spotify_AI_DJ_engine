import { vi } from "vitest";

import type { SocketLike } from "../room/client";
import type { Snapshot } from "../room/protocol";

export class FakeSocket implements SocketLike {
  static instances: FakeSocket[] = [];
  static get last(): FakeSocket {
    const s = FakeSocket.instances.at(-1);
    if (!s) throw new Error("no socket was opened");
    return s;
  }
  static reset(): void {
    FakeSocket.instances = [];
  }

  readyState = 0;
  onopen: ((ev: unknown) => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  onclose: ((ev: { code: number; reason?: string }) => void) | null = null;
  onerror: ((ev: unknown) => void) | null = null;
  sent: { event: string; payload: Record<string, unknown>; clientMsgId: string | null }[] = [];
  closedWith: number | null = null;

  constructor(
    readonly url: string,
    readonly protocols: string[] = [],
  ) {
    FakeSocket.instances.push(this);
  }

  send(data: string): void {
    this.sent.push(JSON.parse(data) as FakeSocket["sent"][number]);
  }
  close(code = 1000): void {
    this.closedWith = code;
    this.readyState = 3;
  }

  open(): void {
    this.readyState = 1;
    this.onopen?.({});
  }
  receive(event: string, payload: unknown, clientMsgId: string | null = null): void {
    this.onmessage?.({
      data: JSON.stringify({ event, loungeId: "lg_1", payload, ts: Date.now(), clientMsgId }),
    });
  }
  serverClose(code: number): void {
    this.readyState = 3;
    this.onclose?.({ code });
  }
  sentOf(event: string) {
    return this.sent.filter((m) => m.event === event);
  }
  ack(clientMsgId: string | null, extra: Record<string, unknown> = {}): void {
    this.receive("lounge.ack", { clientMsgId, ...extra });
  }
  error(clientMsgId: string | null, code: string, message = code): void {
    this.receive("lounge.error", { clientMsgId, code, message });
  }
}

export function installFakeWebSocket(): void {
  FakeSocket.reset();
  vi.stubGlobal(
    "WebSocket",
    class extends FakeSocket {
      constructor(url: string, protocols?: string | string[]) {
        super(url, typeof protocols === "string" ? [protocols] : (protocols ?? []));
      }
    },
  );
}

const TRACKS = {
  t_2001: { title: "Night Drive", artist: "Neon Harbor", durationSeconds: 214, audioUrl: "/media/audio/t_2001.wav", acoustic: { bpm: 124, camelotKey: "8A", energy: 0.78, valence: 0.65 } },
  t_2003: { title: "Afterglow Run", artist: "Lumen Park", durationSeconds: 128, audioUrl: null, acoustic: { bpm: 128, camelotKey: "9A", energy: 0.72, valence: 0.6 } },
  t_2005: { title: "Glass Harbour", artist: "Pale Harbour", durationSeconds: 150, audioUrl: null, acoustic: { bpm: 126, camelotKey: "9B", energy: 0.7, valence: 0.5 } },
};

export function snapshot(over: Partial<Snapshot> = {}): Snapshot {
  return {
    stateVersion: 5,
    status: "live",
    nowPlaying: { trackId: "t_2001", startedAt: Date.now() - 30_000, durationSeconds: 214, currentTs: 30, phase: "playing", stateVersion: 5 },
    queue: [
      { entryId: "q_b", trackId: "t_2005", position: 1000, voteCount: 1, pinned: false, compatible: true },
      { entryId: "q_a", trackId: "t_2003", position: 2000, voteCount: 3, pinned: false, compatible: true },
    ],
    segue: null,
    aiFeed: [],
    participants: [
      { userId: "u_host", displayName: "Robin", loungeRole: "host", muted: false, connectionQuality: "good" },
      { userId: "u_me", displayName: "Sam", loungeRole: "listener", muted: false, connectionQuality: "good" },
    ],
    myVotes: [],
    myEnergyVote: null,
    myLikes: [],
    sentiment: { rollingScore: 0.5, windowSeconds: 60, sampleSize: 0, trend: 0 },
    chat: [],
    soundclash: null,
    settings: { soundclashEnabled: false, segueApprovalRequired: false, locked: false, aiVerbosity: "normal", bpmTolerancePct: 8 },
    host: { state: "connected", hostId: "u_host" },
    tracks: TRACKS,
    serverTime: Date.now(),
    ...over,
  };
}
