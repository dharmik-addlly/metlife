const STORAGE_KEY = "aiae-dev-mode";

/** Read the existing local testing preference only in development. */
export function useDevMode() {
  if (import.meta.env.DEV) {
    try {
      return { on: localStorage.getItem(STORAGE_KEY) === "on" };
    } catch {
      return { on: false };
    }
  }
  return { on: false };
}
