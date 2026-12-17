import { request, setAccessToken } from "./http";
import type {
  AuthResponse,
  CreateLoungeRequest,
  Dashboard,
  JoinResult,
  Lounge,
  LoungeAnalytics,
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
