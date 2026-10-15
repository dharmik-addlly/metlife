export default function Loader({
  title,
  detail,
  percent = 0,
  size = 44,
  className = "",
  /** Where the percentage is stated, for callers that want to give it weight. */
  percentClassName = "text-ink-3",
}) {
  const clamped = Math.max(0, Math.min(100, Math.round(percent)));

  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex items-center gap-4 rounded-card border border-line bg-surface px-5 py-4 shadow-lg ${className}`}
    >
      <Spinner size={size} />

      <div className="min-w-0 flex-1">
        <p className="truncate text-[15px] leading-6 font-semibold text-ink">
          {title}
        </p>
        {detail && (
          <p className="mt-0.5 text-[13px] leading-5 text-ink-2">{detail}</p>
        )}
      </div>

      <span
        className={`shrink-0 text-[13px] leading-5 tabular-nums ${percentClassName}`}
      >
        {clamped}%
      </span>
    </div>
  );
}

export function Spinner({ size = 44 }) {
  const stroke = 3;
  const radius = (size - stroke * 2) / 2;
  const circumference = 2 * Math.PI * radius;

  const arcs = [
    { color: "var(--ai-500)", offset: 0 },
    { color: "var(--blue-600)", offset: 0.34 },
    { color: "var(--success-600)", offset: 0.67 },
  ];

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${size} ${size}`}
      className="shrink-0 animate-spin [animation-duration:1.6s]"
      aria-hidden="true"
      focusable="false"
    >
      {arcs.map((arc) => (
        <circle
          key={arc.color}
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={arc.color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${circumference * 0.28} ${circumference * 0.72}`}
          strokeDashoffset={circumference * -arc.offset}
        />
      ))}
    </svg>
  );
}
