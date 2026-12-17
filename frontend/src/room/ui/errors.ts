import { RoomError } from "../client";

const TEXT: Record<string, string> = {
  MUTED: "The host has muted you in this lounge.",
  RATE_LIMITED: "Slow down a little.",
  NOT_CONNECTED: "You're offline. Reconnecting...",
  TIMEOUT: "The server didn't answer. Try again.",
  FORBIDDEN: "You don't have permission for that.",
  ROOM_FROZEN: "The host is away, so this is paused.",
  SOUNDCLASH_DISABLED: "Soundclash is turned off in this lounge.",
  BATTLE_ACTIVE: "A battle is already running.",
  BATTLE_CLOSED: "That battle has closed.",
  NOT_ENOUGH_CANDIDATES: "A battle needs at least two tracks that fit.",
  TOO_CLOSE_TO_OUTRO: "Too close to the end of this track for a battle.",
  STALE: "That moved on. Look at the latest and try again.",
  ALREADY_QUEUED: "That track is already in the battle.",
  NOT_FOUND: "That is no longer there.",
};

const VERBATIM = new Set(["SEGUE_INCOMPATIBLE", "INVALID_PAYLOAD"]);

export function describeError(error: unknown, fallback: string): string {
  if (!(error instanceof RoomError)) return fallback;
  if (VERBATIM.has(error.code)) return error.message;
  return TEXT[error.code] ?? fallback;
}
