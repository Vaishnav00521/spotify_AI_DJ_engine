import type { ReactNode } from "react";

import { libraryHref } from "../pages/library";
import type { TrackQuery } from "../api/endpoints";

const base = "underline decoration-violet/60 underline-offset-4 transition-colors hover:text-violet focus-visible:outline-2 focus-visible:outline-cyan";

export function NewTabLink({
  href,
  label,
  children,
  className = "",
}: {
  href: string;
  label: string;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" aria-label={`${label} (opens in a new tab)`} className={`${base} ${className}`}>
      {children ?? label}
    </a>
  );
}

export function TrackLink({ trackId, title, className = "" }: { trackId: string; title: string; className?: string }) {
  return <NewTabLink href={`/tracks/${encodeURIComponent(trackId)}`} label={title} className={className} />;
}

export function LibraryLink({ query, label, children, className = "" }: { query: TrackQuery; label: string; children?: ReactNode; className?: string }) {
  return (
    <NewTabLink href={libraryHref(query)} label={label} className={className}>
      {children}
    </NewTabLink>
  );
}
