export const API_URL: string =
  import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "http://localhost:8000" : "");

export const resolveApiUrl = (path: string): string =>
  new URL(path, API_URL === "" ? window.location.origin : API_URL).href;
