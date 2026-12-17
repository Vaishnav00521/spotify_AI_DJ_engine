const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export interface Health {
  status: "ok" | "degraded";
  db: "ok" | "unreachable";
}

export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const response = await fetch(`${API_URL}/api/v1/health`, signal ? { signal } : undefined);
  const body: unknown = await response.json().catch(() => null);
  if (
    typeof body === "object" &&
    body !== null &&
    "status" in body &&
    (body.status === "ok" || body.status === "degraded") &&
    "db" in body &&
    (body.db === "ok" || body.db === "unreachable")
  ) {
    return { status: body.status, db: body.db };
  }
  throw new Error("Unexpected response from the API");
}
