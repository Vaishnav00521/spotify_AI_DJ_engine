
import type { NowPlaying } from "./protocol";

export const DRIFT_LIMIT_SECONDS = 0.75;
export const OUTRO_SECONDS = 20;

export function expectedPosition(now: NowPlaying, clientNowMs: number, clockOffsetMs: number): number {
  const serverNow = clientNowMs + clockOffsetMs;
  const seconds = (serverNow - now.startedAt) / 1000;
  return Math.min(Math.max(seconds, 0), now.durationSeconds);
}

export function needsSeek(audioSeconds: number, expectedSeconds: number): boolean {
  return Math.abs(audioSeconds - expectedSeconds) > DRIFT_LIMIT_SECONDS;
}

export function inOutro(now: NowPlaying, position: number): boolean {
  return now.phase === "outro" || now.durationSeconds - position <= OUTRO_SECONDS;
}

export function formatClock(seconds: number): string {
  const whole = Math.max(0, Math.floor(seconds));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}
