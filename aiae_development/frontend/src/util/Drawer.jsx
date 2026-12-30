import { useEffect, useLayoutEffect, useRef } from "react";
import { createPortal } from "react-dom";
import { XMarkIcon } from "@heroicons/react/24/outline";
import { useExit } from "./useExit";
import PaneSwitcher from "./PaneSwitcher";
import { getDockConversation, getDockSnapshot, setDockDetails, showDockPane, subscribeDock } from "./dockedPanels";

const ICON = { strokeWidth: 1.75 };
const panes = new Map();
let paneOrder = 0;

// Only the newest detail pane occupies the workspace. Portals keep a
// nested preview independent of its temporarily hidden parent drawer.
function syncDockedPanes() {
  const entries = [...panes.values()].sort((a, b) => a.order - b.order);
  const active = entries.at(-1);
  setDockDetails(Boolean(active));
  const conversation = getDockConversation();
  const chat = conversation?.node;
  const chatFirst = Boolean(chat && getDockSnapshot().front === "chat");
  const split = Boolean(active?.reviewDetails && active.side === "right" && chat && conversation.sideBySide && window.matchMedia("(min-width: 1280px)").matches);
  document.body.dataset.dockSplit = String(split);
  for (const pane of entries) {
    pane.node.hidden = pane !== active || (chatFirst && !split);
    pane.node.inert = pane.node.hidden;
    pane.node.dataset.active = String(pane === active && (!chatFirst || split));
  }
  if (chat) {
    chat.hidden = Boolean(active && !chatFirst && !split);
    chat.inert = chat.hidden;
  }
  const focusedPane = document.activeElement?.closest(".workspace-drawer, .conversation-panel");
  if (focusedPane?.hidden) {
    const visible = chatFirst ? chat : active?.node;
    const target = visible?.querySelector(`[data-dock-tab="${chatFirst ? "chat" : "details"}"]`)
      ?? visible?.querySelector("textarea:not(:disabled)")
      ?? visible?.querySelector("button:not(:disabled)");
    target?.focus();
  }
  const body = document.body;
  if (!active) {
    delete body.dataset.dockedDrawer;
    delete body.dataset.drawerClosing;
    delete body.dataset.drawerChatFirst;
    body.style.removeProperty("--drawer-requested-width");
    body.style.removeProperty("--drawer-sidebar-width");
    return;
  }
  body.dataset.dockedDrawer = active.side;
  // Keep the dock's space when closing details reveals an existing chat pane.
  body.dataset.drawerClosing = String(active.closing && !chat);
  body.dataset.drawerChatFirst = String(chatFirst);
  body.style.setProperty("--drawer-requested-width", `${active.width}px`);
  const main = document.querySelector(".dock-content");
  if (main) {
    const left = main.getBoundingClientRect().left - parseFloat(getComputedStyle(main).marginLeft || 0);
    body.style.setProperty("--drawer-sidebar-width", `${Math.max(0, left)}px`);
  }
}

export default function Drawer({
  title,
  description,
  header,
  footer,
  bodyRef,
  onClose,
  side = "right",
  width = 420,
  bodyClassName = "",
  besidePanel = false,
  reviewDetails = false,
  fullscreen = false,
  children,
}) {
  const panelRef = useRef(null);
  const wrapperRef = useRef(null);
  const order = useRef(null);
  if (order.current === null) order.current = ++paneOrder;
  // Keep this duration aligned with the drawer animations in theme.css.
  const [closing, closeDrawer] = useExit(onClose, 440);
  const requestClose = () => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) onClose();
    else closeDrawer();
  };

  // See Dialog: focus once on open, and call the latest close from the handler.
  const closeRef = useRef(requestClose);

  useEffect(() => {
    closeRef.current = requestClose;
  });

  useLayoutEffect(() => {
    if (fullscreen) return;
    const node = wrapperRef.current;
    const previousFocus = document.activeElement;
    if (!panes.size || order.current > Math.max(...[...panes.values()].map((pane) => pane.order))) showDockPane("details");
    panes.set(node, { node, width, side, reviewDetails, besidePanel: false, order: order.current, closing: false });
    syncDockedPanes();
    const observer = new ResizeObserver(syncDockedPanes);
    const main = document.querySelector(".dock-content");
    if (main) observer.observe(main);
    const unsubscribe = subscribeDock(syncDockedPanes);
    window.addEventListener("resize", syncDockedPanes);
    return () => {
      panes.delete(node);
      observer.disconnect();
      unsubscribe();
      window.removeEventListener("resize", syncDockedPanes);
      syncDockedPanes();
      if (previousFocus?.isConnected && !previousFocus.closest("[hidden]")) previousFocus.focus();
    };
  }, [width, side, fullscreen, reviewDetails]);

  useLayoutEffect(() => {
    if (fullscreen) return;
    const pane = panes.get(wrapperRef.current);
    if (pane) {
      pane.closing = closing;
      pane.besidePanel = besidePanel;
    }
    syncDockedPanes();
  }, [closing, besidePanel, fullscreen]);

  useEffect(() => {
    const onKey = (e) => {
      const menuOpen = [...document.querySelectorAll('[role="menu"]')].some((menu) => menu.getClientRects().length);
      const modalOpen = [...document.querySelectorAll('[aria-modal="true"]')]
        .some((dialog) => dialog.getClientRects().length && !dialog.contains(wrapperRef.current));
      const chatFocused = document.body.dataset.dockSplit === "true" && getDockConversation()?.node.contains(document.activeElement);
      if (e.key === "Escape" && !e.defaultPrevented && !chatFocused && !menuOpen && !modalOpen && wrapperRef.current?.dataset.active === "true") {
        e.preventDefault();
        closeRef.current();
      }
    };

    document.addEventListener("keydown", onKey);
    if (wrapperRef.current?.dataset.active === "true") panelRef.current
      ?.querySelector("button, [href], input, select, textarea")
      ?.focus();

    return () => document.removeEventListener("keydown", onKey);
  }, []);

  const content = (
    <div
      ref={wrapperRef}
      data-active={fullscreen || undefined}
      data-closing={closing || undefined}
      data-side={side}
      data-beside-panel={besidePanel || undefined}
      className="workspace-drawer fixed top-14 bottom-0 z-20 flex"
    >

      <div
        ref={panelRef}
        role="dialog"
        aria-modal="false"
        aria-label={title}
        style={{ "--slide": side === "left" ? -1 : 1 }}
        className="drawer-panel relative flex h-full min-w-0 w-full flex-col overflow-hidden border-l border-line bg-surface shadow-lg"
      >
        <div className="flex shrink-0 items-start justify-between gap-4 border-b border-line px-4 py-4">
          <div className="min-w-0">
            <h2 className="type-section-title [overflow-wrap:anywhere]">
              {title}
            </h2>
            {description && (
              <p className="mt-0.5 type-subtitle">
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

        {!fullscreen && <PaneSwitcher />}

        {header && (
          <div className="shrink-0 border-b border-line px-4 py-3">
            {header}
          </div>
        )}

        <div
          ref={bodyRef}
          className={`drawer-body min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4 ${bodyClassName}`}
        >
          {children}
        </div>

        {footer && (
          <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-line bg-n-25 px-4 py-3">
            {footer}
          </div>
        )}
      </div>
    </div>
  );
  return fullscreen ? content : createPortal(content, document.body);
}
