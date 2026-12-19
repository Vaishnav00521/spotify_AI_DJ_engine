import { useId, type InputHTMLAttributes, type ReactNode } from "react";

interface FieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  error?: string | undefined;
  hint?: ReactNode;
  floating?: boolean;
  trailing?: ReactNode;
}

const control =
  "min-h-11 w-full rounded-(--radius-control) border bg-bg px-3 text-text placeholder:text-faint";

export function Field({ label, error, hint, floating = false, trailing, className, ...input }: FieldProps) {
  const id = useId();
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-error` : null]
    .filter(Boolean)
    .join(" ");
  const messages = (
    <>
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {error && (
        <div className="error-reveal">
          <p id={`${id}-error`} role="alert" className="text-sm text-coral">
            {error}
          </p>
        </div>
      )}
    </>
  );

  if (floating) {
    return (
      <div className="space-y-1.5">
        <div className="relative">
          <input
            {...input}
            id={id}
            placeholder=" "
            aria-invalid={error ? true : undefined}
            aria-describedby={describedBy || undefined}
            className={`peer h-14 w-full rounded-(--radius-control) border bg-bg px-3 pb-1 pt-5 text-text transition-colors duration-120 focus:border-cyan ${trailing ? "pr-12" : ""} ${error ? "border-coral" : "border-control"} ${className ?? ""}`}
          />
          <label
            htmlFor={id}
            className="pointer-events-none absolute left-3 top-1.5 text-xs text-muted transition-all duration-120 peer-placeholder-shown:top-4 peer-placeholder-shown:text-base peer-focus:top-1.5 peer-focus:text-xs peer-focus:text-cyan"
          >
            {label}
          </label>
          <span
            aria-hidden="true"
            className="pointer-events-none absolute bottom-px left-2 right-2 h-0.5 origin-left scale-x-0 rounded-full bg-cyan transition-transform duration-300 ease-out peer-focus:scale-x-100"
          />
          {trailing && <div className="absolute right-1 top-1/2 -translate-y-1/2">{trailing}</div>}
        </div>
        {messages}
      </div>
    );
  }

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
      {messages}
    </div>
  );
}

export const buttonPrimary =
  "btn-sheen relative overflow-hidden min-h-11 rounded-(--radius-control) bg-violet px-5 text-sm font-semibold text-bg " +
  "transition-[transform,filter] duration-120 ease-out hover:brightness-110 active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60";
export const buttonSecondary =
  "min-h-11 rounded-(--radius-control) border border-control px-4 text-sm font-medium " +
  "transition-[transform,background-color] duration-120 ease-out hover:bg-raised active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-60";
