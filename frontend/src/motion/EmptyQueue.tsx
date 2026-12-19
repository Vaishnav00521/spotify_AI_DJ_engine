export function EmptyQueue({ size = 56 }: { size?: number }) {
  return (
    <svg aria-hidden="true" data-testid="empty-queue" width={size} height={size} viewBox="0 0 56 56" className="shrink-0 text-violet" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round">
      <rect x="6" y="9" width="44" height="9" rx="4.5" strokeOpacity="0.9" />
      <rect x="6" y="23.5" width="44" height="9" rx="4.5" strokeOpacity="0.55" className="queue-idle" />
      <rect x="6" y="38" width="44" height="9" rx="4.5" strokeOpacity="0.3" className="queue-idle queue-idle-late" />
      <path d="M13 11.5l5 2-5 2z" fill="var(--color-cyan)" stroke="var(--color-cyan)" />
    </svg>
  );
}
