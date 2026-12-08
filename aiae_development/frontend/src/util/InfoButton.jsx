import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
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
 * Hover mode also opens on keyboard focus; the portal avoids clipped panels.
 */
export default function InfoButton({
  title,
  what,
  action,
  next,
  whatLabel,
  actionLabel = "What to do",
  nextLabel = "What happens next",
  openOnHover = false,
}) {
  const [open, setOpen] = useState(false);
  const [position, setPosition] = useState(null);
  const panelId = useId();
  const positioned = Boolean(position);
  const wrapRef = useRef(null);
  const buttonRef = useRef(null);
  const panelRef = useRef(null);
  const restoreFocus = useRef(false);

  useLayoutEffect(() => {
    if (!open) return;
    const place = () => {
      const button = buttonRef.current.getBoundingClientRect();
      const panel = panelRef.current.getBoundingClientRect();
      const left = Math.max(12, Math.min(button.left, innerWidth - panel.width - 12));
      const preferredTop = button.bottom + panel.height + 8 <= innerHeight - 12 ? button.bottom + 8 : button.top - panel.height - 8;
      const top = Math.max(12, Math.min(preferredTop, innerHeight - panel.height - 12));
      setPosition((current) => current?.left === left && current?.top === top ? current : { left, top });
    };
    place();
    const observer = new ResizeObserver(place);
    observer.observe(panelRef.current);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => { observer.disconnect(); window.removeEventListener("resize", place); window.removeEventListener("scroll", place, true); };
  }, [open]);

  useEffect(() => {
    if (open && positioned && !openOnHover) panelRef.current?.focus();
  }, [open, openOnHover, positioned]);

  useLayoutEffect(() => {
    if (!open && restoreFocus.current) {
      restoreFocus.current = false;
      buttonRef.current?.focus();
    }
  }, [open]);

  const leave = (event) => {
    const related = event.relatedTarget instanceof Node ? event.relatedTarget : null;
    if (wrapRef.current?.contains(related) || panelRef.current?.contains(related)) return;
    if (buttonRef.current === document.activeElement && buttonRef.current.matches(":focus-visible")) return;
    setOpen(false);
  };

  useEffect(() => {
    if (!open) return;

    const onPointerDown = (event) => {
      if (!wrapRef.current?.contains(event.target) && !panelRef.current?.contains(event.target)) setOpen(false);
    };
    const onKeyDown = (event) => {
      if (event.key === "Escape" && !event.defaultPrevented) {
        event.preventDefault();
        event.stopPropagation();
        restoreFocus.current = !openOnHover;
        setOpen(false);
      }
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown, true);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown, true);
    };
  }, [open, openOnHover]);

  return (
    <span ref={wrapRef} className="relative inline-flex shrink-0"
      onMouseEnter={openOnHover ? () => setOpen(true) : undefined}
      onMouseLeave={openOnHover ? leave : undefined}>
      <button
        ref={buttonRef}
        type="button"
        aria-label={`About ${title}`}
        title={openOnHover ? undefined : `About ${title}`}
        aria-haspopup={openOnHover ? undefined : "dialog"}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        aria-describedby={openOnHover && open ? panelId : undefined}
        onFocus={openOnHover ? (event) => { if (event.currentTarget.matches(":focus-visible")) setOpen(true); } : undefined}
        onBlur={openOnHover ? leave : undefined}
        onClick={() => setOpen((value) => openOnHover ? true : !value)}
        className={`grid h-6 w-6 pointer-coarse:h-11 pointer-coarse:w-11 place-items-center rounded-sm text-ink-3 transition-colors hover:bg-blue-50 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary ${
          open ? "bg-blue-50 text-primary" : ""
        }`}
      >
        <InformationCircleIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
      </button>

      {open && createPortal(
        <div
          ref={panelRef}
          id={panelId}
          role={openOnHover ? "tooltip" : "dialog"}
          tabIndex={openOnHover ? undefined : -1}
          aria-label={`About ${title}`}
          aria-describedby={!openOnHover && what ? `${panelId}-description` : undefined}
          onMouseEnter={openOnHover ? () => setOpen(true) : undefined}
          onMouseLeave={openOnHover ? leave : undefined}
          className="fixed z-[80] max-h-[calc(100dvh-24px)] w-[min(340px,calc(100vw-24px))] overflow-y-auto rounded-card border border-line bg-raised p-4 text-left shadow-lg [overflow-wrap:anywhere]"
          style={{ left: position?.left ?? 0, top: position?.top ?? 0, visibility: position ? "visible" : "hidden" }}
        >
          <div className="flex items-start justify-between gap-3">
            <h3 className="text-sm leading-[1.5] font-semibold text-ink">
              {title}
            </h3>
            {!openOnHover && <button
              type="button"
              onClick={() => {
                restoreFocus.current = true;
                setOpen(false);
              }}
              aria-label="Close explanation"
              className="-mt-1 -mr-1 grid h-7 w-7 shrink-0 place-items-center rounded-sm text-ink-2 transition-colors hover:bg-blue-50 hover:text-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </button>}
          </div>

          {what && (
            <>
              {whatLabel && (
                <h4 className="mt-3.5 mb-1 text-xs leading-[1.5] font-semibold text-ink">
                  {whatLabel}
                </h4>
              )}
              <p id={`${panelId}-description`} className="mt-2.5 text-[13px] leading-[1.65] text-ink-2">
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
        </div>, document.body,
      )}
    </span>
  );
}
