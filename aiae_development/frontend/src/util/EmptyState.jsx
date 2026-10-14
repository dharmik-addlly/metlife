import { isValidElement } from "react";
import { Link } from "react-router-dom";

const actionClass = ({ variant }) =>
  `btn ${variant === "primary" ? "btn--primary" : "btn--secondary"}`;

export default function EmptyState({
  icon: Icon,
  title,
  description,
  action,
  tone = "neutral",
  size = "md",
  className = "",
}) {
  const badge = {
    neutral: "bg-n-50 text-n-500 ring-line",
    positive: "bg-success-50 text-success-700 ring-success-200",
    primary: "bg-blue-50 text-blue-600 ring-blue-100",
  }[tone];

  const dims = {
    md: {
      wrap: "h-14 w-14",
      glyph: "h-6 w-6",
      title: "mt-5 text-[17px] leading-6",
      pad: "px-6 py-14",
    },
    sm: {
      wrap: "h-11 w-11",
      glyph: "h-5 w-5",
      title: "mt-4 text-[15px] leading-5",
      pad: "px-5 py-10",
    },
  }[size];

  const glyph = isValidElement(Icon) ? (
    Icon
  ) : (
    <Icon className={`${dims.glyph} shrink-0`} aria-hidden="true" />
  );

  return (
    <div
      className={`flex flex-col items-center rounded-card border border-line bg-surface text-center ${dims.pad} ${className}`}
    >
      {/* The halo keeps the badge from floating flatly on the card. */}
      <span
        aria-hidden="true"
        className={`relative grid ${dims.wrap} place-items-center rounded-full ring-1 ${badge}`}
      >
        <span className="absolute inset-0 -z-10 scale-[1.6] rounded-full bg-current opacity-[0.05]" />
        {glyph}
      </span>

      <h3
        className={`font-semibold tracking-[-0.012em] text-ink ${dims.title}`}
      >
        {title}
      </h3>

      {description && (
        <p className="mt-1.5 max-w-[440px] text-[13px] leading-5 text-ink-2">
          {description}
        </p>
      )}

      {action && (
        <div className="mt-5">
          {isValidElement(action) ? (
            action
          ) : action.to ? (
            <Link to={action.to} className={actionClass(action)}>
              {action.icon}
              {action.label}
            </Link>
          ) : (
            <button
              type="button"
              onClick={action.onClick}
              className={actionClass(action)}
            >
              {action.icon}
              {action.label}
            </button>
          )}
        </div>
      )}
    </div>
  );
}