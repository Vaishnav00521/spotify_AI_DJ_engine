import type { ButtonHTMLAttributes, ReactNode } from "react";

import { buttonPrimary, buttonSecondary } from "../components/Field";
import { Equaliser } from "./Equaliser";

interface PressableProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "secondary";
  loading?: boolean;
  loadingText?: string;
  children: ReactNode;
}

export function Pressable({ variant = "primary", loading = false, loadingText, children, className = "", disabled, ...rest }: PressableProps) {
  const base = variant === "primary" ? buttonPrimary : buttonSecondary;
  return (
    <button
      {...rest}
      type={rest.type ?? "button"}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={`${base} ${className}`}
    >
      {loading ? (
        <span className="inline-flex items-center justify-center gap-3">
          <Equaliser moving bars={4} className="h-5" barClassName={variant === "primary" ? "bg-bg" : "bg-violet"} />
          <span className="sr-only">{loadingText ?? "Working"}</span>
        </span>
      ) : (
        children
      )}
    </button>
  );
}
