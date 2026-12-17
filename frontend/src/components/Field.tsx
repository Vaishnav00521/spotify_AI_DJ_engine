import { useId, type InputHTMLAttributes, type ReactNode } from "react";

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  error?: string | undefined;
  hint?: ReactNode;
}

const control =
  "min-h-11 w-full rounded-(--radius-control) border bg-bg px-3 text-text placeholder:text-faint";

export function Field({ label, error, hint, className, ...input }: FieldProps) {
  const id = useId();
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-error` : null]
    .filter(Boolean)
    .join(" ");
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <input
        {...input}
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={`${control} ${error ? "border-coral" : "border-control"} ${className ?? ""}`}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-sm text-coral">
          {error}
        </p>
      )}
    </div>
  );
}

export const buttonPrimary =
  "min-h-11 rounded-(--radius-control) bg-violet px-5 text-sm font-semibold text-bg " +
  "hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-60";
export const buttonSecondary =
  "min-h-11 rounded-(--radius-control) border border-control px-4 text-sm font-medium " +
  "hover:bg-raised disabled:cursor-not-allowed disabled:opacity-60";
