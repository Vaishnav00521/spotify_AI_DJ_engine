import { useCallback, useEffect, useState } from "react";

import { fetchHealth, type Health } from "../api/client";
import { Skeleton } from "../motion/Skeleton";

type HealthState =
  | { kind: "loading" }
  | { kind: "ready"; health: Health }
  | { kind: "unreachable" };

function useApiHealth() {
  const [state, setState] = useState<HealthState>({ kind: "loading" });

  const check = useCallback(async (signal?: AbortSignal) => {
    setState({ kind: "loading" });
    try {
      const health = await fetchHealth(signal);
      setState({ kind: "ready", health });
    } catch {
      if (!signal?.aborted) setState({ kind: "unreachable" });
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void check(controller.signal);
    return () => controller.abort();
  }, [check]);

  return { state, retry: () => void check() };
}

export default function StatusPanel() {
  const { state, retry } = useApiHealth();

  return (
    <section
      aria-labelledby="status-heading"
      className="rounded-(--radius-panel) bg-surface p-5 text-left"
    >
      <h2 id="status-heading" className="mb-3 text-sm font-medium text-muted">
        System status
      </h2>

      {state.kind === "loading" && (
        <div role="status" aria-label="Checking the API" className="space-y-2">
          <Skeleton className="h-5 w-48 rounded" />
          <Skeleton className="h-5 w-36 rounded" />
        </div>
      )}

      {state.kind === "ready" && (
        <dl className="space-y-1 font-mono text-sm" role="status">
          <div className="flex justify-between gap-6">
            <dt className="text-muted">API</dt>
            <dd className={state.health.status === "ok" ? "text-cyan" : "text-amber"}>
              {state.health.status === "ok" ? "● online" : "▲ degraded"}
            </dd>
          </div>
          <div className="flex justify-between gap-6">
            <dt className="text-muted">Database</dt>
            <dd className={state.health.db === "ok" ? "text-cyan" : "text-coral"}>
              {state.health.db === "ok" ? "● connected" : "■ unreachable"}
            </dd>
          </div>
        </dl>
      )}

      {state.kind === "unreachable" && (
        <div role="alert" className="space-y-3">
          <p className="text-sm">
            Can&apos;t reach the API. Check that the backend is running, then try again.
          </p>
          <button
            type="button"
            onClick={retry}
            className="min-h-11 rounded-(--radius-control) border border-control px-4 text-sm font-medium hover:bg-raised"
          >
            Try again
          </button>
        </div>
      )}
    </section>
  );
}
