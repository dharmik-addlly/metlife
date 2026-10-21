import { ArrowDownIcon, ArrowUpIcon } from "@heroicons/react/24/outline";
import { changePercent, fmtN, signed } from "./funnelMath";

const ICON = { strokeWidth: 1.75 };

/**
 * One funnel step: this period as the bar, the previous period as a thin gray
 * bar under it, so how far each step moved is read off the pair. The value sits
 * to the right of the label, the step-to-step conversion underneath. Hovering or
 * focusing the row says it all in words.
 */
export function FunnelStage({ stage, max, isWorst, conversion }) {
  const pct = max ? (stage.value / max) * 100 : 0;
  const prevPct = max && stage.previous !== null ? (stage.previous / max) * 100 : null;
  const change = changePercent(stage);

  return (
    <li
      tabIndex={0}
      className="group relative flex flex-col gap-1.5 rounded-ctl py-1 outline-none focus-visible:bg-n-25"
    >
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[13px] leading-5 font-medium text-ink-2">
          {stage.label}
        </span>
        <span className="text-[16px] leading-6 font-semibold text-ink tabular-nums">
          {fmtN(stage.value)}
        </span>
      </div>

      <div className="flex flex-col gap-[3px] border-l border-line" aria-hidden="true">
        <div
          className="h-3 rounded-r-[4px] bg-primary transition-[width] duration-300 ease-out"
          style={{ width: `${Math.max(pct, 0.8)}%` }}
        />
        {prevPct !== null && (
          <div
            className="h-1 rounded-r-[2px] bg-n-300 transition-[width] duration-300 ease-out"
            style={{ width: `${Math.max(prevPct, 0.8)}%` }}
          />
        )}
      </div>

      <div className="flex items-center justify-between gap-3 text-[11px] leading-4 tabular-nums">
        {conversion === null ? (
          <span className="text-ink-3">Everyone selected</span>
        ) : (
          <span
            className={`flex items-center gap-1 ${
              isWorst ? "font-semibold text-danger-700" : "text-ink-3"
            }`}
          >
            <ArrowDownIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            {conversion}% reach this step
            {isWorst && " · biggest drop"}
          </span>
        )}
        {stage.previous !== null && (
          <span className="text-ink-3">was {fmtN(stage.previous)}</span>
        )}
      </div>

      <div
        role="tooltip"
        className="pointer-events-none absolute right-0 bottom-full z-10 mb-1 w-[220px] rounded-ctl border border-line bg-surface px-3 py-2 opacity-0 shadow-md transition-opacity duration-150 group-hover:opacity-100 group-focus-visible:opacity-100"
      >
        <p className="text-[11px] leading-4 font-semibold text-ink">{stage.label}</p>
        <dl className="mt-1 grid grid-cols-[1fr_auto] gap-x-3 gap-y-0.5 text-[11px] leading-4">
          <dt className="text-ink-2">This period</dt>
          <dd className="text-right font-semibold text-ink tabular-nums">
            {fmtN(stage.value)}
          </dd>
          {stage.previous !== null && (
            <>
              <dt className="text-ink-2">Previous period</dt>
              <dd className="text-right font-semibold text-ink tabular-nums">
                {fmtN(stage.previous)}
              </dd>
              <dt className="text-ink-2">Change</dt>
              <dd className="text-right font-semibold text-ink tabular-nums">
                {signed(change)}
              </dd>
            </>
          )}
          {conversion !== null && (
            <>
              <dt className="text-ink-2">From the step before</dt>
              <dd className="text-right font-semibold text-ink tabular-nums">
                {conversion}%
              </dd>
            </>
          )}
        </dl>
      </div>
    </li>
  );
}

/** The funnel's whole story in one figure: how many selected leads reach sales. */
export function EndToEnd({ stages }) {
  const first = stages[0];
  const last = stages[stages.length - 1];
  if (!first || !last || !first.value) return null;

  const now = (last.value / first.value) * 100;
  const before =
    first.previous && last.previous !== null
      ? (last.previous / first.previous) * 100
      : null;
  const delta = before === null ? null : Math.round((now - before) * 10) / 10;

  return (
    <div className="mt-4 flex flex-wrap items-baseline gap-x-3 gap-y-1">
      <span className="text-[32px] leading-9 font-semibold tracking-[-0.02em] text-ink">
        {now.toFixed(now < 10 ? 1 : 0)}%
      </span>
      <span className="text-[13px] leading-5 text-ink-2">
        of selected leads are handed to sales
      </span>
      {delta !== null && delta !== 0 && (
        <span className="inline-flex items-center gap-1 text-[12px] leading-4 font-medium text-ink-2">
          {delta > 0 ? (
            <ArrowUpIcon className="h-3 w-3 text-success-600" aria-hidden="true" {...ICON} />
          ) : (
            <ArrowDownIcon className="h-3 w-3 text-danger-600" aria-hidden="true" {...ICON} />
          )}
          {Math.abs(delta)} pts vs previous
        </span>
      )}
    </div>
  );
}
