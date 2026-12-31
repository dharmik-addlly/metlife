import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CheckIcon, ExclamationTriangleIcon } from "@heroicons/react/24/outline";
import Spinner from "./Spinner";

/** Block only this content region; navigation outside the boundary stays available. */
export function ContentLoadingBoundary({ active, loader, children, className = "", page = false }) {
  const [overlayHost, setOverlayHost] = useState(null);
  const attachBoundary = useCallback((node) => {
    setOverlayHost(page && node ? node.closest("[data-content-page]") : null);
  }, [page]);
  const overlay = active && <div className="content-loading-boundary__overlay">{loader}</div>;
  return <section ref={attachBoundary} className={`content-loading-boundary ${className}`}>
    <div className="content-loading-boundary__content" inert={active || undefined} aria-busy={active || undefined}>
      {children}
    </div>
    {overlayHost ? createPortal(overlay, overlayHost) : overlay}
  </section>;
}

/** A neutral backdrop for a first load, before there is saved content to retain. */
export function ContentLoadingSkeleton() {
  return <div className="overflow-hidden rounded-card border border-line" aria-hidden="true">
    <div className="border-b border-line p-5"><div className="h-3 w-36 rounded bg-n-100" /></div>
    {[0, 1, 2, 3].map((row) => <div key={row} className="flex gap-8 border-b border-line p-5 last:border-0">
      <div className="h-3 w-2/5 rounded bg-n-100" /><div className="h-3 w-1/5 rounded bg-n-100" />
    </div>)}
  </div>;
}

function RunElapsed({ startedAt, queuedAt }) {
  const [now, setNow] = useState(Date.now);
  const since = Date.parse(startedAt || queuedAt);
  useEffect(() => {
    if (!Number.isFinite(since)) return;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [since]);
  if (!Number.isFinite(since)) return null;
  const seconds = Math.max(0, Math.floor((now - since) / 1000));
  return <span className="shrink-0 text-xs tabular-nums text-ink-3" role="timer">
    {startedAt ? "Elapsed" : "Queued"} {Math.floor(seconds / 60)}m {seconds % 60}s
  </span>;
}

const OUTCOME_LABELS = { completed: "Completed", waiting: "Waiting for your input", failed: "Run stopped", cancelled: "Cancelled" };

/** A persistent, non-modal progress view confined to the current page body. */
export function RunProgressPanel({ title, steps = [], message, terminal, onStop, stopping = false, error, startedAt, queuedAt }) {
  const [host, setHost] = useState(null);
  const attach = useCallback((node) => setHost(node?.closest("[data-content-page]") ?? null), []);
  const entries = steps.length ? steps : !terminal && message ? [{ id: "run-status", message, status: "current" }] : [];
  const historyRef = useRef(null);
  const followProgress = useRef(true);
  useEffect(() => {
    const history = historyRef.current;
    if (history && followProgress.current) history.scrollTop = history.scrollHeight;
  }, [steps, message, host]);
  const current = entries.findLast((entry) => entry.status === "current");
  const statusMessage = terminal ? terminal.message : current?.message || message;
  const panel = <div className="content-loading-boundary__overlay" data-run-progress>
    <section className="content-loader run-progress-panel text-ink" aria-label={title} aria-busy={!terminal}>
      <header className="flex shrink-0 items-start gap-3.5 border-b border-line px-6 py-5">
        <span className="mt-0.5 shrink-0" aria-hidden="true">{!terminal ? <Spinner size={32} /> : terminal.status === "completed" ? <CheckIcon className="size-8 text-success-700" /> : <ExclamationTriangleIcon className={`size-8 ${terminal.status === "failed" ? "text-danger-700" : "text-ink-3"}`} />}</span>
        <div className="min-w-0 flex-1" role="status">
          <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-primary-ink">{terminal ? OUTCOME_LABELS[terminal.status] : "AIAE working"}</p>
          <h2 className="mt-1 type-section-title">{title}</h2>
          {statusMessage && <p className="mt-1 type-subtitle break-words">{statusMessage}</p>}
          {!terminal && current?.progress && <>
            {current.progress.label && <p className="mt-1 text-xs text-ink-3">{current.progress.label}</p>}
            <progress className="mt-2 block h-1 w-full accent-primary-ink"
              aria-label={current.progress.unit || "Current step progress"} value={current.progress.completed} max={current.progress.total} />
          </>}
        </div>
        {!terminal && <RunElapsed startedAt={startedAt} queuedAt={queuedAt} />}
      </header>
      {(!terminal || entries.length > 0) && <div ref={historyRef} className="run-progress-panel__history px-6 py-4" role="region" aria-label="Progress history" tabIndex={0}
        onScroll={(event) => {
          const history = event.currentTarget;
          followProgress.current = history.scrollHeight - history.scrollTop - history.clientHeight < 40;
        }}>
        <h3 className="mb-3 text-[11px] font-semibold uppercase tracking-[0.06em] text-ink-3">Progress</h3>
        {!entries.length && <p role="status" className="type-subtitle">Waiting for progress updates.</p>}
        <ol aria-label="Workflow progress" className="space-y-3.5" aria-live="polite" aria-relevant="additions text">
          {entries.map((entry) => <li key={entry.id} className="flex items-start gap-3 text-ui" aria-current={entry === current ? "step" : undefined}>
            <span className="mt-0.5 shrink-0" aria-hidden="true">{entry.status === "done" ? <CheckIcon className="size-4 text-success-700" /> : entry.status === "failed" ? <ExclamationTriangleIcon className="size-4 text-danger-700" /> : <Spinner size={16} />}</span>
            <div className="min-w-0 flex-1 break-words">
              {entry.message}
              {!terminal && entry.draftPreview && <details className="mt-2">
                <summary className="cursor-pointer font-medium text-primary-ink">View draft pending review</summary>
                <div className="mt-2 whitespace-pre-wrap text-ink-2">{entry.draftPreview}</div>
              </details>}
            </div>
            {entry.status !== "current" && <span className={`shrink-0 text-xs ${entry.status === "done" ? "text-success-700" : "text-danger-700"}`}>{entry.status === "done" ? "Done" : "Stopped"}</span>}
          </li>)}
        </ol>
        {!terminal && error && <p role="alert" className="mt-3 text-ui text-danger-700">{error}</p>}
      </div>}
      {!terminal && <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line px-6 py-3">
        <p className="text-[11px] leading-4 text-ink-3">You can browse other sections while AIAE works.</p>
        {onStop && <button type="button" className="btn btn--secondary ml-auto" disabled={stopping} onClick={onStop}>{stopping ? "Stop requested" : "Stop"}</button>}
      </footer>}
    </section>
  </div>;
  return <div ref={attach}>{host ? createPortal(panel, host) : panel}</div>;
}

export default function ContentLoader({ title, message, processing = false, percent, action }) {
  return <div className="content-loader">
    <div className="flex items-start gap-3.5 px-5 pt-5 pb-4 sm:px-6">
      <span className="mt-0.5 shrink-0"><Spinner size={32} /></span>
      <div className="min-w-0 flex-1" role="status" aria-live="polite" aria-atomic="true">
        <h3 className="text-[16px] leading-6 font-semibold text-ink [overflow-wrap:anywhere]">{title || (processing ? "In progress" : "Loading")}</h3>
        {message && <p className="mt-1 text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">{message}</p>}
      </div>
      {Number.isFinite(percent) && <span className="shrink-0 text-sm font-semibold tabular-nums text-ink-2">{Math.max(0, Math.min(100, Math.round(percent)))}%</span>}
    </div>
    {action && <div className="flex justify-end border-t border-line px-5 py-3 sm:px-6">{action}</div>}
  </div>;
}
