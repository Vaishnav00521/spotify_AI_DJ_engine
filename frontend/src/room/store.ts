
import { create } from "zustand";

import type {
  Announcement,
  BattleResult,
  ChatMessage,
  HostInfo,
  NowPlaying,
  Participant,
  QueueItem,
  RoomSettings,
  SegueInfo,
  Sentiment,
  ServerMessage,
  Snapshot,
  Soundclash,
  SystemMessage,
  TrackFacts,
} from "./protocol";

export type Connection = "idle" | "connecting" | "live" | "reconnecting" | "closed";
export type ClosedReason = "ended" | "forbidden" | "signed_out" | "full" | "error";

const FEED_LIMIT = 20;
const CHAT_LIMIT = 200;
const MOOD_POINTS = 90;
const TYPING_MS = 4000;

export interface MoodPoint {
  at: number;
  score: number;
}

export interface RoomState {
  connection: Connection;
  closedReason: ClosedReason | null;
  loaded: boolean;
  stateVersion: number;
  status: string;
  nowPlaying: NowPlaying | null;
  queue: QueueItem[];
  segue: SegueInfo | null;
  aiFeed: Announcement[];
  participants: Participant[];
  myVotes: string[];
  settings: RoomSettings | null;
  host: HostInfo;
  tracks: Record<string, TrackFacts>;
  sentiment: Sentiment;
  moodHistory: MoodPoint[];
  myEnergyVote: "up" | "down" | null;
  myLikes: string[];
  chat: ChatMessage[];
  typing: Record<string, { name: string; until: number }>;
  soundclash: Soundclash | null;
  lastBattle: BattleResult | null;
  clockOffsetMs: number;
  notice: SystemMessage | null;
  pendingVotes: Record<string, { entryId: string; wasVoted: boolean }>;
}

const initial: RoomState = {
  connection: "idle",
  closedReason: null,
  loaded: false,
  stateVersion: 0,
  status: "",
  nowPlaying: null,
  queue: [],
  segue: null,
  aiFeed: [],
  participants: [],
  myVotes: [],
  settings: null,
  host: { state: "connected", hostId: null },
  tracks: {},
  sentiment: { rollingScore: 0.5, windowSeconds: 60, sampleSize: 0, trend: 0 },
  moodHistory: [],
  myEnergyVote: null,
  myLikes: [],
  chat: [],
  typing: {},
  soundclash: null,
  lastBattle: null,
  clockOffsetMs: 0,
  notice: null,
  pendingVotes: {},
};

export const useRoom = create<RoomState>(() => ({ ...initial }));


const set = useRoom.setState;
const get = useRoom.getState;

export function resetRoom(): void {
  set({ ...initial });
}

export function setConnection(connection: Connection, closedReason: ClosedReason | null = null): void {
  set({ connection, closedReason });
}

export function setClockOffset(offsetMs: number): void {
  set({ clockOffsetMs: offsetMs });
}

export function clearNotice(): void {
  set({ notice: null });
}

export function setMyEnergyVote(vote: "up" | "down" | null): void {
  set({ myEnergyVote: vote });
}

export function setMyLike(trackId: string, liked: boolean): void {
  const others = get().myLikes.filter((id) => id !== trackId);
  set({ myLikes: liked ? [...others, trackId] : others });
}

export function setMyClashVote(battleId: string, trackId: string): void {
  const clash = get().soundclash;
  if (clash?.battleId === battleId) set({ soundclash: { ...clash, myVote: trackId } });
}

export function dismissBattleResult(): void {
  set({ lastBattle: null });
}

function applySnapshot(s: Snapshot, clientNowMs: number): void {
  set({
    loaded: true,
    stateVersion: s.stateVersion,
    status: s.status,
    nowPlaying: s.nowPlaying,
    queue: s.queue,
    segue: s.segue,
    aiFeed: s.aiFeed.slice(-FEED_LIMIT),
    participants: s.participants,
    myVotes: s.myVotes,
    settings: s.settings,
    host: s.host,
    tracks: s.tracks,
    sentiment: s.sentiment,
    moodHistory: [{ at: clientNowMs, score: s.sentiment.rollingScore }],
    myEnergyVote: s.myEnergyVote,
    myLikes: s.myLikes,
    chat: s.chat.slice(-CHAT_LIMIT),
    typing: {},
    soundclash: s.soundclash,
    lastBattle: null,
    clockOffsetMs: s.serverTime - clientNowMs,
    pendingVotes: {},
  });
}

function trackChanged(a: NowPlaying | null, b: NowPlaying | null): boolean {
  return a?.trackId !== b?.trackId || a?.startedAt !== b?.startedAt;
}

function learnTracks(message: ServerMessage): void {
  if (message.event === "lounge.state.snapshot") return;
  const extra = (message.payload as { tracks?: unknown }).tracks;
  if (typeof extra !== "object" || extra === null || Array.isArray(extra)) return;
  set({ tracks: { ...get().tracks, ...(extra as Record<string, TrackFacts>) } });
}

export function applyMessage(message: ServerMessage, clientNowMs: number): void {
  learnTracks(message);
  const room = get();
  switch (message.event) {
    case "lounge.state.snapshot":
      applySnapshot(message.payload, clientNowMs);
      return;

    case "lounge.queue.update": {
      const u = message.payload;
      if (u.stateVersion <= room.stateVersion) return;
      const ids = new Set(u.queue.map((q) => q.entryId));
      set({
        stateVersion: u.stateVersion,
        queue: u.queue,
        nowPlaying: u.nowPlaying,
        myVotes: room.myVotes.filter((id) => ids.has(id)),
        segue: trackChanged(room.nowPlaying, u.nowPlaying) ? null : room.segue,
        myLikes: trackChanged(room.nowPlaying, u.nowPlaying) ? [] : room.myLikes,
      });
      return;
    }

    case "lounge.nowplaying.update": {
      const n = message.payload;
      if (n.stateVersion < room.stateVersion) return;
      set({
        stateVersion: n.stateVersion,
        nowPlaying: n,
        segue: trackChanged(room.nowPlaying, n) ? null : room.segue,
        myLikes: trackChanged(room.nowPlaying, n) ? [] : room.myLikes,
      });
      return;
    }

    case "lounge.presence.update": {
      const p = message.payload;
      const others = room.participants.filter((x) => x.userId !== p.participantId);
      if (p.action === "left" || p.action === "removed") {
        set({ participants: others });
        return;
      }
      const known = room.participants.find((x) => x.userId === p.participantId);
      const next: Participant = {
        userId: p.participantId,
        displayName: p.displayName,
        loungeRole: p.loungeRole,
        muted: p.muted ?? known?.muted ?? false,
        connectionQuality: p.connectionQuality,
      };
      set({ participants: known ? room.participants.map((x) => (x === known ? next : x)) : [...others, next] });
      return;
    }

    case "lounge.segue.pending":
      set({ segue: message.payload });
      return;

    case "lounge.ai.dj_announcement":
      set({ aiFeed: [...room.aiFeed, message.payload].slice(-FEED_LIMIT) });
      return;

    case "lounge.host.status":
      set({ host: message.payload });
      return;

    case "lounge.settings.update":
      set({ settings: message.payload });
      return;

    case "lounge.system.message":
      set({ notice: message.payload });
      return;

    case "lounge.chat.message": {
      const m = message.payload;
      if (room.chat.some((x) => x.messageId === m.messageId)) return;
      const { [m.userId ?? ""]: _stopped, ...stillTyping } = room.typing;
      void _stopped;
      set({
        chat: [...room.chat, { ...m, reactions: m.reactions ?? {} }].slice(-CHAT_LIMIT),
        typing: stillTyping,
      });
      return;
    }

    case "lounge.chat.typing": {
      const t = message.payload;
      const { [t.userId]: _gone, ...rest } = room.typing;
      void _gone;
      set({ typing: t.isTyping ? { ...rest, [t.userId]: { name: t.displayName, until: clientNowMs + TYPING_MS } } : rest });
      return;
    }

    case "lounge.chat.reaction": {
      const r = message.payload;
      set({
        chat: room.chat.map((m) => {
          if (m.messageId !== r.messageId) return m;
          const { [r.emoji]: _old, ...others } = m.reactions;
          void _old;
          return { ...m, reactions: r.count > 0 ? { ...others, [r.emoji]: r.count } : others };
        }),
      });
      return;
    }

    case "lounge.sentiment.score":
      set({
        sentiment: message.payload,
        moodHistory: [...room.moodHistory, { at: clientNowMs, score: message.payload.rollingScore }].slice(-MOOD_POINTS),
      });
      return;

    case "lounge.soundclash.pending": {
      const challengers = message.payload.challengers;
      set({ soundclash: challengers.length > 0 ? { status: "collecting", challengers } : null });
      return;
    }

    case "lounge.soundclash.open": {
      const o = message.payload;
      set({
        lastBattle: null,
        soundclash: {
          status: "open",
          battleId: o.battleId,
          candidateTrackIds: o.candidates.map((c) => c.trackId),
          closesAt: o.closesAt,
          durationSeconds: o.durationSeconds,
          tallies: o.tallies,
          myVote: null,
          challengers: o.candidates,
        },
      });
      return;
    }

    case "lounge.soundclash.tally": {
      const t = message.payload;
      if (room.soundclash?.battleId === t.battleId) set({ soundclash: { ...room.soundclash, tallies: t.tallies } });
      return;
    }

    case "lounge.soundclash.tie": {
      const t = message.payload;
      if (room.soundclash?.battleId === t.battleId) {
        set({ soundclash: { ...room.soundclash, status: "tie", tiedTrackIds: t.tiedTrackIds, decideBy: t.decideBy } });
      }
      return;
    }

    case "lounge.soundclash.resolved": {
      const { entryId: _entry, ...result } = message.payload;
      void _entry;
      set({ soundclash: null, lastBattle: result });
      return;
    }

    case "lounge.ai.answer": {
      const a = message.payload;
      if (room.chat.some((x) => x.messageId === a.questionId)) return;
      const entry: ChatMessage = {
        messageId: a.questionId,
        type: "ai_answer",
        userId: null,
        displayName: "AI DJ",
        body: a.answer,
        sentimentBucket: null,
        tsSeconds: null,
        sentAt: a.ts,
        reactions: {},
        question: a.question,
        askedByName: a.askedByName,
        confidence: a.confidence,
        generator: a.generator,
        sourceEvents: a.sourceEvents,
      };
      set({ chat: [...room.chat, entry].slice(-CHAT_LIMIT) });
      return;
    }

    case "lounge.ack": {
      const a = message.payload;
      const pending = room.pendingVotes[a.clientMsgId];
      if (!pending) return;
      const { [a.clientMsgId]: _done, ...rest } = room.pendingVotes;
      void _done;
      const voted = a.voted ?? !pending.wasVoted;
      const others = room.myVotes.filter((id) => id !== pending.entryId);
      set({ pendingVotes: rest, myVotes: voted ? [...others, pending.entryId] : others });
      return;
    }

    case "lounge.error":
      rollbackVote(message.payload.clientMsgId);
      return;

    case "lounge.sync.pong":
      return;
  }
}

export function optimisticVote(clientMsgId: string, entryId: string): void {
  const room = get();
  const wasVoted = room.myVotes.includes(entryId);
  set({
    myVotes: wasVoted ? room.myVotes.filter((id) => id !== entryId) : [...room.myVotes, entryId],
    queue: room.queue.map((q) =>
      q.entryId === entryId ? { ...q, voteCount: Math.max(0, q.voteCount + (wasVoted ? -1 : 1)) } : q,
    ),
    pendingVotes: { ...room.pendingVotes, [clientMsgId]: { entryId, wasVoted } },
  });
}

export function rollbackVote(clientMsgId: string | null): void {
  if (clientMsgId === null) return;
  const room = get();
  const pending = room.pendingVotes[clientMsgId];
  if (!pending) return;
  const { [clientMsgId]: _gone, ...rest } = room.pendingVotes;
  void _gone;
  const others = room.myVotes.filter((id) => id !== pending.entryId);
  set({
    pendingVotes: rest,
    myVotes: pending.wasVoted ? [...others, pending.entryId] : others,
    queue: room.queue.map((q) =>
      q.entryId === pending.entryId
        ? { ...q, voteCount: Math.max(0, q.voteCount + (pending.wasVoted ? 1 : -1)) }
        : q,
    ),
  });
}
