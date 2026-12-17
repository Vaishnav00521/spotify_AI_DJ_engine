export const MIN_PASSWORD = 10;
export const MAX_PASSWORD_BYTES = 72;

export interface Strength {
  score: 0 | 1 | 2 | 3 | 4;
  label: string;
}

export function passwordStrength(password: string): Strength {
  if (password.length === 0) return { score: 0, label: "" };
  if (new TextEncoder().encode(password).length > MAX_PASSWORD_BYTES) return { score: 0, label: "Too long" };
  if (password.length < MIN_PASSWORD) return { score: 1, label: "Too short" };
  let score = 2;
  if (password.length >= 14) score += 1;
  const mixed = /[a-z]/.test(password) && /[A-Z]/.test(password);
  const extra = /\d/.test(password) || /[^A-Za-z0-9]/.test(password);
  if (mixed && extra) score += 1;
  const capped = Math.min(score, 4) as 2 | 3 | 4;
  return { score: capped, label: capped === 2 ? "Fair" : capped === 3 ? "Good" : "Strong" };
}
