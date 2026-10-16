import { useCallback, useSyncExternalStore } from "react";

/**
 * Dev mode: a temporary escape hatch for building screens that sit behind a
 * stage gate.
 *
 * The lifecycle only unlocks a module once the one before it is approved, so
 * every reload drops you back at Context and you have to replay the whole flow
 * to reach, say, Data. With this on, the gates are treated as passed.
 *
 * The flag lives in localStorage so a refresh keeps it, and the value is read
 * through an external store rather than component state so the navbar toggle
 * and the pages it unlocks always agree — they are separate components with
 * separate state otherwise.
 *
 * Off is the only state anything is shipped in. Turn it on while you build,
 * turn it off before you hand over.
 */
const STORAGE_KEY = "aiae-dev-mode";
const listeners = new Set();

/* `import.meta.env.DEV` is inlined at build time, so a production build folds
   this to false and the gates can never be bypassed however the flag is set. */
const BUILD_ALLOWS_DEV_MODE = import.meta.env.DEV;

const read = () => {
  if (!BUILD_ALLOWS_DEV_MODE) return false;

  try {
    return localStorage.getItem(STORAGE_KEY) === "on";
  } catch {
    /* storage unavailable (private mode) — dev mode just won't survive a reload */
    return false;
  }
};

const write = (on) => {
  try {
    if (on) localStorage.setItem(STORAGE_KEY, "on");
    else localStorage.removeItem(STORAGE_KEY);
  } catch {
    /* storage unavailable (private mode) — the choice just won't persist */
  }
  listeners.forEach((listener) => listener());
};

const subscribe = (listener) => {
  listeners.add(listener);
  return () => listeners.delete(listener);
};

export function useDevMode() {
  const on = useSyncExternalStore(subscribe, read, () => false);

  const setOn = useCallback((next) => write(next), []);
  const toggle = useCallback(() => write(!read()), []);

  return { on, setOn, toggle };
}
