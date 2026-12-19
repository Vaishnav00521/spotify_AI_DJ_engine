import type { CSSProperties } from "react";

import { Equaliser } from "../../motion/Equaliser";
import { useNewKeys } from "../../motion/hooks";
import { useMotionLevel } from "../../motion/level";
import type { Participant } from "../protocol";
import { useRoom } from "../store";
import { orbitLabel, orbitPosition, orbitSplit } from "./orbit";

const RADIUS = 84;

export function OrbitRoom({ people }: { people: readonly Participant[] }) {
  const level = useMotionLevel();
  const loaded = useRoom((s) => s.loaded);
  const fresh = useNewKeys(people.map((p) => p.userId), 1100, loaded);
  const { shown, extra } = orbitSplit(people);
  return (
    <div
      role="img"
      aria-label={orbitLabel(people.map((p) => p.displayName))}
      data-testid="orbit-room"
      className="relative mx-auto h-52 w-52 shrink-0"
    >
      <span aria-hidden="true" className="orbit-ring absolute inset-3 rounded-full border border-violet/30" />
      <span aria-hidden="true" className="orbit-ring absolute inset-[3.4rem] rounded-full border border-cyan/25" style={{ animationDelay: "0.8s" }} />
      <div aria-hidden="true" className="absolute inset-0 flex flex-col items-center justify-center gap-1">
        <Equaliser moving={level === "full"} bars={5} className="h-8" />
        <span className="font-mono text-xs text-muted">{people.length} here</span>
      </div>
      <div aria-hidden="true" className="orbit-spin absolute inset-0">
        {shown.map((person, index) => {
          const { x, y } = orbitPosition(index, shown.length, RADIUS);
          const style = { left: `calc(50% + ${x}px - 1.1rem)`, top: `calc(50% + ${y}px - 1.1rem)` } as CSSProperties;
          return (
            <span key={person.userId} className="absolute h-[2.2rem] w-[2.2rem]" style={style} data-testid={`orbit-${person.userId}`}>
              <span
                className={`orbit-counter grid h-full w-full place-items-center rounded-full border border-violet bg-raised text-sm font-semibold ${fresh.has(person.userId) && level === "full" ? "pop-in" : ""}`}
              >
                {person.displayName.slice(0, 1).toUpperCase()}
              </span>
            </span>
          );
        })}
      </div>
      {extra > 0 && (
        <span aria-hidden="true" className="absolute bottom-0 right-0 rounded-full bg-raised px-2 py-0.5 font-mono text-xs text-muted">
          +{extra}
        </span>
      )}
    </div>
  );
}
