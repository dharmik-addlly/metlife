import {
  CheckIcon,
  SparklesIcon,
  StopIcon,
} from "@heroicons/react/24/outline";
import BotIcon from "./BotIcon";
import { formatElapsed, useElapsed } from "./useElapsed";

const ICON = { strokeWidth: 1.75 };

/** Steps given as plain text are their own label and their own key. */
const toLines = (rawLines) =>
  rawLines.map((line) =>
    typeof line === "string" ? { id: line, label: line } : line,
  );

const clampPercent = (value) => Math.max(0, Math.min(100, Math.round(value)));

/**
 * What is happening and how far along it is: the orb, a title, the percentage,
 * and a bar along the bottom edge. `action` sits beside the percentage, for a
 * Stop that belongs to the whole run.
 */
export function LoaderStatus({
  title,
  subtitle,
  percent,
  size = 44,
  percentClassName = "text-ink-2",
  action = null,
}) {
  const clamped = percent == null ? undefined : clampPercent(percent);

  return (
    <div
      role="status"
      aria-live="polite"
      className="overflow-hidden rounded-card border border-line bg-surface shadow-xs"
    >
      <div className="flex items-center gap-4 px-5 py-4">
        <Spinner size={size} />

        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-6 font-semibold text-ink">{title}</p>
          {subtitle && (
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">{subtitle}</p>
          )}
        </div>

        {clamped !== undefined && <span
          className={`shrink-0 text-[20px] leading-7 font-semibold tracking-[-0.02em] tabular-nums ${percentClassName}`}
        >
          {clamped}
          <span className="text-[13px] font-medium text-ink-3">%</span>
        </span>}

        {action}
      </div>

      <div
        className={`loader-bar${clamped === undefined ? " loader-bar--indeterminate" : ""}`}
        role="progressbar"
        aria-label={title}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={clamped}
      >
        <div className="loader-bar__fill" style={clamped === undefined ? undefined : { width: `${clamped}%` }} />
      </div>
    </div>
  );
}

/**
 * The agent doing the work and the steps it is going through, as a timeline.
 * Without `onStop` the footer carries no button, for panels that share a Stop.
 */
export function AgentPanel({
  agent,
  lines: rawLines = [],
  current = 0,
  onStop,
  /** Seconds the run has taken; left out, the footer only counts steps. */
  elapsed,
  className = "",
}) {
  const lines = toLines(rawLines);
  const total = lines.length;
  const AgentIcon = agent.icon ?? SparklesIcon;

  return (
    <section className={`card flex flex-col overflow-hidden px-0 py-0 ${className}`}>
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

        <span className="tag shrink-0" data-tone="ai">
          <Spinner size={12} />
          AI working
        </span>
      </header>

      <ol className="m-0 list-none px-5 pt-1 pb-4">
        {lines.map((line, index) => {
          const done = index < current;
          const running = index === current;
          const last = index === total - 1;

          return (
            <li
              key={line.id ?? line.label}
              className="relative flex items-start gap-3 pb-3 last:pb-0"
            >
              {!last && (
                <span
                  aria-hidden="true"
                  className={`absolute top-5 bottom-0 left-[9px] w-px transition-colors duration-500 ${
                    done ? "bg-success-600" : "bg-line"
                  }`}
                />
              )}

              <span className="relative grid h-[18px] w-[18px] shrink-0 place-items-center">
                {done ? (
                  <span className="grid h-[18px] w-[18px] place-items-center rounded-full bg-success-600 text-white [animation:c-pop-in_0.25s_ease-out_both]">
                    <CheckIcon
                      className="h-2.5 w-2.5"
                      aria-hidden="true"
                      strokeWidth={3}
                    />
                  </span>
                ) : running ? (
                  <>
                    <span aria-hidden="true" className="loader-ping" />
                    <span className="relative grid h-[18px] w-[18px] place-items-center rounded-full bg-ai-50 text-ai-600">
                      <Spinner size={14} />
                    </span>
                  </>
                ) : (
                  <span
                    aria-hidden="true"
                    className="h-[18px] w-[18px] rounded-full border border-line-strong bg-surface"
                  />
                )}
              </span>

              <span
                className={`min-w-0 text-[13px] leading-[18px] ${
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

      <div className="mt-auto flex min-h-[49px] items-center justify-between border-t border-line px-5 py-2">
        <span className="text-[12px] text-ink-3 tabular-nums">
          {total > 0 && <>Step {Math.min(current + 1, total)} of {total}</>}
          {elapsed !== undefined && (
            <>
              {total > 0 && " · "}
              {elapsed < 5 ? "just started" : formatElapsed(elapsed)}
            </>
          )}
        </span>
        {onStop && <StopButton onStop={onStop} />}
      </div>
    </section>
  );
}

export function StopButton({ onStop }) {
  return (
    <button type="button" onClick={onStop} className="btn btn--sm btn--secondary">
      <StopIcon className="h-3 w-3" {...ICON} />
      Stop
    </button>
  );
}

/**
 * What AIAE is doing while a step is being built.
 *
 * A status card says what is happening and how far along it is. Underneath it
 * the agent doing the work and the steps it is going through are laid out as a
 * timeline, so a long run is something you can watch rather than wait for.
 */
export default function Loader({
  title,
  subtitle,
  /** Read as the subtitle; older call sites said it this way. */
  detail,
  /** Ends the run early, when the stage can be stopped. */
  onStop,
  /** The steps being worked through, in order: plain text, or `{ id, label }`. */
  lines = [],
  /** How many of them are done. */
  current = 0,
  /** Who is doing the work: `{ title, icon, desc }`. */
  agent = null,
  percent,
  className = "",
  size = 44,
  /** Where the percentage is stated, for callers that want to give it weight. */
  percentClassName = "text-ink-2",
}) {
  const elapsed = useElapsed();
  const total = lines.length;
  const derived = total ? Math.round((current / total) * 100) : 0;

  return (
    <div
      className={`mx-auto flex max-w-[560px] flex-col gap-4 px-4 py-6 [animation:c-pop-in_0.3s_ease-out_both] ${className}`}
    >
      <LoaderStatus
        title={title}
        subtitle={subtitle ?? detail}
        percent={percent ?? derived}
        size={size}
        percentClassName={percentClassName}
      />

      {agent && (
        <AgentPanel
          agent={agent}
          lines={lines}
          current={current}
          onStop={onStop}
          elapsed={elapsed}
        />
      )}
    </div>
  );
}

/**
 * The AIAE loader mark. At full size it is a turning ring with AIAE's bot at
 * its heart; below 20px, where a bot would only be mush, it is a single arc in
 * the colour of the text beside it, so it can sit inside a tag or a button.
 */
export function Spinner({ size = 44, className = "" }) {
  if (size <= 20) {
    return (
      <span
        aria-hidden="true"
        className={`orb-sm ${className}`}
        style={{ "--orb-size": `${size}px` }}
      />
    );
  }

  return (
    <span
      aria-hidden="true"
      className={`orb ${className}`}
      style={{
        "--orb-size": `${size}px`,
        "--orb-stroke": `${size >= 40 ? 3 : 2}px`,
      }}
    >
      <span className="orb__ring" />
      <span className="orb__core">
        <BotIcon className="h-full w-full" />
      </span>
    </span>
  );
}
