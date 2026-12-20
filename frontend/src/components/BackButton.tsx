import { useLocation, useNavigate } from "react-router";

export function useCanGoBack(): boolean {
  const { key } = useLocation();
  const index: unknown = window.history.state?.idx;
  return typeof index === "number" ? index > 0 : key !== "default";
}

export function BackButton({ className = "" }: { className?: string }) {
  const navigate = useNavigate();
  const can = useCanGoBack();
  return (
    <button
      type="button"
      aria-label="Go back"
      title={can ? "Go back" : "Nothing to go back to"}
      disabled={!can}
      onClick={() => navigate(-1)}
      className={`inline-flex min-h-11 items-center gap-2 rounded-(--radius-control) px-3 text-sm font-medium text-muted transition-colors hover:bg-raised hover:text-text active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent disabled:hover:text-muted ${className}`}
    >
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <path d="M15 5l-7 7 7 7" />
      </svg>
      <span>Back</span>
    </button>
  );
}
