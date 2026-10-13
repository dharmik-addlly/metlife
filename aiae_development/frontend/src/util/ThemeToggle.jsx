import { MoonIcon, SunIcon } from "@heroicons/react/24/outline";
import { useTheme } from "../hooks/useTheme";

const ICON = { strokeWidth: 1.75 };

export default function ThemeToggle({ variant = "default", className = "" }) {
  const { isDark, toggle } = useTheme();
  const label = isDark ? "Switch to light mode" : "Switch to dark mode";
  const Icon = isDark ? MoonIcon : SunIcon;

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={label}
      title={label}
      className={`${variant === "chrome" ? "icon-btn icon-btn--chrome" : "icon-btn"} ${className}`}
    >
      <Icon className="h-5 w-5" aria-hidden="true" {...ICON} />
    </button>
  );
}