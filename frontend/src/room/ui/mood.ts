import type { MoodBucket } from "../protocol";

export function moodBadge(bucket: MoodBucket | null): { shape: string; label: string; tone: string } | null {
  switch (bucket) {
    case "positive":
      return { shape: "▲", label: "Upbeat", tone: "text-cyan" };
    case "negative":
      return { shape: "▼", label: "Down", tone: "text-coral" };
    case "neutral":
      return { shape: "■", label: "Neutral", tone: "text-muted" };
    default:
      return null;
  }
}

export function moodKey(score: number): "hyped" | "steady" | "mellow" {
  if (score >= 0.65) return "hyped";
  if (score <= 0.4) return "mellow";
  return "steady";
}

export function roomMood(score: number): { shape: string; label: string; tone: string } {
  if (score >= 0.65) return { shape: "▲", label: "Hyped", tone: "text-cyan" };
  if (score <= 0.4) return { shape: "▼", label: "Mellow", tone: "text-coral" };
  return { shape: "■", label: "Steady", tone: "text-muted" };
}

export function trendText(trend: number): string {
  if (trend > 0.15) return "Crowd energy rising → favouring higher-energy tracks";
  if (trend < -0.15) return "Crowd energy falling → favouring calmer tracks";
  return "Crowd energy steady → keeping the current level";
}

export const REACTIONS = ["🔥", "❤️", "👏", "😂", "😮", "😴", "👎", "🎶"] as const;
