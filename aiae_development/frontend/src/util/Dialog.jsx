import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { XMarkIcon } from "@heroicons/react/24/outline";
import { useExit } from "./useExit";

const ICON = { strokeWidth: 1.75 };

/**
 * Dialog — a modal that asks for one decision.
 *
 * Used where the page cannot carry the change inline: adding a person,
 * editing a default, confirming a removal. Escape and a click on the backdrop
 * both close it, and focus moves inside on open so the keyboard works without
 * hunting for the first field.
 *
 *   <Dialog
 *     title="Add person"
 *     onClose={close}
 *     footer={
 *       <>
 *         <button className="btn btn--secondary" onClick={close}>Cancel</button>
 *         <button className="btn btn--primary" onClick={save}>Add person</button>
 *       </>
 *     }
 *   >
 *     <form>…</form>
 *   </Dialog>
 *
 * `footer` is optional; a dialog with none closes from the header button only.
 */
export default function Dialog({
  title,
  description,
  onClose,
  footer,
  /** A dialog holding something wide, such as a diagram. */
  wide = false,
  /** Let the dialog be as tall as its content instead of filling the window. */
  fit = false,
  /** Larger again than `wide`, for a workspace such as a code editor. */
  xl = false,
  children,
}) {
  const panelRef = useRef(null);
  const [closing, requestClose] = useExit(onClose);

  // The key handler always calls the latest close, so it never has to be
  // re-registered. Re-running this on every parent render would also refocus the
  // first control each time, pulling the cursor out of whatever is being typed in.
  const closeRef = useRef(requestClose);

  useEffect(() => {
    closeRef.current = requestClose;
  });

  useEffect(() => {
    const onKey = (e) => {
      const menuOpen = [...document.querySelectorAll('[role="menu"]')].some((menu) => menu.getClientRects().length);
      if (e.key === "Escape" && !menuOpen) closeRef.current();
    };

    document.addEventListener("keydown", onKey);

    // Focus the first control once, as the dialog opens, so the form is
    // immediately usable.
    panelRef.current?.querySelector("input, select, textarea, button")?.focus();

    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return createPortal(
    <div
      data-closing={closing || undefined}
      className="fixed inset-0 z-[70] grid place-items-center p-4"
    >
      <div
        className="scrim absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={requestClose}
        aria-hidden="true"
      />

      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className={`dialog-panel relative flex w-full flex-col overflow-hidden rounded-card border border-line bg-surface shadow-xl ${
          xl
            ? "h-[min(94dvh,1040px)] max-w-[1600px]"
            : wide
              ? fit
                ? "h-auto max-h-[90dvh] max-w-[1240px]"
                : "h-[min(90dvh,880px)] max-w-[1240px]"
              : "max-h-[min(86dvh,720px)] max-w-[520px]"
        }`}
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div className="min-w-0">
            <h2 className="type-section-title">
              {title}
            </h2>
            {description && (
              <p className="mt-1 type-subtitle">
                {description}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={requestClose}
            aria-label="Close"
            className="icon-btn -mr-1.5 -mt-1"
          >
            <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
        </div>

        <div
          className={
            wide
              ? `flex min-h-0 flex-1 flex-col px-4 py-4 ${
                  fit ? "overflow-y-auto" : "overflow-hidden"
                }`
              : "min-h-0 flex-1 overflow-y-auto px-6 py-5"
          }
        >
          {children}
        </div>

        {footer && (
          <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-line bg-n-25 px-6 py-3">
            {footer}
          </div>
        )}
      </div>
    </div>,
    document.body,
  );
}
