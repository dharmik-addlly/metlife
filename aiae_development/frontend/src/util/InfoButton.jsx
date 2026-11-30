import { useEffect, useRef, useState } from "react";
import {
  InformationCircleIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";

const ICON = { strokeWidth: 1.75 };

/**
 * InfoButton — the small explanation control beside a label or heading.
 *
 * Opens a read-only popover with the same three parts the prototype uses:
 * what the item is, what to do, and what happens next. Escape, the close
 * button and a click outside all dismiss it.
 */
export default function InfoButton({
  title,
  what,
  action,
  next,
  whatLabel,
  actionLabel = "What to do",
  nextLabel = "What happens next",
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);
  const buttonRef = useRef(null);

  useEffect(() => {
    if (!open) return;

    const onPointerDown = (event) => {
      if (!wrapRef.current?.contains(event.target)) setOpen(false);
    };
    const onKeyDown = (event) => {
      if (event.key === "Escape") {
        setOpen(false);
        buttonRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);

    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <span ref={wrapRef} className="relative inline-flex shrink-0">
      <button
        ref={buttonRef}
        type="button"
        aria-label={`About ${title}`}
        title={`About ${title}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className={`grid h-6 w-6 place-items-center rounded-sm text-ink-3 transition-colors hover:bg-blue-50 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${
          open ? "bg-blue-50 text-primary" : ""
        }`}
      >
        <InformationCircleIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
      </button>

      {open && (
        <div
          role="dialog"
          aria-label={`About ${title}`}
          className="absolute top-full right-0 z-20 mt-2 w-[min(340px,calc(100vw-24px))] rounded-xl border border-line bg-raised p-4 text-left shadow-lg"
        >
          <div className="flex items-start justify-between gap-3">
            <h3 className="text-sm leading-[1.5] font-semibold text-ink">
              {title}
            </h3>
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                buttonRef.current?.focus();
              }}
              aria-label="Close explanation"
              className="-mt-1 -mr-1 grid h-7 w-7 shrink-0 place-items-center rounded-sm text-ink-2 transition-colors hover:bg-blue-50 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </button>
          </div>

          {what && (
            <>
              {whatLabel && (
                <h4 className="mt-3.5 mb-1 text-xs leading-[1.5] font-semibold text-ink">
                  {whatLabel}
                </h4>
              )}
              <p className="mt-2.5 text-[13px] leading-[1.65] text-ink-2">
                {what}
              </p>
            </>
          )}

          {action && (
            <>
              <h4 className="mt-3.5 mb-1 text-xs leading-[1.5] font-semibold text-ink">
                {actionLabel}
              </h4>
              <p className="text-[13px] leading-[1.65] text-ink-2">{action}</p>
            </>
          )}

          {next && (
            <>
              <h4 className="mt-3.5 mb-1 text-xs leading-[1.5] font-semibold text-ink">
                {nextLabel}
              </h4>
              <p className="text-[13px] leading-[1.65] text-ink-2">{next}</p>
            </>
          )}
        </div>
      )}
    </span>
  );
}
