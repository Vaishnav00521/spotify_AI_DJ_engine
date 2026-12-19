
import type { LoungeRole } from "../api/types";

export type Phase = "playing" | "outro" | "awaiting_selection";
export type HostState = "connected" | "host_disconnected" | "frozen" | "promoted";
export type SelectionSource = "ai" | "host_pin" | "host_override" | "battle";

export interface Envelope {
  event: string;
  loungeId: string | null;
  payload: Record<string, unknown>;
  ts: number | null;
  clientMsgId: string | null;
}

export interface TrackFacts {
  title: string;
  artist: string;
  durationSeconds: number;
  audioUrl: string | null;
  coverUrl?: string | null;
  acoustic: { bpm: number; camelotKey: string; energy: number; valence: number };
}

export interface QueueItem {
  entryId: string;
  trackId: string;
  position: number;
  voteCount: number;
  pinned: boolean;
  compatible: boolean;
}

export interface NowPlaying {
  trackId: string;
  startedAt: number;
  durationSeconds: number;
  currentTs: number;
  phase: Phase;
  stateVersion: number;
}

export interface MatchReason {
  bpmDeltaPct: number;
  camelotRelation: string;
  energyFit: number;
  bpmRelation: string;
  score: number;
}

export interface SegueInfo {
  selectedTrackId: string;
  selectionSource: SelectionSource | null;
  matchReason: MatchReason | null;
  transitionScript: string | null;
  generator: string | null;
  approved: boolean;
  needsApproval: boolean;
  autoApprovesAt: number | null;
}

export interface Announcement {
  text: string;
  relatedTrackId: string;
  sourceEvents: string[];
  generator: string | null;
  matchReason: MatchReason | null;
  selectionSource: SelectionSource | null;
  ts: number;
}

export interface Participant {
  userId: string;
  displayName: string;
  loungeRole: LoungeRole;
  muted: boolean;
  connectionQuality: "good" | "fair" | "poor" | "lost";
}

export type MoodBucket = "positive" | "neutral" | "negative";
export type Confidence = "grounded" | "partial" | "no_data";

export interface ChatMessage {
  messageId: string;
  type: "chat" | "ai_answer" | "system" | "dj_announcement";
  userId: string | null;
  displayName: string | null;
  body: string;
  sentimentBucket: MoodBucket | null;
  tsSeconds: number | null;
  sentAt: number;
  reactions: Record<string, number>;
  question?: string;
  askedByName?: string;
  confidence?: Confidence;
  generator?: string;
  sourceEvents?: string[];
}

export interface Sentiment {
  rollingScore: number;
  windowSeconds: number;
  sampleSize: number;
  trend: number;
}

export interface Challenger {
  trackId: string;
  submittedBy: string | null;
  displayName: string;
}

export interface Soundclash {
  status: "collecting" | "open" | "tie";
  battleId?: string;
  candidateTrackIds?: string[];
  closesAt?: number;
  durationSeconds?: number;
  tallies?: Record<string, number>;
  myVote?: string | null;
  tiedTrackIds?: string[];
  decideBy?: number;
  challengers: Challenger[];
}

export interface BattleResult {
  battleId: string;
  winnerTrackId: string;
  tallies: Record<string, number>;
  totalVotes: number;
  tieBrokenBy: "host" | "ai" | null;
}

export interface RoomSettings {
  soundclashEnabled: boolean;
  segueApprovalRequired: boolean;
  locked: boolean;
  aiVerbosity: "quiet" | "normal" | "chatty";
  bpmTolerancePct: number;
}

export interface HostInfo {
  state: HostState;
  hostId: string | null;
  graceEndsAt?: number;
}

export interface Snapshot {
  stateVersion: number;
  status: string;
  nowPlaying: NowPlaying | null;
  queue: QueueItem[];
  segue: SegueInfo | null;
  aiFeed: Announcement[];
  participants: Participant[];
  myVotes: string[];
  myEnergyVote: "up" | "down" | null;
  myLikes: string[];
  sentiment: Sentiment;
  chat: ChatMessage[];
  soundclash: Soundclash | null;
  settings: RoomSettings;
  host: HostInfo;
  tracks: Record<string, TrackFacts>;
  serverTime: number;
}

export interface QueueUpdate {
  queue: QueueItem[];
  nowPlaying: NowPlaying | null;
  reason: string;
  stateVersion: number;
  tracks?: Record<string, TrackFacts>;
}

export interface PresenceUpdate {
  participantId: string;
  displayName: string;
  action: string;
  participantCount: number;
  connectionQuality: Participant["connectionQuality"];
  loungeRole: LoungeRole;
  muted?: boolean;
}

export interface AiAnswer {
  questionId: string;
  question: string;
  askedBy: string;
  askedByName: string;
  answer: string;
  confidence: Confidence;
  sourceEvents: string[];
  generator: string;
  ts: number;
}

export interface ClashOpened {
  battleId: string;
  openedBy: string;
  durationSeconds: number;
  closesAt: number;
  candidates: Challenger[];
  tallies: Record<string, number>;
}

export interface SystemMessage {
  code: string;
  text: string;
}

export interface AckPayload {
  clientMsgId: string;
  duplicate?: boolean;
  voted?: boolean;
  entryId?: string;
  messageId?: string;
  questionId?: string;
  energyVote?: "up" | "down" | null;
  liked?: boolean;
  votedFor?: string;
  battleId?: string;
  durationSeconds?: number;
}

export interface ErrorPayload {
  clientMsgId: string | null;
  code: string;
  message: string;
}

export type ServerMessage =
  | { event: "lounge.state.snapshot"; payload: Snapshot }
  | { event: "lounge.queue.update"; payload: QueueUpdate }
  | { event: "lounge.nowplaying.update"; payload: NowPlaying }
  | { event: "lounge.presence.update"; payload: PresenceUpdate }
  | { event: "lounge.segue.pending"; payload: SegueInfo }
  | { event: "lounge.ai.dj_announcement"; payload: Announcement }
  | { event: "lounge.host.status"; payload: HostInfo }
  | { event: "lounge.settings.update"; payload: RoomSettings }
  | { event: "lounge.system.message"; payload: SystemMessage }
  | { event: "lounge.chat.message"; payload: Omit<ChatMessage, "reactions"> & { reactions?: Record<string, number> } }
  | { event: "lounge.chat.typing"; payload: { userId: string; displayName: string; isTyping: boolean } }
  | { event: "lounge.chat.reaction"; payload: { messageId: string; emoji: string; count: number; userId: string; on: boolean } }
  | { event: "lounge.sentiment.score"; payload: Sentiment }
  | { event: "lounge.soundclash.pending"; payload: { challengers: Challenger[] } }
  | { event: "lounge.soundclash.open"; payload: ClashOpened }
  | { event: "lounge.soundclash.tally"; payload: { battleId: string; tallies: Record<string, number>; totalVotes: number } }
  | { event: "lounge.soundclash.tie"; payload: { battleId: string; tiedTrackIds: string[]; decideBy: number } }
  | { event: "lounge.soundclash.resolved"; payload: BattleResult & { entryId: string } }
  | { event: "lounge.ai.answer"; payload: AiAnswer }
  | { event: "lounge.ack"; payload: AckPayload }
  | { event: "lounge.error"; payload: ErrorPayload }
  | { event: "lounge.sync.pong"; payload: { clientSentAt: number; serverReceivedAt: number } };

const isRecord = (v: unknown): v is Record<string, unknown> =>
  typeof v === "object" && v !== null && !Array.isArray(v);

export function parseServerMessage(raw: string): ServerMessage | null {
  let data: unknown;
  try {
    data = JSON.parse(raw);
  } catch {
    return null;
  }
  if (!isRecord(data) || typeof data.event !== "string" || !isRecord(data.payload)) return null;
  const p = data.payload;
  switch (data.event) {
    case "lounge.state.snapshot":
      if (typeof p.stateVersion !== "number" || !Array.isArray(p.queue) || !isRecord(p.tracks)) return null;
      return { event: data.event, payload: p as unknown as Snapshot };
    case "lounge.queue.update":
      if (typeof p.stateVersion !== "number" || !Array.isArray(p.queue)) return null;
      return { event: data.event, payload: p as unknown as QueueUpdate };
    case "lounge.nowplaying.update":
      if (typeof p.trackId !== "string" || typeof p.startedAt !== "number") return null;
      return { event: data.event, payload: p as unknown as NowPlaying };
    case "lounge.presence.update":
      if (typeof p.participantId !== "string") return null;
      return { event: data.event, payload: p as unknown as PresenceUpdate };
    case "lounge.segue.pending":
      if (typeof p.selectedTrackId !== "string") return null;
      return { event: data.event, payload: p as unknown as SegueInfo };
    case "lounge.ai.dj_announcement":
      if (typeof p.text !== "string") return null;
      return { event: data.event, payload: p as unknown as Announcement };
    case "lounge.host.status":
      if (typeof p.state !== "string") return null;
      return { event: data.event, payload: p as unknown as HostInfo };
    case "lounge.settings.update":
      return { event: data.event, payload: p as unknown as RoomSettings };
    case "lounge.system.message":
      if (typeof p.code !== "string" || typeof p.text !== "string") return null;
      return { event: data.event, payload: p as unknown as SystemMessage };
    case "lounge.chat.message":
      if (typeof p.messageId !== "string" || typeof p.body !== "string") return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.chat.message" }>["payload"] };
    case "lounge.chat.typing":
      if (typeof p.userId !== "string" || typeof p.isTyping !== "boolean") return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.chat.typing" }>["payload"] };
    case "lounge.chat.reaction":
      if (typeof p.messageId !== "string" || typeof p.emoji !== "string" || typeof p.count !== "number") return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.chat.reaction" }>["payload"] };
    case "lounge.sentiment.score":
      if (typeof p.rollingScore !== "number" || typeof p.trend !== "number") return null;
      return { event: data.event, payload: p as unknown as Sentiment };
    case "lounge.soundclash.pending":
      if (!Array.isArray(p.challengers)) return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.soundclash.pending" }>["payload"] };
    case "lounge.soundclash.open":
      if (typeof p.battleId !== "string" || !Array.isArray(p.candidates) || typeof p.closesAt !== "number") return null;
      return { event: data.event, payload: p as unknown as ClashOpened };
    case "lounge.soundclash.tally":
      if (typeof p.battleId !== "string" || !isRecord(p.tallies)) return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.soundclash.tally" }>["payload"] };
    case "lounge.soundclash.tie":
      if (typeof p.battleId !== "string" || !Array.isArray(p.tiedTrackIds)) return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.soundclash.tie" }>["payload"] };
    case "lounge.soundclash.resolved":
      if (typeof p.battleId !== "string" || typeof p.winnerTrackId !== "string") return null;
      return { event: data.event, payload: p as unknown as Extract<ServerMessage, { event: "lounge.soundclash.resolved" }>["payload"] };
    case "lounge.ai.answer":
      if (typeof p.questionId !== "string" || typeof p.answer !== "string") return null;
      return { event: data.event, payload: p as unknown as AiAnswer };
    case "lounge.ack":
      if (typeof p.clientMsgId !== "string") return null;
      return { event: data.event, payload: p as unknown as AckPayload };
    case "lounge.error":
      if (typeof p.code !== "string") return null;
      return { event: data.event, payload: p as unknown as ErrorPayload };
    case "lounge.sync.pong":
      if (typeof p.clientSentAt !== "number" || typeof p.serverReceivedAt !== "number") return null;
      return {
        event: data.event,
        payload: { clientSentAt: p.clientSentAt, serverReceivedAt: p.serverReceivedAt },
      };
    default:
      return null;
  }
}

export const CLOSE = {
  replaced: 4000,
  unauthenticated: 4401,
  forbidden: 4403,
  conflict: 4409,
  ended: 4410,
  overloaded: 1013,
} as const;
