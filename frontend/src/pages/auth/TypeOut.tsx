import { useMotionLevel } from "../../motion/level";

const CHAR_MS = 28;

export function TypeOut({ text, className = "", caret = true, startMs = 0 }: { text: string; className?: string; caret?: boolean; startMs?: number }) {
  const level = useMotionLevel();
  if (level !== "full") return <span className={className}>{text}</span>;
  return (
    <span className={className} aria-label={text}>
      {Array.from(text).map((char, i) => (
        <span key={i} aria-hidden="true" className="type-char" style={{ animationDelay: `${startMs + i * CHAR_MS}ms` }}>
          {char}
        </span>
      ))}
      {caret && <span aria-hidden="true" className="type-caret" />}
    </span>
  );
}
