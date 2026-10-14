import { useCallback, useEffect, useState } from "react";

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

/**
 * Class-based dark mode. Writes `dark` on <html> and remembers the choice;
 * "system" follows the OS and keeps following it while the tab is open.
 */
export function useTheme() {
  const [theme, setThemeState] = useState(() => readStored() ?? "system");

  const resolved =
    theme === "dark" || (theme === "system" && systemPrefersDark())
      ? "dark"
      : "light";

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle("dark", resolved === "dark");
    root.style.colorScheme = resolved;
  }, [resolved]);

  // While on "system", react to OS changes without a reload.
  useEffect(() => {
    if (theme !== "system") return;
    const mq = window.matchMedia(DARK_QUERY);
    const onChange = () => setThemeState("system");
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, [theme]);

  const setTheme = useCallback((next) => {
    setThemeState(next);
    try {
      if (next === "system") localStorage.removeItem(STORAGE_KEY);
      else localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* storage unavailable (private mode) — the choice just won't persist */
    }
  }, []);

  const toggle = useCallback(() => {
    setTheme(resolved === "dark" ? "light" : "dark");
  }, [resolved, setTheme]);

  return { theme, resolved, isDark: resolved === "dark", setTheme, toggle };
}