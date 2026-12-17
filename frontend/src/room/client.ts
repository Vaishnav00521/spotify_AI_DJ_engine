
import {
  CLOSE,
  type AckPayload,
  type ServerMessage,
  parseServerMessage,
} from "./protocol";
import {
  applyMessage,
  optimisticVote,
  resetRoom,
  rollbackVote,
  setClockOffset,
  setConnection,
  setMyClashVote,
  setMyEnergyVote,
  setMyLike,
} from "./store";

export interface SocketLike {
  readyState: number;
  onopen: ((ev: unknown) => void) | null;
  onmessage: ((ev: { data: unknown }) => void) | null;
  onclose: ((ev: { code: number; reason?: string }) => void) | null;
  onerror: ((ev: unknown) => void) | null;
  send(data: string): void;
  close(code?: number, reason?: string): void;
}
export type SocketFactory = (url: string, protocols: string[]) => SocketLike;

export interface RoomClientOptions {
  loungeId: string;
  wsUrl: string;
  getToken: () => string | null;
  refreshToken: () => Promise<string | null>;
  subscribeToken: (listener: (token: string | null) => void) => () => void;
  createSocket?: SocketFactory;
  storage?: Pick<Storage, "getItem" | "setItem">;
  now?: () => number;
  random?: () => number;
  newId?: () => string;
  pingEveryMs?: number;
  ackTimeoutMs?: number;
}

export class RoomError extends Error {
  constructor(
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "RoomError";
  }
}

const OPEN = 1;
const BACKOFF_BASE_MS = 500;
const BACKOFF_CAP_MS = 15_000;

export function backoffMs(attempt: number, random: () => number): number {
  const ceiling = Math.min(BACKOFF_CAP_MS, BACKOFF_BASE_MS * 2 ** attempt);
  return Math.round(ceiling * (0.5 + random() * 0.5));
}

interface Waiting {
  resolve: (ack: AckPayload) => void;
  reject: (error: RoomError) => void;
  timer: ReturnType<typeof setTimeout>;
}

export class RoomClient {
  private socket: SocketLike | null = null;
  private stopped = true;
  private attempts = 0;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private pingTimer: ReturnType<typeof setInterval> | null = null;
  private unsubscribe: (() => void) | null = null;
  private waiting = new Map<string, Waiting>();
  private rtt: number | null = null;
  private samples: { rtt: number; offset: number }[] = [];
  readonly sessionId: string;
  private readonly o: Required<
    Omit<RoomClientOptions, "storage" | "createSocket">
  > & { storage: Pick<Storage, "getItem" | "setItem">; createSocket: SocketFactory };

  constructor(options: RoomClientOptions) {
    this.o = {
      pingEveryMs: 10_000,
      ackTimeoutMs: 8_000,
      now: () => Date.now(),
      random: Math.random,
      newId: () => crypto.randomUUID(),
      storage: sessionStorage,
      createSocket: (url, protocols) => new WebSocket(url, protocols) as unknown as SocketLike,
      ...options,
    };
    this.sessionId = this.loadSessionId();
  }

  private loadSessionId(): string {
    const key = `aidj.session.${this.o.loungeId}`;
    const existing = this.o.storage.getItem(key);
    if (existing && /^[A-Za-z0-9-]{8,64}$/.test(existing)) return existing;
    const fresh = this.o.newId();
    this.o.storage.setItem(key, fresh);
    return fresh;
  }

  start(): void {
    if (!this.stopped) return;
    this.stopped = false;
    this.attempts = 0;
    resetRoom();
    this.unsubscribe = this.o.subscribeToken((token) => {
      if (token && this.socket?.readyState === OPEN) {
        void this.send("lounge.auth.refresh", { accessToken: token }).catch(() => undefined);
      }
    });
    this.open();
  }

  stop(): void {
    this.stopped = true;
    this.unsubscribe?.();
    this.unsubscribe = null;
    if (this.retryTimer) clearTimeout(this.retryTimer);
    this.retryTimer = null;
    this.teardownSocket(1000);
    this.failAll("DISCONNECTED", "Connection closed");
    setConnection("idle");
  }


  private open(): void {
    const token = this.o.getToken();
    if (!token) {
      void this.recover();
      return;
    }
    setConnection(this.attempts === 0 ? "connecting" : "reconnecting");
    const url = `${this.o.wsUrl}/ws/lounges/${encodeURIComponent(this.o.loungeId)}?sessionId=${encodeURIComponent(this.sessionId)}`;
    const socket = this.o.createSocket(url, ["bearer", token]);
    this.socket = socket;
    socket.onopen = () => {
      if (this.socket !== socket) return;
      this.attempts = 0;
      this.startPings();
    };
    socket.onmessage = (event) => {
      if (this.socket === socket && typeof event.data === "string") this.receive(event.data);
    };
    socket.onclose = (event) => {
      if (this.socket !== socket) return;
      this.socket = null;
      this.stopPings();
      this.failAll("DISCONNECTED", "The connection dropped");
      this.onClosed(event.code);
    };
    socket.onerror = () => undefined;
  }

  private onClosed(code: number): void {
    if (this.stopped) return;
    switch (code) {
      case CLOSE.ended:
        setConnection("closed", "ended");
        this.stopped = true;
        return;
      case CLOSE.forbidden:
        setConnection("closed", "forbidden");
        this.stopped = true;
        return;
      case CLOSE.conflict:
        setConnection("closed", "full");
        this.stopped = true;
        return;
      case CLOSE.replaced:
        setConnection("closed", "error");
        this.stopped = true;
        return;
      case CLOSE.unauthenticated:
        void this.recover();
        return;
      default:
        this.scheduleReconnect();
    }
  }

  private async recover(): Promise<void> {
    setConnection("reconnecting");
    const token = await this.o.refreshToken();
    if (this.stopped) return;
    if (!token) {
      setConnection("closed", "signed_out");
      this.stopped = true;
      return;
    }
    this.open();
  }

  private scheduleReconnect(): void {
    setConnection("reconnecting");
    const delay = backoffMs(this.attempts, this.o.random);
    this.attempts += 1;
    this.retryTimer = setTimeout(() => {
      this.retryTimer = null;
      if (!this.stopped) this.open();
    }, delay);
  }

  private teardownSocket(code: number): void {
    this.stopPings();
    const socket = this.socket;
    this.socket = null;
    if (socket) {
      socket.onclose = null;
      socket.onmessage = null;
      try {
        socket.close(code);
      } catch {
      }
    }
  }


  private receive(raw: string): void {
    const message = parseServerMessage(raw);
    if (!message) return;
    if (message.event === "lounge.sync.pong") {
      this.onPong(message.payload);
      return;
    }
    applyMessage(message, this.o.now());
    if (message.event === "lounge.state.snapshot") setConnection("live");
    if (message.event === "lounge.ack") {
      const w = this.waiting.get(message.payload.clientMsgId);
      if (w) this.settle(message.payload.clientMsgId, () => w.resolve(message.payload));
    } else if (message.event === "lounge.error" && message.payload.clientMsgId) {
      const { clientMsgId, code, message: text } = message.payload;
      const w = this.waiting.get(clientMsgId);
      if (w) this.settle(clientMsgId, () => w.reject(new RoomError(code, text)));
    }
  }

  private settle(id: string, finish: () => void): void {
    const w = this.waiting.get(id);
    if (!w) return;
    clearTimeout(w.timer);
    this.waiting.delete(id);
    finish();
  }

  private failAll(code: string, text: string): void {
    for (const [id, w] of this.waiting) {
      rollbackVote(id);
      clearTimeout(w.timer);
      w.reject(new RoomError(code, text));
    }
    this.waiting.clear();
  }


  private startPings(): void {
    this.stopPings();
    this.ping();
    this.pingTimer = setInterval(() => this.ping(), this.o.pingEveryMs);
  }

  private stopPings(): void {
    if (this.pingTimer) clearInterval(this.pingTimer);
    this.pingTimer = null;
  }

  private ping(): void {
    const payload: Record<string, unknown> = { clientSentAt: this.o.now() };
    if (this.rtt !== null) payload.rttMs = this.rtt;
    void this.send("lounge.sync.ping", payload).catch(() => undefined);
  }

  private onPong(p: Extract<ServerMessage, { event: "lounge.sync.pong" }>["payload"]): void {
    const received = this.o.now();
    const rtt = Math.max(0, received - p.clientSentAt);
    this.rtt = rtt;
    const offset = p.serverReceivedAt - (p.clientSentAt + rtt / 2);
    this.samples = [...this.samples, { rtt, offset }].slice(-5);
    const best = this.samples.reduce((a, b) => (b.rtt < a.rtt ? b : a));
    setClockOffset(Math.round(best.offset));
  }


  send(event: string, payload: Record<string, unknown>, clientMsgId?: string): Promise<AckPayload> {
    const socket = this.socket;
    if (!socket || socket.readyState !== OPEN) {
      return Promise.reject(new RoomError("NOT_CONNECTED", "You are offline. Reconnecting..."));
    }
    const id = clientMsgId ?? this.o.newId();
    return new Promise<AckPayload>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.waiting.delete(id);
        rollbackVote(id);
        reject(new RoomError("TIMEOUT", "The server did not answer"));
      }, this.o.ackTimeoutMs);
      this.waiting.set(id, { resolve, reject, timer });
      socket.send(
        JSON.stringify({ event, loungeId: this.o.loungeId, payload, ts: this.o.now(), clientMsgId: id }),
      );
    });
  }

  vote(entryId: string): Promise<AckPayload> {
    const id = this.o.newId();
    optimisticVote(id, entryId);
    const result = this.send("lounge.queue.vote", { entryId }, id);
    result.catch(() => rollbackVote(id));
    return result;
  }
  add = (trackId: string) => this.send("lounge.queue.add", { trackId });
  promote = (entryId: string) => this.send("lounge.queue.promote", { entryId });
  remove = (entryId: string) => this.send("lounge.queue.remove", { entryId });
  approve = (selectedTrackId: string) => this.send("lounge.segue.approve", { selectedTrackId });
  reject = (selectedTrackId: string) => this.send("lounge.segue.reject", { selectedTrackId });

  chat = (body: string) => this.send("lounge.chat.send", { body });
  typing = (isTyping: boolean) => this.send("lounge.chat.typing", { isTyping }).catch(() => undefined);
  react = (messageId: string, emoji: string) => this.send("lounge.chat.react", { messageId, emoji });
  async energy(direction: "up" | "down"): Promise<AckPayload> {
    const ack = await this.send("lounge.energy.vote", { direction });
    setMyEnergyVote(ack.energyVote ?? null);
    return ack;
  }
  async like(trackId: string, liked: boolean): Promise<AckPayload> {
    const ack = await this.send("lounge.track.like", { trackId, liked });
    setMyLike(trackId, ack.liked ?? liked);
    return ack;
  }
  ask = (question: string) => this.send("lounge.ai.ask", { question });

  clashSubmit = (trackId: string) => this.send("lounge.soundclash.submit", { trackId });
  async clashVote(battleId: string, trackId: string): Promise<AckPayload> {
    const ack = await this.send("lounge.soundclash.vote", { battleId, trackId });
    setMyClashVote(battleId, ack.votedFor ?? trackId);
    return ack;
  }
  clashOpen = (durationSeconds?: number) =>
    this.send("lounge.soundclash.open", durationSeconds === undefined ? {} : { durationSeconds });
  clashForce = (battleId: string) => this.send("lounge.soundclash.force_resolve", { battleId });
  clashTiebreak = (battleId: string, trackId: string) =>
    this.send("lounge.soundclash.tiebreak", { battleId, trackId });

  mute = (userId: string, muted: boolean) => this.send("lounge.mod.mute", { userId, muted });
  removePerson = (userId: string) => this.send("lounge.mod.remove", { userId });
  lock = (locked: boolean) => this.send("lounge.mod.lock", { locked });
  transferHost = (userId: string) => this.send("lounge.mod.transfer_host", { userId });
  setCoDj = (userId: string, isCoDj: boolean) => this.send("lounge.mod.set_co_dj", { userId, isCoDj });
}
