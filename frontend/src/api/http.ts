import { beginActivity, endActivity } from "../motion/activity";
import type { AuthResponse } from "./types";

const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fields: Record<string, string>;
  readonly retryAfter: number | null;

  constructor(
    status: number,
    code: string,
    message: string,
    fields: Record<string, string> = {},
    retryAfter: number | null = null,
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fields = fields;
    this.retryAfter = retryAfter;
  }
}

let accessToken: string | null = null;
type SessionListener = (session: AuthResponse | null) => void;
const listeners = new Set<SessionListener>();

export const mediaUrl = (path: string): string => new URL(path, API_URL).href;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

export function onSessionChange(listener: SessionListener): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(session: AuthResponse | null): void {
  for (const listener of listeners) listener(session);
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

async function toApiError(response: Response): Promise<ApiError> {
  const body: unknown = await response.json().catch(() => null);
  const error = isRecord(body) && isRecord(body.error) ? body.error : null;
  const code = typeof error?.code === "string" ? error.code : "ERROR";
  const message =
    typeof error?.message === "string" ? error.message : "Something went wrong. Try again.";
  const fields: Record<string, string> = {};
  const rawFields = isRecord(error?.details) ? error.details.fields : null;
  if (isRecord(rawFields)) {
    for (const [name, text] of Object.entries(rawFields)) {
      if (typeof text === "string") fields[name] = text;
    }
  }
  const header = response.headers.get("Retry-After");
  return new ApiError(response.status, code, message, fields, header ? Number(header) : null);
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  json?: unknown;
  form?: Record<string, string>;
  multipart?: FormData;
  auth?: boolean;
  signal?: AbortSignal;
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {};
  let body: BodyInit | undefined;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  } else if (options.form) {
    body = new URLSearchParams(options.form);
  } else if (options.multipart) {
    body = options.multipart;
  }
  if (options.auth !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  beginActivity();
  try {
    return await fetch(`${API_URL}/api/v1${path}`, {
      method: options.method ?? "GET",
      headers,
      body: body ?? null,
      credentials: "include",
      signal: options.signal ?? null,
    });
  } catch (cause) {
    if (cause instanceof DOMException && cause.name === "AbortError") throw cause;
    throw new ApiError(0, "NETWORK", "Can't reach the server. Check your connection and try again.");
  } finally {
    endActivity();
  }
}

let inflightRefresh: Promise<AuthResponse | null> | null = null;

export function refreshSession(): Promise<AuthResponse | null> {
  inflightRefresh ??= (async () => {
    const run = async (): Promise<AuthResponse | null> => {
      const response = await send("/auth/refresh", { method: "POST", auth: false });
      if (!response.ok) {
        setAccessToken(null);
        emit(null);
        return null;
      }
      const session = (await response.json()) as AuthResponse;
      setAccessToken(session.accessToken);
      emit(session);
      return session;
    };
    try {
      return typeof navigator !== "undefined" && "locks" in navigator
        ? await navigator.locks.request("aidj-refresh", run)
        : await run();
    } catch {
      return null;
    } finally {
      inflightRefresh = null;
    }
  })();
  return inflightRefresh;
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  let response = await send(path, options);
  if (response.status === 401 && options.auth !== false) {
    const session = await refreshSession();
    if (session) response = await send(path, options);
  }
  if (!response.ok) throw await toApiError(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
