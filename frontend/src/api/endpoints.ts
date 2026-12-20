import { request, setAccessToken } from "./http";
import type {
  AcousticProfile,
  CompatiblePage,
  LikeState,
  LoungeSettingsPatch,
  TrackDetail,
  AuthResponse,
  CreateLoungeRequest,
  Dashboard,
  JoinResult,
  Lounge,
  LoungeAnalytics,
  PasswordResetIssued,
  LoungeCreated,
  ChatPage,
  Recommendations,
  Track,
  TrackPage,
  User,
} from "./types";

async function establish(session: AuthResponse): Promise<AuthResponse> {
  setAccessToken(session.accessToken);
  return session;
}

export async function register(
  email: string,
  password: string,
  displayName: string,
): Promise<AuthResponse> {
  const session = await request<AuthResponse>("/auth/register", {
    method: "POST",
    json: { email, password, displayName },
    auth: false,
  });
  return establish(session);
}

export async function login(email: string, password: string): Promise<AuthResponse> {
  const session = await request<AuthResponse>("/auth/login", {
    method: "POST",
    form: { username: email, password },
    auth: false,
  });
  return establish(session);
}

export async function logout(): Promise<void> {
  try {
    await request<void>("/auth/logout", { method: "POST", auth: false });
  } finally {
    setAccessToken(null);
  }
}

export const redeemPasswordReset = (token: string, newPassword: string) =>
  request<void>("/auth/password-reset", { method: "POST", json: { token, newPassword }, auth: false });

export const issuePasswordReset = (email: string) =>
  request<PasswordResetIssued>("/admin/password-resets", { method: "POST", json: { email } });

export const fetchMe = () => request<User>("/users/me");
export const fetchDashboard = () => request<Dashboard>("/users/me/dashboard");

export const listTracks = (limit = 100, signal?: AbortSignal) =>
  request<TrackPage>(`/tracks?limit=${limit}`, signal ? { signal } : {});

export const createLounge = (body: CreateLoungeRequest) =>
  request<LoungeCreated>("/lounges", { method: "POST", json: body });

export const joinLounge = (inviteCode: string) =>
  request<JoinResult>("/lounges/join", { method: "POST", json: { inviteCode } });

export const fetchLounge = (loungeId: string, signal?: AbortSignal) =>
  request<Lounge>(`/lounges/${encodeURIComponent(loungeId)}`, signal ? { signal } : {});

export const startLounge = (loungeId: string) =>
  request<{ status: string }>(`/lounges/${encodeURIComponent(loungeId)}/start`, { method: "POST" });

export const endLounge = (loungeId: string) =>
  request<{ status: string }>(`/lounges/${encodeURIComponent(loungeId)}/end`, { method: "POST" });

export const fetchChatHistory = (loungeId: string, before: string, limit = 50) =>
  request<ChatPage>(
    `/lounges/${encodeURIComponent(loungeId)}/chat?before=${encodeURIComponent(before)}&limit=${limit}`,
  );

export const fetchAnalytics = (loungeId: string, signal?: AbortSignal) =>
  request<LoungeAnalytics>(`/analytics/lounges/${encodeURIComponent(loungeId)}`, signal ? { signal } : {});

export const fetchRecommendations = (limit = 6, signal?: AbortSignal) =>
  request<Recommendations>(`/recommendations/me?limit=${limit}`, signal ? { signal } : {});

export const retrainRecommender = () =>
  request<{ status: string }>("/admin/recommender/retrain", { method: "POST" });

export const replaceAcousticProfile = (trackId: string, acoustic: Track["acoustic"]) =>
  request<Track["acoustic"]>(`/admin/tracks/${encodeURIComponent(trackId)}/acoustic-profile`, {
    method: "PUT",
    json: acoustic,
  });

export interface NewTrackInput {
  title: string;
  artist: string;
  durationSeconds: number;
  acoustic: Track["acoustic"];
  artistBio: string;
}

export const createTrack = (input: NewTrackInput) =>
  request<Track>("/admin/tracks", { method: "POST", json: input });

export const uploadTrackAudio = (trackId: string, file: File) => {
  const multipart = new FormData();
  multipart.append("file", file);
  return request<{ audioAssetUrl: string }>(`/admin/tracks/${encodeURIComponent(trackId)}/audio`, {
    method: "POST",
    multipart,
  });
};

export const uploadTrackCover = (trackId: string, file: File) => {
  const multipart = new FormData();
  multipart.append("file", file);
  return request<{ coverAssetUrl: string }>(`/admin/tracks/${encodeURIComponent(trackId)}/cover`, {
    method: "POST",
    multipart,
  });
};

export const removeTrackCover = (trackId: string) =>
  request<void>(`/admin/tracks/${encodeURIComponent(trackId)}/cover`, { method: "DELETE" });

export interface TimelineInput {
  ts: number;
  type: "sample_credit" | "trivia" | "glossary" | "artist_bio";
  text: string;
}

export const addTimelineEntry = (trackId: string, entry: TimelineInput) =>
  request<{ id: string }>(`/admin/tracks/${encodeURIComponent(trackId)}/timeline`, {
    method: "POST",
    json: entry,
  });

export interface TrackQuery {
  q?: string;
  bpmMin?: number;
  bpmMax?: number;
  keys?: string[];
  energyMin?: number;
  energyMax?: number;
  limit?: number;
  cursor?: string | null;
}

export function trackQueryString(query: TrackQuery): string {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.bpmMin !== undefined) params.set("bpmMin", String(query.bpmMin));
  if (query.bpmMax !== undefined) params.set("bpmMax", String(query.bpmMax));
  for (const key of query.keys ?? []) params.append("key", key);
  if (query.energyMin !== undefined) params.set("energyMin", String(query.energyMin));
  if (query.energyMax !== undefined) params.set("energyMax", String(query.energyMax));
  params.set("limit", String(query.limit ?? 24));
  if (query.cursor) params.set("cursor", query.cursor);
  return params.toString();
}

export const searchTracks = (query: TrackQuery, signal?: AbortSignal) =>
  request<TrackPage>(`/tracks?${trackQueryString(query)}`, signal ? { signal } : {});

export const fetchTrack = (trackId: string, signal?: AbortSignal) =>
  request<TrackDetail>(`/tracks/${encodeURIComponent(trackId)}`, signal ? { signal } : {});

export const fetchTrackProfile = (trackId: string, signal?: AbortSignal) =>
  request<AcousticProfile>(`/tracks/${encodeURIComponent(trackId)}/acoustic-profile`, signal ? { signal } : {});

export const fetchCompatible = (trackId: string, limit = 12, signal?: AbortSignal) =>
  request<CompatiblePage>(`/tracks/${encodeURIComponent(trackId)}/compatible?limit=${limit}`, signal ? { signal } : {});

export const likeTrack = (trackId: string) =>
  request<LikeState>(`/tracks/${encodeURIComponent(trackId)}/like`, { method: "PUT" });

export const unlikeTrack = (trackId: string) =>
  request<LikeState>(`/tracks/${encodeURIComponent(trackId)}/like`, { method: "DELETE" });

export const fetchLikes = (signal?: AbortSignal) =>
  request<{ items: Track[] }>("/users/me/likes", signal ? { signal } : {});

export const updateProfile = (displayName: string) =>
  request<User>("/users/me", { method: "PATCH", json: { displayName } });

export const updateLoungeSettings = (loungeId: string, body: LoungeSettingsPatch) =>
  request<Lounge>(`/lounges/${encodeURIComponent(loungeId)}/settings`, { method: "PATCH", json: body });

export const deleteTrack = (trackId: string) =>
  request<{ trackId: string; removedInteractions: number }>(`/admin/tracks/${encodeURIComponent(trackId)}`, { method: "DELETE" });
