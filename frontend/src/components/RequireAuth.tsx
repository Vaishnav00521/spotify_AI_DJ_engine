import { useEffect } from "react";
import { Navigate, useLocation } from "react-router";

import { PageTransition } from "../motion/PageTransition";
import { Skeleton } from "../motion/Skeleton";
import { useAuth } from "../state/auth";
import { AppHeader } from "./AppHeader";
import { PreviewHost } from "./tracks/PreviewHost";
import { StartLoungeHost } from "./StartLoungeHost";

export function safeDestination(from: unknown): string {
  if (typeof from !== "string") return "/";
  if (!from.startsWith("/") || from.startsWith("//") || from.startsWith("/\\")) return "/";
  return from;
}

export function PageSkeleton() {
  return (
    <main
      role="status"
      aria-label="Loading"
      className="mx-auto max-w-3xl space-y-4 px-5 py-12"
    >
      <Skeleton className="h-9 w-56 rounded" />
      <Skeleton className="h-32 rounded-(--radius-panel)" />
      <Skeleton className="h-32 rounded-(--radius-panel)" />
    </main>
  );
}

export default function RequireAuth() {
  const status = useAuth((s) => s.status);
  const bootstrap = useAuth((s) => s.bootstrap);
  const location = useLocation();

  useEffect(() => {
    if (status === "unknown") void bootstrap();
  }, [status, bootstrap]);

  if (status === "unknown") return <PageSkeleton />;
  if (status === "anonymous") {
    const from = `${location.pathname}${location.search}`;
    return <Navigate to="/login" replace state={{ from }} />;
  }
  return (
    <>
      <AppHeader />
      <PageTransition />
      <PreviewHost />
      <StartLoungeHost />
    </>
  );
}
