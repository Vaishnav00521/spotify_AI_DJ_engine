import { passwordStrength } from "./strength";

const FILL = ["bg-raised", "bg-coral", "bg-amber", "bg-violet", "bg-cyan"] as const;

export function StrengthBar({ password }: { password: string }) {
  const strength = passwordStrength(password);
  if (password.length === 0) return null;
  return (
    <div className="space-y-1">
      <div
        role="meter"
        aria-label="Password strength"
        aria-valuemin={0}
        aria-valuemax={4}
        aria-valuenow={strength.score}
        aria-valuetext={strength.label}
        className="grid grid-cols-4 gap-1"
      >
        {[1, 2, 3, 4].map((segment) => (
          <span
            key={segment}
            className={`h-1.5 rounded-full transition-colors duration-300 ${segment <= strength.score ? FILL[strength.score] : "bg-raised"}`}
          />
        ))}
      </div>
      <p className="text-xs text-muted">Strength: {strength.label}</p>
    </div>
  );
}
