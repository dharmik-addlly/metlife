import { BugAntIcon } from "@heroicons/react/24/outline";
import { useDevMode } from "../hooks/useDevMode";

const ICON = { strokeWidth: 1.75 };

/**
 * Development only. Unlocks every lifecycle stage so a screen behind a gate can
 * be reached without replaying the flow, and says so plainly when it is on so
 * an unlocked screen is never mistaken for real behaviour.
 */
export default function DevToggle({ variant = "default", className = "" }) {
  const { on, toggle } = useDevMode();
  const label = on
    ? "Dev mode on · all stages unlocked. Turn off."
    : "Dev mode off · stages follow real progress. Turn on.";

  return (
    <button
      type="button"
      onClick={toggle}
      aria-pressed={on}
      aria-label={label}
      title={label}
      className={`${variant === "chrome" ? "icon-btn icon-btn--chrome" : "icon-btn"} ${
        on ? "bg-warning-50 text-warning-700" : ""
      } ${className}`}
    >
      <BugAntIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
    </button>
  );
}
