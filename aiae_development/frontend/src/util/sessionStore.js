import { useSyncExternalStore } from "react";

/**
 * A small session store: work that has to outlive the component holding it.
 *
 * Moving between views, or leaving a system and coming back, remounts whatever
 * screen you were on. React state would start again there, which would lock
 * steps you had already finished — so progress like this is kept outside React
 * and read back through `use`, which re-renders only when the value changes.
 *
 * Values live for the length of the session. Nothing is written to storage.
 */
export const createSessionStore = (createInitialValue) => {
  const values = new Map();
  const listeners = new Set();

  const read = (key) => {
    if (!values.has(key)) values.set(key, createInitialValue(key));

    return values.get(key);
  };

  const write = (key, change) => {
    const next =
      typeof change === "function" ? change(read(key)) : change;

    if (next === read(key)) return;

    values.set(key, next);
    listeners.forEach((listener) => listener());
  };

  const subscribe = (listener) => {
    listeners.add(listener);
    return () => listeners.delete(listener);
  };

  const use = (key) => useSyncExternalStore(subscribe, () => read(key));

  return { read, write, use };
};