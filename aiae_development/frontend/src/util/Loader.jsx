import {
  CheckIcon,
  SparklesIcon,
  StopIcon,
} from "@heroicons/react/24/outline";

const ICON = { strokeWidth: 1.75 };

/**
 * What AIAE is doing while a step is being built.
 *
 * The bar at the top says how far along the work is. Underneath it the agent
 * that is doing it and the steps it is working through are spelled out, so a
 * long run is something you can watch rather than something you wait for.
 */
export default function Loader({
  title,
  subtitle,
  /** Read as the subtitle; older call sites said it this way. */
  detail,
  /** Ends the run early, when the stage can be stopped. */
  onStop,
  /** The steps being worked through, in order: plain text, or `{ id, label }`. */
  lines: rawLines = [],
  /** How many of them are done. */
  current = 0,
  /** Who is doing the work: `{ title, icon, desc }`. */
  agent = null,
  percent,
  className = "",
  size = 44,
  /** Where the percentage is stated, for callers that want to give it weight. */
  percentClassName = "text-ink-3",
}) {
  // A step given as plain text is its own label and its own key.
  const lines = rawLines.map((line) =>
    typeof line === "string" ? { id: line, label: line } : line,
  );
  const total = lines.length;
  const derived = total ? Math.round((current / total) * 100) : 0;
  const clamped = Math.max(0, Math.min(100, Math.round(percent ?? derived)));
  const AgentIcon = agent?.icon ?? SparklesIcon;

  return (
    <div
      className={`mx-auto flex max-w-[560px] flex-col gap-5 px-4 py-6 ${className}`}
    >
      <div
        role="status"
        aria-live="polite"
        className="flex items-center gap-4 rounded-card border border-line bg-surface px-5 py-4 shadow-xs"
      >
        <Spinner size={size} />

        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-6 font-semibold text-ink">{title}</p>
          {(subtitle ?? detail) && (
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {subtitle ?? detail}
            </p>
          )}
        </div>

        <span
          className={`shrink-0 text-[13px] leading-5 tabular-nums ${percentClassName}`}
        >
          {clamped}%
        </span>
      </div>

      {agent && (
        <section className="card overflow-hidden px-0 py-0">
          <header className="flex items-start gap-3 px-5 pt-4 pb-3">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700">
              <AgentIcon className="h-4 w-4" {...ICON} />
            </span>

            <span className="min-w-0 flex-1">
              <span className="block text-[13px] leading-5 font-semibold text-ink">
                {agent.title}
              </span>
              {agent.desc && (
                <span className="mt-0.5 block text-[12px] leading-5 text-ink-2">
                  {agent.desc}
                </span>
              )}
            </span>

            <span
              className="tag shrink-0"
              data-tone="ai"
            >
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-ai-600" />
              AI working
            </span>
          </header>

          <div className="px-5 pb-3">
            <div className="h-1 overflow-hidden rounded-full bg-n-100">
              <div
                className="h-full rounded-full bg-ai-600 transition-[width] duration-300"
                style={{ width: `${clamped}%` }}
              />
            </div>

            <p className="mt-2 text-[12px] leading-5 text-ink-2">
              {lines[current]?.label ?? "Wrapping up"}
              {total > 0 && (
                <span className="text-ink-3">
                  {" "}
                  · {Math.min(current + 1, total)} of {total}
                </span>
              )}
            </p>
          </div>

          <div className="flex items-center justify-between border-t border-line px-5 py-2">
            <span className="text-[12px] text-ink-3">Started just now</span>
            <button
              type="button"
              onClick={onStop}
              className="btn btn--sm btn--secondary"
            >
              <StopIcon className="h-3 w-3" {...ICON} />
              Stop
            </button>
          </div>

          <ol className="m-0 flex list-none flex-col gap-2 border-t border-line px-5 py-3">
            {lines.map((line, index) => {
              const done = index < current;
              const running = index === current;

              return (
                <li key={line.id ?? line.label} className="flex items-center gap-2">
                  {done ? (
                    <span className="grid h-4 w-4 shrink-0 place-items-center rounded-full bg-success-600 text-white">
                      <CheckIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
                    </span>
                  ) : running ? (
                    <Spinner size={16} />
                  ) : (
                    <span
                      aria-hidden="true"
                      className="h-4 w-4 shrink-0 rounded-full border border-line-strong"
                    />
                  )}

                  <span
                    className={`text-[13px] leading-5 ${
                      running
                        ? "font-semibold text-ink"
                        : done
                          ? "text-ink-2"
                          : "text-ink-3"
                    }`}
                  >
                    {line.label}
                  </span>
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
  );
}

export function Spinner({ size = 44 }) {
  const stroke = size <= 20 ? 2 : 3;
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