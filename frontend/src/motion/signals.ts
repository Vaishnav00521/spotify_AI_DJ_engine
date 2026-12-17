export type Signal = "keystroke" | "error" | "success" | "end";

type Listener = (signal: Signal) => void;

const listeners = new Set<Listener>();

export const scene = { calm: false };

export function emit(signal: Signal): void {
  for (const listener of listeners) listener(signal);
}

export function onSignal(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function setCalm(value: boolean): void {
  scene.calm = value;
}
