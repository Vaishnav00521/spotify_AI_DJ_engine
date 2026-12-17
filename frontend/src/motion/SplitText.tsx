import { useMotionLevel } from "./level";

export function splitUnits(text: string, by: "word" | "char"): string[] {
  if (by === "char") return Array.from(text);
  return text.split(/(\s+)/).filter((part) => part.length > 0);
}

export function SplitText({
  text,
  by = "word",
  baseDelay = 0.1,
  step,
  className = "",
}: {
  text: string;
  by?: "word" | "char";
  baseDelay?: number;
  step?: number;
  className?: string;
}) {
  const level = useMotionLevel();
  if (level !== "full") return <span className={className}>{text}</span>;
  const gap = step ?? (by === "char" ? 0.03 : 0.07);
  let shown = 0;
  return (
    <span className={className}>
      <span className="sr-only">{text}</span>
      {splitUnits(text, by).map((unit, i) => {
        const blank = unit.trim() === "";
        const delay = baseDelay + shown * gap;
        if (!blank) shown += 1;
        return (
          <span key={i} aria-hidden="true" className="rise-in inline-block whitespace-pre" style={{ animationDelay: `${delay}s` }}>
            {unit}
          </span>
        );
      })}
    </span>
  );
}
