import { AnimatedNumber } from "./AnimatedNumber";
import { useMotionLevel } from "./level";

export function Ticker({ value, digits = 0, from = 0 }: { value: number; digits?: number; from?: number }) {
  const level = useMotionLevel();
  if (level !== "full") return <>{value.toFixed(digits)}</>;
  return <AnimatedNumber value={value} digits={digits} from={from} />;
}
