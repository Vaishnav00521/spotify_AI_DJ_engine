
export interface User {
  id: string;
  email: string;
  displayName: string;
  role: "listener" | "co_dj" | "host" | "admin";
  createdAt?: string | null;
}

export interface AuthResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  user: User;
}

export interface PasswordResetIssued {
  token: string;
  expiresAt: string;
  path: string;
}

export type LoungeRole = "listener" | "co_dj" | "host" | "admin";
export type AiVerbosity = "quiet" | "normal" | "chatty";

export interface Acoustic {
  bpm: number;
  camelotKey: string;
  energy: number;
  valence: number;
}

export interface Track {
  trackId: string;
  title: string;
  artist: string;
  durationSeconds: number;
  audioAssetUrl: string | null;
  coverAssetUrl?: string | null;
  acoustic: Acoustic;
}

export interface TrackDetail extends Track {
  artistBio: string;
}

export interface TimelineItem {
  id: string;
  ts: number;
  type: "sample_credit" | "trivia" | "glossary" | "artist_bio";
  text: string;
}

export interface AcousticProfile {
  trackId: string;
  title: string;
  artist: string;
  acoustic: Acoustic;
  timeline: TimelineItem[];
}

export interface CompatibleTrack extends Track {
  bpmDeltaPct: number;
  bpmRelation: "same" | "half_time" | "double_time";
  keyRelation: "identical" | "adjacent" | "relative";
}

export interface CompatiblePage {
  items: CompatibleTrack[];
  tolerancePct: number;
}

export interface LikeState {
  trackId: string;
  liked: boolean;
}

export interface LoungeSettingsPatch {
  vibeProfile?: string;
  maxParticipants?: number;
  bpmTolerancePct?: number;
  soundclashEnabled?: boolean;
  aiVerbosity?: AiVerbosity;
  segueApprovalRequired?: boolean;
}

export interface TrackPage {
  items: Track[];
  nextCursor: string | null;
}

export interface CreateLoungeRequest {
  seedTrackId: string;
  vibeProfile: string;
  maxParticipants: number;
  bpmTolerancePct: number;
  soundclashEnabled: boolean;
  aiVerbosity: AiVerbosity;
  segueApprovalRequired: boolean;
}

export interface LoungeCreated {
  loungeId: string;
  inviteCode: string;
  status: string;
  hostUserId: string;
  createdAt: string;
}

export interface JoinResult {
  loungeId: string;
  loungeRole: LoungeRole;
  status: string;
}

export interface Lounge {
  loungeId: string;
  inviteCode: string;
  vibeProfile: string;
  seedTrackId: string;
  currentTrackId: string | null;
  status: "scheduled" | "live" | "ended";
  maxParticipants: number;
  bpmTolerancePct: number;
  soundclashEnabled: boolean;
  aiVerbosity: AiVerbosity;
  segueApprovalRequired: boolean;
  locked: boolean;
  hostUserId: string;
  loungeRole: LoungeRole;
  participantCount: number;
  createdAt: string;
  startedAt: string | null;
  endedAt: string | null;
}

export interface ActiveLounge {
  loungeId: string;
  vibeProfile: string;
  loungeRole: LoungeRole;
  participantCount: number;
}

export interface PastLounge {
  loungeId: string;
  vibeProfile: string;
  loungeRole: LoungeRole;
  startedAt: string | null;
  endedAt: string | null;
}

export interface TasteProfile {
  sampleSize: number;
  bpmRange: { min: number; median: number; max: number };
  topKeys: { camelotKey: string; share: number }[];
  avgEnergy: number;
  avgValence: number;
}

export interface Dashboard {
  activeLounges: ActiveLounge[];
  pastLounges: PastLounge[];
  tasteProfile: TasteProfile | null;
}

export interface Recommendation {
  trackId: string;
  title: string;
  artist: string;
  score: number;
  reason: { type: "similar_to" | "co_listeners" | "popular"; text: string };
}

export interface Recommendations {
  modelVersion: string;
  strategy: "hybrid" | "content_only";
  items: Recommendation[];
}

export interface LoungeAnalytics {
  loungeId: string;
  status: string;
  durationSeconds: number;
  peakConcurrent: number;
  battlesHeld: number;
  aiQuestions: number;
  tracksPlayed: number;
  avgSentiment: number | null;
  sentimentTimeline: { ts: number; score: number; sampleSize: number }[];
  tracks?: Track[];
}

export interface ChatHistoryItem {
  messageId: string;
  type: string;
  userId: string | null;
  displayName: string | null;
  body: string;
  sentimentBucket: string | null;
  tsSeconds: number | null;
  sentAt: number;
  sourceEvents: string[];
}

export interface ChatPage {
  items: ChatHistoryItem[];
  hasMore: boolean;
}
