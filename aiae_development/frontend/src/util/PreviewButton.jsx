import { Link } from "react-router-dom";
import { EyeIcon } from "@heroicons/react/24/outline";

/** One inspection action for files, records, and saved results. */
export default function PreviewButton({ to, onClick, name, label = "Preview", ariaLabel, title = label, disabled = false, className = "", ...buttonProps }) {
  const props = { ...buttonProps, className: `icon-btn preview-button ${className}`, onClick,
    "aria-label": ariaLabel ?? (name ? `${label} ${name}` : label), title };
  const icon = <EyeIcon className="h-4 w-4" aria-hidden="true" strokeWidth={1.75} />;
  if (to != null && !disabled) return <Link {...props} to={to}>{icon}</Link>;
  return <button {...props} type="button" disabled={disabled}>{icon}</button>;
}
