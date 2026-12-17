const KEY = "aidj.entered";
const WINDOW_MS = 5 * 60 * 1000;

export function shouldPlayEntrance(now = Date.now()): boolean {
  try {
    const stored = window.sessionStorage.getItem(KEY);
    if (stored && now - Number(stored) < WINDOW_MS) return false;
  } catch {
    return true;
  }
  return true;
}

export function markEntered(now = Date.now()): void {
  try {
    window.sessionStorage.setItem(KEY, String(now));
  } catch {
    return;
  }
}
