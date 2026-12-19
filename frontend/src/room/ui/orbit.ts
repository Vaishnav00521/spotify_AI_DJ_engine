export const MAX_ORBIT = 8;

export interface OrbitPoint {
  x: number;
  y: number;
}

export function orbitPosition(index: number, count: number, radius: number): OrbitPoint {
  if (count <= 0) return { x: 0, y: 0 };
  const angle = -Math.PI / 2 + (index / count) * Math.PI * 2;
  return { x: Math.round(Math.cos(angle) * radius * 100) / 100, y: Math.round(Math.sin(angle) * radius * 100) / 100 };
}

export function orbitSplit<T>(people: readonly T[]): { shown: T[]; extra: number } {
  return { shown: people.slice(0, MAX_ORBIT), extra: Math.max(0, people.length - MAX_ORBIT) };
}

export function orbitLabel(names: readonly string[]): string {
  if (names.length === 0) return "Nobody is in the room yet.";
  if (names.length === 1) return `${names[0]} is in the room.`;
  return `${names.length} people are in the room: ${names.join(", ")}.`;
}
