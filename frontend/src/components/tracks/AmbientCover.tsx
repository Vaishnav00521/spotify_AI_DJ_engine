import { mediaUrl } from "../../api/http";
import { tinySrc, useCover } from "./coverImage";

interface AmbientCoverProps {
  trackId: string | undefined;
  coverUrl?: string | null | undefined;
}

export function AmbientCover({ trackId, coverUrl }: AmbientCoverProps) {
  const photo = useCover(trackId, coverUrl);
  if (!trackId || !photo) return null;
  const uploaded = Boolean(coverUrl);
  const image = uploaded ? mediaUrl(coverUrl as string) : tinySrc(trackId);
  return (
    <div
      key={`${trackId}:${coverUrl ?? ""}`}
      aria-hidden="true"
      data-testid="ambient-cover"
      data-uploaded={uploaded ? "true" : "false"}
      className={uploaded ? "ambient-cover ambient-cover-uploaded" : "ambient-cover"}
      style={{ backgroundImage: `url(${image})` }}
    />
  );
}
