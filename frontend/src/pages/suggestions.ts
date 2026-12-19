import { fetchTrack, listTracks } from "../api/endpoints";
import type { Recommendation, Track } from "../api/types";

export interface Suggestion {
  rec: Recommendation;
  track: Track;
}

export async function resolveSuggestions(recs: Recommendation[], signal?: AbortSignal): Promise<Suggestion[]> {
  if (recs.length === 0) return [];
  const known = new Map<string, Track>();
  try {
    for (const track of (await listTracks(100, signal)).items) known.set(track.trackId, track);
  } catch {
    if (signal?.aborted) return [];
  }
  const out: Suggestion[] = [];
  for (const rec of recs) {
    let track = known.get(rec.trackId);
    if (!track) {
      try {
        track = await fetchTrack(rec.trackId, signal);
      } catch {
        continue;
      }
    }
    out.push({ rec, track });
  }
  return out;
}
