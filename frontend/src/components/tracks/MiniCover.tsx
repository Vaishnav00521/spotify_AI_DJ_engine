import type { Acoustic } from "../../api/types";
import { TrackCover } from "./TrackCover";

export function MiniCover({ acoustic, trackId, size = 48 }: { acoustic: Acoustic; trackId?: string | undefined; size?: number }) {
  return <TrackCover acoustic={acoustic} trackId={trackId} size={size} />;
}
