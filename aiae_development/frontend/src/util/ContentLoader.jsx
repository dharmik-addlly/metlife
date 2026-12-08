import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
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

export default function ContentLoader({ title, message, steps = [], processing = false, percent, action }) {
  const currentStep = steps.at(-1);
  const currentMessage = currentStep?.message || message;
  const currentDone = processing && currentStep?.status === "completed";
  const history = steps.slice(0, -1);
  const activityList = useRef(null);
  useEffect(() => {
    if (activityList.current) activityList.current.scrollTop = activityList.current.scrollHeight;
  }, [history.length]);
  return <div className="content-loader">
    <div className="flex items-start gap-3.5 px-5 pt-5 pb-4 sm:px-6">
      <span className="mt-0.5 shrink-0">{currentDone
        ? <span className="grid h-8 w-8 place-items-center" aria-label="Completed"><span className="h-1.5 w-1.5 rounded-full bg-ink-3" /></span>
        : <Spinner size={32} />}</span>
      <div className="min-w-0 flex-1" role="status" aria-live="polite" aria-atomic="true">
        <p className="text-[11px] leading-4 font-semibold tracking-[0.07em] text-primary-ink uppercase">{processing ? "AIAE working" : "Loading"}</p>
        <h3 className="mt-1 text-[16px] leading-6 font-semibold text-ink [overflow-wrap:anywhere]">{processing ? currentMessage || "Waiting for progress…" : title}</h3>
        {!processing && message && <p className="mt-1 text-[13px] leading-5 text-ink-2 [overflow-wrap:anywhere]">{message}</p>}
      </div>
      {Number.isFinite(percent) && <span className="shrink-0 text-sm font-semibold tabular-nums text-ink-2">{Math.max(0, Math.min(100, Math.round(percent)))}%</span>}
    </div>
    {processing && history.length > 0 && <div className="border-t border-line px-5 py-4 sm:px-6">
      <p className="mb-3 text-[11px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">Activity</p>
      <ul ref={activityList} tabIndex={0} aria-label="Activity" className="max-h-56 space-y-3 overflow-y-auto pr-2">
        {history.map((step) => <li key={step.id} className="flex items-start gap-2.5 text-[13px] leading-5">
          <span className="mt-0.5 grid h-4 w-4 shrink-0 place-items-center" aria-label={step.status === "completed" ? "Completed" : "In progress"}>
            {step.status === "completed" ? <span className="h-1.5 w-1.5 rounded-full bg-ink-3" /> : <Spinner size={14} />}
          </span>
          <span className="min-w-0 flex-1 text-ink-2 [overflow-wrap:anywhere]">{step.message}</span>
        </li>)}
      </ul>
    </div>}
    {action && <div className="flex justify-end border-t border-line px-5 py-3 sm:px-6">{action}</div>}
  </div>;
}
