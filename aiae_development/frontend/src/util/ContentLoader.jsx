import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { CheckIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { describeCurrentWork, runMilestones } from "../features/context/runProgress";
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

/** Show current work without tying the run to how long the dialog stays open. */
export function RunProgressPanel({ title, kind, latest, step, savedVersion, onViewVersion, autoOpen = false }) {
  const [open, setOpen] = useState(autoOpen);
  const current = describeCurrentWork(kind, latest, step);
  const dialog = useRef(null);
  const progressButton = useRef(null);
  const restoreFocus = useRef(false);
  useEffect(() => {
    if (!open) {
      if (restoreFocus.current) progressButton.current?.focus();
      return;
    }
    const node = dialog.current;
    node.showModal();
    node.querySelector("h2")?.focus({ preventScroll: true });
    return () => node.close();
  }, [open]);

  function close() {
    restoreFocus.current = true;
    dialog.current?.close();
    setOpen(false);
  }

  return <section className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line bg-surface px-4 py-2 sm:px-8" aria-label="Stage progress">
    <div className={`flex min-w-0 flex-1 items-start gap-2.5 sm:items-center ${open ? "invisible" : ""}`} role="status" aria-live="polite" aria-atomic="true">
      <span className="mt-1 shrink-0 sm:mt-0"><Spinner size={14} /></span>
      <div className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-0.5">
        <p className="text-sm font-semibold text-ink [overflow-wrap:anywhere]">{current}</p>
        {savedVersion != null && <p className="type-caption">Viewing saved Version {savedVersion}</p>}
      </div>
    </div>
    <button ref={progressButton} type="button" className={`link min-h-8 shrink-0 text-sm ${open ? "invisible" : ""}`} aria-haspopup="dialog"
      onClick={() => setOpen(true)}>View progress</button>
    {open && <dialog ref={dialog} aria-label={title} onCancel={(event) => { event.preventDefault(); close(); }}
      className="m-auto max-h-[85dvh] w-[calc(100%_-_2rem)] max-w-[440px] overflow-auto rounded-card border border-line bg-surface text-ink shadow-xl backdrop:bg-[rgb(16_24_40/0.38)]">
      <header className="flex items-center justify-between gap-4 border-b border-line px-5 py-3 sm:px-6">
        <h2 tabIndex={-1} className="type-section-title outline-none">{title}</h2>
        <button type="button" className="icon-btn -mr-1 shrink-0" aria-label="Close progress" onClick={close}>
          <XMarkIcon className="size-5" aria-hidden="true" />
        </button>
      </header>
      <div className="px-5 py-5 sm:px-6">
        <p className="text-base font-semibold leading-6 [overflow-wrap:anywhere]" role="status" aria-live="polite" aria-atomic="true">{current}</p>
        <ol aria-label="Stage steps" className="mt-4 divide-y divide-line border-y border-line">
          {runMilestones(kind, latest, step).map(({ label, status }) => <li key={label} aria-current={status === "current" ? "step" : undefined}
            className={`flex min-h-9 items-center gap-2.5 py-2 text-sm ${status === "current" ? "font-semibold text-primary-ink" : "text-ink-2"}`}>
            <span className="grid size-4 shrink-0 place-items-center" aria-hidden="true">
              {status === "done" ? <CheckIcon className="size-4 text-success-700" /> : status === "current"
                ? <Spinner size={14} className="motion-reduce:animate-none!" /> : <span className="size-1.5 rounded-full border border-line-strong" />}
            </span>
            <span className="min-w-0 flex-1">{label}</span>
            <span className="shrink-0 text-xs">{status === "done" ? "Done" : status === "current" ? "In progress" : "Waiting"}</span>
          </li>)}
        </ol>
        <p className="type-caption mt-3">AIAE keeps working when you close this window.</p>
      </div>
      <footer className="flex flex-wrap justify-end gap-2 border-t border-line bg-n-25 px-5 py-3 sm:px-6">
        {onViewVersion && <button type="button" className="btn btn--secondary" onClick={() => { close(); onViewVersion(); }}>
          View Version {savedVersion}
        </button>}
        <button type="button" className="btn btn--primary" onClick={close}>Continue working</button>
      </footer>
    </dialog>}
  </section>;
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
