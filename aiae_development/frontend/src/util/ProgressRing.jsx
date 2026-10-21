
export default function ProgressRing({
  percent = 0,
  size = 24,
  thickness = 2.5,
  tone = "blue",
  showValue = false,
  className = "",
  label,
}) {
  const radius = (size - thickness) / 2;
  const circumference = 2 * Math.PI * radius;
  const clamped = Math.max(0, Math.min(100, percent));
  const stroke =
    tone === "success"
      ? "var(--success-600)"
      : tone === "ai"
        ? "var(--ai-600)"
        : "var(--blue-600)";

  return (
    <span
      className={`relative inline-grid shrink-0 place-items-center ${className}`}
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        aria-hidden="true"
        focusable="false"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="var(--n-200)"
          strokeWidth={thickness}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={stroke}
          strokeWidth={thickness}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={circumference * (1 - clamped / 100)}
          transform={`rotate(-90 ${size / 2} ${size / 2})`}
          style={{ transition: "stroke-dashoffset 300ms var(--ease-standard)" }}
        />
      </svg>

      {showValue && (
        <span
          className="absolute font-semibold text-ink-2 tabular-nums"
          style={{
            fontSize: Math.round(size * 0.34),
            lineHeight: 1,
          }}
        >
          {Math.round(clamped)}
        </span>
      )}

      {label && <span className="sr-only">{label}</span>}
    </span>
  );
}
