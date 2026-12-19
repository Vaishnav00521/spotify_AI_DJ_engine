import { vi } from "vitest";

import { setAccessToken } from "../api/http";
import { useAuth } from "../state/auth";

export interface RecordedCall {
  method: string;
  path: string;
  query: URLSearchParams;
  json: unknown;
  form: Record<string, string> | null;
  multipart: FormData | null;
  headers: Headers;
}

type Reply = Response | { status?: number; json?: unknown; headers?: Record<string, string> };
type Handler = (call: RecordedCall) => Reply | Promise<Reply>;

const toResponse = (reply: Reply): Response => {
  if (reply instanceof Response) return reply;
  const status = reply.status ?? 200;
  const headers = { "Content-Type": "application/json", ...reply.headers };
  return new Response(status === 204 ? null : JSON.stringify(reply.json ?? {}), { status, headers });
};

export function mockApi(routes: Record<string, Handler>) {
  const calls: RecordedCall[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input.toString());
    const method = (init?.method ?? "GET").toUpperCase();
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const body = init?.body;
    const call: RecordedCall = {
      method,
      path,
      query: url.searchParams,
      json: typeof body === "string" ? (JSON.parse(body) as unknown) : null,
      form: body instanceof URLSearchParams ? Object.fromEntries(body) : null,
      multipart: body instanceof FormData ? body : null,
      headers: new Headers(init?.headers),
    };
    calls.push(call);
    const handler = routes[`${method} ${path}`];
    if (!handler) throw new Error(`Unmocked request: ${method} ${path}`);
    return toResponse(await handler(call));
  });
  vi.stubGlobal("fetch", fn);
  return { fn, calls, count: (key: string) => calls.filter((c) => `${c.method} ${c.path}` === key).length };
}

export const apiError = (status: number, code: string, message: string, fields?: Record<string, string>) => ({
  status,
  json: { error: { code, message, details: fields ? { fields } : {} } },
});

export const USER = {
  id: "0b0e0000-0000-0000-0000-000000000001",
  email: "robin@example.com",
  displayName: "Robin",
  role: "listener",
};

export const session = (overrides: Record<string, unknown> = {}) => ({
  accessToken: "access-token-1",
  tokenType: "bearer",
  expiresIn: 900,
  user: USER,
  ...overrides,
});

export const emptyDashboard = { activeLounges: [], pastLounges: [], tasteProfile: null };

export function resetAuth() {
  setAccessToken(null);
  useAuth.setState({ status: "unknown", user: null });
}

export function trackFixture(
  trackId: string,
  title: string,
  artist: string,
  over: Partial<{ audioAssetUrl: string | null; coverAssetUrl: string | null; bpm: number; camelotKey: string; energy: number; valence: number; durationSeconds: number }> = {},
) {
  return {
    trackId,
    title,
    artist,
    durationSeconds: over.durationSeconds ?? 200,
    audioAssetUrl: over.audioAssetUrl === undefined ? null : over.audioAssetUrl,
    ...(over.coverAssetUrl === undefined ? {} : { coverAssetUrl: over.coverAssetUrl }),
    acoustic: {
      bpm: over.bpm ?? 124,
      camelotKey: over.camelotKey ?? "8A",
      energy: over.energy ?? 0.78,
      valence: over.valence ?? 0.65,
    },
  };
}

export const catalogue = (...tracks: ReturnType<typeof trackFixture>[]) => ({
  "GET /tracks": () => ({ json: { items: tracks, nextCursor: null } }),
});
