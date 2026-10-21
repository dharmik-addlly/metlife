import { useCallback, useEffect, useSyncExternalStore } from "react";

const STORAGE_KEY = "aiae-theme";
const DARK_QUERY = "(prefers-color-scheme: dark)";

const readStored = () => {
  try {
    return localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
};

const systemPrefersDark = () =>
  typeof window !== "undefined" && window.matchMedia(DARK_QUERY).matches;

const resolveMode = (mode) =>
  mode === "dark" || (mode === "system" && systemPrefersDark())
    ? "dark"
    : "light";

/* The mode lives in one place for the whole app, so every consumer — the top
   bar toggle, the profile popover's appearance panel, the settings page — reads
   the same value and reacts to the same change. */
const listeners = new Set();
const emit = () => listeners.forEach((listener) => listener());
const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

let current = readStored() ?? "system";

const paint = () => {
  if (typeof document === "undefined") return;
  const resolved = resolveMode(current);
  const root = document.documentElement;
  root.classList.toggle("dark", resolved === "dark");
  root.style.colorScheme = resolved;
};

export function setThemeMode(next) {
  current = next === "dark" || next === "light" ? next : "system";
  try {
    if (current === "system") localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, current);
  } catch {
    /* storage unavailable (private mode) — the choice just won't persist */
  }
  paint();
  emit();
}

if (typeof window !== "undefined") {
  /* While on "system", follow the OS without a reload. */
  const mq = window.matchMedia(DARK_QUERY);
  mq.addEventListener("change", () => {
    if (current !== "system") return;
    paint();
    emit();
  });

  /* Another tab changed the mode — follow it here too. */
  window.addEventListener("storage", (event) => {
    if (event.key !== STORAGE_KEY && event.key !== null) return;
    current = readStored() ?? "system";
    paint();
    emit();
  });
}

paint();

/**
 * Class-based dark mode. Writes `dark` on <html> and remembers the choice;
 * "system" follows the OS and keeps following it while the tab is open.
 */
export function useTheme() {
  const mode = useSyncExternalStore(
    subscribe,
    () => current,
    () => "system",
  );

  const resolved = resolveMode(mode);
  const isDark = resolved === "dark";

  useEffect(() => {
    paint();
  }, [mode]);

  const setTheme = useCallback((next) => setThemeMode(next), []);

  const toggle = useCallback(() => {
    setThemeMode(resolveMode(current) === "dark" ? "light" : "dark");
  }, []);

  return { theme: mode, resolved, isDark, setTheme, toggle };
}
