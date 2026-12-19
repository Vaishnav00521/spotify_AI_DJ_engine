import type { Acoustic } from "../../api/types";
import { TrackCover } from "./TrackCover";

interface MiniCoverProps {
  acoustic: Acoustic;
  trackId?: string | undefined;
  coverUrl?: string | null | undefined;
  size?: number;
}

export function MiniCover({ acoustic, trackId, coverUrl, size = 48 }: MiniCoverProps) {
  return <TrackCover acoustic={acoustic} trackId={trackId} coverUrl={coverUrl} size={size} />;
}
