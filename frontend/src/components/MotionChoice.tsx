import { useId } from "react";

import { useMotion, type MotionSetting } from "../motion/level";

const CHOICES: { value: MotionSetting; label: string }[] = [
  { value: "auto", label: "Auto" },
  { value: "full", label: "Full" },
  { value: "reduced", label: "Reduced" },
  { value: "off", label: "Off" },
];

export function MotionChoice() {
  const setting = useMotion((s) => s.setting);
  const setSetting = useMotion((s) => s.setSetting);
  const name = useId();
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium text-muted">Motion</legend>
      <div className="grid grid-cols-4 gap-1 rounded-(--radius-control) bg-bg p-1">
        {CHOICES.map((choice) => (
          <label key={choice.value} className="relative">
            <input
              type="radio"
              name={name}
              value={choice.value}
              checked={setting === choice.value}
              onChange={() => setSetting(choice.value)}
              className="peer sr-only"
            />
            <span className="block cursor-pointer rounded px-2 py-2 text-center text-sm text-muted transition-colors peer-checked:bg-violet peer-checked:font-semibold peer-checked:text-bg peer-focus-visible:outline-2 peer-focus-visible:outline-cyan">
              {choice.label}
            </span>
          </label>
        ))}
      </div>
      <p className="text-xs text-muted">Auto follows your device&apos;s reduced-motion setting.</p>
    </fieldset>
  );
}
