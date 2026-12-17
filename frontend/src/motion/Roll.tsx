import { useMotionLevel } from "./level";

export function Roll({ value }: { value: string | number }) {
  const level = useMotionLevel();
  if (level !== "full") return <>{value}</>;
  return (
    <span key={String(value)} className="roll-in">
      {value}
    </span>
  );
}
