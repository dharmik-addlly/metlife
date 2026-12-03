import { useEffect, useRef } from "react";
import { XMarkIcon } from "@heroicons/react/24/outline";
import { useExit } from "./useExit";

const ICON = { strokeWidth: 1.75 };

export default function Drawer({
  title,
  description,
  header,
  footer,
  bodyRef,
  onClose,
  side = "right",
  width = 560,
  bodyClassName = "",
  besidePanel = false,
  children,
}) {
  const panelRef = useRef(null);
  const [closing, requestClose] = useExit(onClose);

  // See Dialog: focus once on open, and call the latest close from the handler.
  const closeRef = useRef(requestClose);

  useEffect(() => {
    closeRef.current = requestClose;
  });

  useEffect(() => {
    const onKey = (e) => {
      const menuOpen = [...document.querySelectorAll('[role="menu"]')].some((menu) => menu.getClientRects().length);
      if (e.key === "Escape" && !menuOpen && panelRef.current === [...document.querySelectorAll('[role="dialog"]')].filter((dialog) => dialog.getClientRects().length).at(-1)) closeRef.current();
    };

    document.addEventListener("keydown", onKey);
    panelRef.current
      ?.querySelector("button, [href], input, select, textarea")
      ?.focus();

    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div
      data-closing={closing || undefined}
      className={`fixed inset-0 z-[70] ${besidePanel ? "hidden lg:flex lg:right-[420px]" : "flex"} ${
        side === "left" ? "justify-start" : "justify-end"
      }`}
    >
      <div
        className="scrim absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={requestClose}
        aria-hidden="true"
      />

      <div
        ref={panelRef}
        role="dialog"
        aria-modal={!besidePanel}
        aria-label={title}
        style={{ maxWidth: width, "--slide": side === "left" ? -1 : 1 }}
        className="drawer-panel relative flex h-full w-full flex-col overflow-hidden bg-surface shadow-xl"
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div className="min-w-0">
            <h2 className="break-words text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
              {title}
            </h2>
            {description && (
              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                {description}
              </p>
            )}
          </div>

          <button
            type="button"
            onClick={requestClose}
            aria-label="Close"
            className="icon-btn -mr-1.5 -mt-1 shrink-0"
          >
            <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
        </div>

        {header && (
          <div className="shrink-0 border-b border-line px-6 py-3">
            {header}
          </div>
        )}

        <div
          ref={bodyRef}
          className={`min-h-0 flex-1 overflow-y-auto overscroll-contain px-6 py-5 ${bodyClassName}`}
        >
          {children}
        </div>

        {footer && (
          <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-line bg-n-25 px-6 py-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
}
