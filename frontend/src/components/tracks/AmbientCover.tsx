import { tinySrc, useCover } from "./coverImage";

export function AmbientCover({ trackId }: { trackId: string | undefined }) {
  const photo = useCover(trackId);
  if (!trackId || !photo) return null;
  return <div key={trackId} aria-hidden="true" data-testid="ambient-cover" className="ambient-cover" style={{ backgroundImage: `url(${tinySrc(trackId)})` }} />;
}
