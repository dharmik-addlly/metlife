import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowsPointingInIcon, ArrowsPointingOutIcon } from "@heroicons/react/24/outline";
import { DiagramNodeDetails } from "./dockedPanels";

/** Fullscreen diagrams live above page headers; dropdown menus remain above them. */
export default function DiagramWorkspace({
  title, controls, toolbarActions, toolbarTarget, children, fitContent = false, canvasClassName = "overflow-auto",
  onNodeDetails, details, onExitFullscreen,
}) {
  const [fullscreen, setFullscreen] = useState(false);
  const panel = useRef(null);
  const toggle = useRef(null);
  const detailTrigger = useRef(null);
  const openDetails = (id, button) => {
    detailTrigger.current = button;
    onNodeDetails(id);
  };
  const focusToggle = useCallback(() => {
    if (!document.activeElement?.closest(".workspace-drawer")) toggle.current?.focus();
  }, []);
  const exitFullscreen = () => {
    setFullscreen(false);
    onExitFullscreen?.();
  };

  useEffect(() => {
    if (!fullscreen) {
      detailTrigger.current = null;
      return;
    }
    if (details || !detailTrigger.current) return;
    const id = detailTrigger.current.dataset.architectureNode;
    detailTrigger.current = null;
    // React Flow briefly hides or replaces nodes while the canvas resizes.
    // Restore the same node, unless the user has already focused another control.
    const deadline = performance.now() + 300;
    const restore = () => {
      const button = panel.current?.querySelector(`[data-architecture-node="${CSS.escape(id)}"]`);
      if (document.activeElement !== document.body && document.activeElement !== button) return;
      if (button && document.activeElement !== button) button.focus({ preventScroll: true });
      if (performance.now() < deadline) frame = requestAnimationFrame(restore);
    };
    let frame = requestAnimationFrame(restore);
    return () => cancelAnimationFrame(frame);
  }, [fullscreen, details]);

  useEffect(() => {
    if (!fullscreen) return;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    focusToggle();
    const onKeyDown = (event) => {
      const menuOpen = [...document.querySelectorAll('[role="menu"]')].some((menu) => menu.getClientRects().length);
      if (menuOpen || event.defaultPrevented) return;
      const drawer = panel.current.querySelector('.workspace-drawer[data-active="true"]:not([hidden])');
      if (event.key === "Escape") {
        if (drawer) return;
        event.preventDefault();
        setFullscreen(false);
      }
      if (event.key !== "Tab") return;
      const focusScope = drawer && window.matchMedia("(max-width: 767px)").matches ? drawer : panel.current;
      const controls = [...focusScope.querySelectorAll('button:not(:disabled), input:not(:disabled), textarea:not(:disabled), select:not(:disabled), a[href], [tabindex="0"]')]
        .filter((element) => element.getClientRects().length && !element.closest('[hidden], [inert]'));
      const first = controls[0];
      const last = controls.at(-1);
      if (!focusScope.contains(document.activeElement) || (event.shiftKey && document.activeElement === first)) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = overflow;
      document.removeEventListener("keydown", onKeyDown);
      requestAnimationFrame(focusToggle);
    };
  }, [fullscreen, focusToggle]);

  const Icon = fullscreen ? ArrowsPointingInIcon : ArrowsPointingOutIcon;
  const toolbar = <>
    {controls && <div className="flex min-w-0 flex-1 flex-wrap items-center gap-3">{controls}</div>}
    <button ref={toggle} type="button" className="btn btn--secondary btn--sm shrink-0" aria-haspopup={fullscreen ? undefined : "dialog"}
      onClick={fullscreen ? exitFullscreen : () => setFullscreen(true)}>
      <Icon className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
      {fullscreen ? "Exit full screen" : "Full screen"}
    </button>
    {toolbarActions?.({ exitFullscreen })}
  </>;
  const content = <section ref={panel} role={fullscreen ? "dialog" : "region"} aria-modal={fullscreen || undefined}
    aria-label={fullscreen ? `${title} full screen` : title}
    className={fullscreen ? "diagram-fullscreen fixed inset-0 z-[70] flex min-h-0 min-w-0 flex-col bg-surface" : `flex min-w-0 flex-col overflow-hidden border border-line bg-surface ${fitContent ? "min-h-0 max-h-full" : "min-h-[280px] flex-1"}`}>
    {(!toolbarTarget || fullscreen) && <header className="flex shrink-0 flex-wrap items-center gap-3 border-b border-line bg-n-25 px-4 py-2.5">
      <h3 className={fullscreen ? "text-[14px] font-semibold text-ink" : "sr-only"}>{title}</h3>
      {toolbar}
    </header>}
    <div className={`diagram-workspace-canvas min-h-0 min-w-0 flex-1 ${canvasClassName}`}>
      <DiagramNodeDetails.Provider value={fullscreen && onNodeDetails ? openDetails : null}>{children}</DiagramNodeDetails.Provider>
    </div>
    {fullscreen && details}
  </section>;
  return <>
    {toolbarTarget && !fullscreen && createPortal(toolbar, toolbarTarget)}
    {fullscreen ? createPortal(content, document.body) : content}
  </>;
}
