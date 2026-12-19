import { useEffect } from "react";
import { Link } from "react-router";

import type { TasteProfile } from "../api/types";
import { AnimatedNumber } from "../motion/AnimatedNumber";
import { useRise } from "../motion/rise";
import { aroundEnergy, libraryHref } from "../pages/library";
import { useLikes } from "../state/likes";

const tile = "rounded-(--radius-control) bg-raised p-3";
const link = "font-mono underline decoration-violet underline-offset-4 hover:text-violet";

export function TasteTiles({ taste }: { taste: TasteProfile }) {
  const rise = useRise();
  const likedCount = useLikes((s) => Object.keys(s.liked).length);
  const status = useLikes((s) => s.status);
  const load = useLikes((s) => s.load);
  useEffect(() => {
    void load();
  }, [load]);
  const cls = (i: number) => `${tile} ${rise(i).className ?? ""}`;
  return (
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      <div className={cls(0)} {...(rise(0).style ? { style: rise(0).style } : {})}>
        <dt className="text-xs text-muted">Usual tempo</dt>
        <dd>
          <Link to={libraryHref({ bpmMin: taste.bpmRange.min, bpmMax: taste.bpmRange.max })} className={link} aria-label={`${taste.bpmRange.min} to ${taste.bpmRange.max} BPM. Find tracks in this range`}>
            {taste.bpmRange.min} to {taste.bpmRange.max} BPM
          </Link>
        </dd>
      </div>
      <div className={cls(1)} {...(rise(1).style ? { style: rise(1).style } : {})}>
        <dt className="text-xs text-muted">Favourite keys</dt>
        <dd className="flex flex-wrap gap-x-2 gap-y-1">
          {taste.topKeys.length === 0 ? (
            <span className="font-mono">None yet</span>
          ) : (
            taste.topKeys.map((k) => (
              <Link key={k.camelotKey} to={libraryHref({ keys: [k.camelotKey] })} className={link} aria-label={`Key ${k.camelotKey}. Find tracks in this key`}>
                {k.camelotKey}
              </Link>
            ))
          )}
        </dd>
      </div>
      <div className={cls(2)} {...(rise(2).style ? { style: rise(2).style } : {})}>
        <dt className="text-xs text-muted">Average energy</dt>
        <dd>
          <Link to={libraryHref(aroundEnergy(taste.avgEnergy))} className={link} aria-label={`Energy ${taste.avgEnergy.toFixed(2)}. Find tracks with similar energy`}>
            <AnimatedNumber value={taste.avgEnergy} digits={2} />
          </Link>
        </dd>
      </div>
      <div className={cls(3)} {...(rise(3).style ? { style: rise(3).style } : {})}>
        <dt className="text-xs text-muted">Liked tracks</dt>
        <dd>
          <Link to="/liked" className={link} aria-label={status === "ready" ? `${likedCount} liked tracks. Open your likes` : "Open your liked tracks"}>
            {status === "ready" ? likedCount : "Open"}
          </Link>
        </dd>
      </div>
    </dl>
  );
}
