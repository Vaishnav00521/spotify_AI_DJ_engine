export function EmptyRecord({ size = 72 }: { size?: number }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 72 72" className="shrink-0 text-violet" fill="none" stroke="currentColor" strokeWidth="1.4">
      <g className="record-spin">
        <circle cx="36" cy="36" r="32" strokeOpacity="0.9" />
        <circle cx="36" cy="36" r="26" strokeOpacity="0.35" />
        <circle cx="36" cy="36" r="21" strokeOpacity="0.25" />
        <circle cx="36" cy="36" r="16" strokeOpacity="0.2" />
        <path d="M36 4a32 32 0 0 1 22 9" stroke="var(--color-cyan)" strokeWidth="2.4" strokeLinecap="round" />
        <circle cx="36" cy="36" r="9" fill="var(--color-raised)" stroke="var(--color-cyan)" strokeOpacity="0.8" />
      </g>
      <circle cx="36" cy="36" r="2" fill="currentColor" stroke="none" />
    </svg>
  );
}
