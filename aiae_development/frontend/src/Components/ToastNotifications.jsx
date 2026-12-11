import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { feedbackEpoch, subscribeFeedback } from "../features/notifications/workflowFeedback";
import {
  CheckCircleIcon, ExclamationTriangleIcon, InformationCircleIcon,
  XCircleIcon, XMarkIcon, ArrowRightIcon, BellIcon,
} from "@heroicons/react/24/outline";

import { NOTIFICATION_SCENARIOS } from "../features/notifications/toastScenarios";
export { NOTIFICATION_SCENARIOS };

const ToastContext = createContext(null);
const ICONS = {
  success: CheckCircleIcon,
  warning: ExclamationTriangleIcon,
  error: XCircleIcon,
  action: ExclamationTriangleIcon,
  info: InformationCircleIcon,
};
// Status is communicated by the icon and a very light body tint only.
// The card and icon container retain neutral borders across every level.
const VISUALS = {
  success: { tint: "bg-success-50/40", iconSurface: "bg-success-50/60", color: "text-success-700", label: "Completed" },
  warning: { tint: "bg-warning-50/35", iconSurface: "bg-warning-50/60", color: "text-warning-700", label: "Attention" },
  error: { tint: "bg-danger-50/35", iconSurface: "bg-danger-50/60", color: "text-danger-700", label: "Failed" },
  action: { tint: "bg-warning-50/35", iconSurface: "bg-warning-50/60", color: "text-warning-700", label: "Action required" },
  info: { tint: "bg-blue-25/50", iconSurface: "bg-blue-25", color: "text-blue-700", label: "Update" },
};

import metlifeLogo from "../assets/metlife-logo.svg";

/** MetLife mark from assets. */
function MetLifeMark({ className = "h-[21px] w-5" }) {
  return <img src={metlifeLogo} alt="" aria-hidden="true" className={className} />;
}

/** ToastProvider controls the visible stack. Default timeout is 5s; actions remain visible for 8s. */
export function ToastProvider({ children, position = "top-right", maxVisible = 4 }) {
  const [items, setItems] = useState([]);
  const ownEpoch = feedbackEpoch();
  const idRef = useRef(0);
  const keys = useRef(new Map());
  const timers = useRef(new Map());
  const deadlines = useRef(new Map());
  const remaining = useRef(new Map());

  const dismiss = useCallback((id) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
    deadlines.current.delete(id);
    remaining.current.delete(id);
    for (const [key, value] of keys.current) if (value === id) keys.current.delete(key);
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback((notification) => {
    if (ownEpoch !== feedbackEpoch() || !notification || typeof notification !== "object") return null;
    const id = (notification.key && keys.current.get(notification.key)) || ++idRef.current;
    if (notification.key) keys.current.set(notification.key, id);
    clearTimeout(timers.current.get(id));
    remaining.current.delete(id);
    deadlines.current.delete(id);
    const kind = notification.kind || (notification.level === "action" ? "action" : notification.level) || "info";
    const duration = notification.duration === undefined
      ? (kind === "action" || kind === "error" || kind === "warning" ? 8000 : 5000)
      : notification.duration;
    const item = { ...notification, id, kind };
    setItems((current) => [...current.filter((toast) => toast.id !== id), item].slice(-Math.max(1, maxVisible)));
    if (duration > 0) {
      const timer = setTimeout(() => dismiss(id), duration);
      timers.current.set(id, timer);
      deadlines.current.set(id, Date.now() + duration);
    }
    return id;
  }, [dismiss, maxVisible, ownEpoch]);

  const notifyScenario = useCallback((scenarioKey, overrides = {}) => {
    const scenario = NOTIFICATION_SCENARIOS.find((s) => s.scenario === scenarioKey);
    if (!scenario) {
      console.warn(`Unknown toast scenario: ${scenarioKey}`);
      return null;
    }
    return notify({ ...scenario, ...overrides });
  }, [notify]);

  useEffect(() => () => {
    timers.current.forEach((timer) => clearTimeout(timer));
    timers.current.clear();
  }, []);

  useEffect(() => subscribeFeedback(notify), [notify]);
  useEffect(() => {
    const reset = () => {
      timers.current.forEach(clearTimeout);
      timers.current.clear();
      deadlines.current.clear();
      remaining.current.clear();
      keys.current.clear();
      setItems([]);
    };
    window.addEventListener("aiae:feedback-reset", reset);
    return () => window.removeEventListener("aiae:feedback-reset", reset);
  }, []);
  const pause = useCallback((id) => {
    if (!deadlines.current.has(id)) return;
    remaining.current.set(id, Math.max(0, deadlines.current.get(id) - Date.now()));
    clearTimeout(timers.current.get(id));
    deadlines.current.delete(id);
  }, []);
  const resume = useCallback((id) => {
    if (!remaining.current.has(id)) return;
    const duration = remaining.current.get(id);
    remaining.current.delete(id);
    deadlines.current.set(id, Date.now() + duration);
    timers.current.set(id, setTimeout(() => dismiss(id), duration));
  }, [dismiss]);

  const positions = {
    "top-right": "top-4 right-4 sm:top-6 sm:right-6",
    "top-left": "top-4 left-4 sm:top-6 sm:left-6",
    "bottom-right": "bottom-4 right-4 sm:bottom-6 sm:right-6",
    "bottom-left": "bottom-4 left-4 sm:bottom-6 sm:left-6",
  };

  return (
    <ToastContext.Provider value={{ notify, notifyScenario, dismiss }}>
      {children}
      {typeof document !== "undefined" && createPortal(
        <div
          className={`pointer-events-none fixed z-[9999] flex w-[calc(100vw-2rem)] max-w-[390px] flex-col gap-2 ${positions[position] || positions["top-right"]}`}
          aria-label="Notifications"
        >
          {items.map((item) => {
            const style = VISUALS[item.kind] || VISUALS.info;
            const Icon = ICONS[item.kind] || BellIcon;
            return (
              <section
                key={item.id}
                onMouseEnter={() => pause(item.id)}
                onMouseLeave={(event) => { if (!event.currentTarget.contains(document.activeElement)) resume(item.id); }}
                onFocusCapture={() => pause(item.id)}
                onBlurCapture={(event) => { if (!event.currentTarget.contains(event.relatedTarget) && !event.currentTarget.matches(":hover")) resume(item.id); }}
                role={item.kind === "error" || item.kind === "action" ? "alert" : "status"}
                aria-label={`${style.label}: ${item.title}`}
                className="pointer-events-auto min-w-0 overflow-hidden rounded-[14px] border border-line bg-surface text-ink shadow-[0_14px_40px_-16px_rgba(15,35,65,0.28),0_4px_12px_-6px_rgba(15,35,65,0.12)]"
              >
                {/* MetLife identity: quiet, consistent, and never status-colored. */}
                <div className="flex min-w-0 items-center gap-2.5 px-4 pt-3 pb-2.5">
                  <MetLifeMark className="h-[19px] w-[18px] shrink-0" />
                  <span className="text-[12px] font-bold tracking-[-0.025em] text-ink">MetLife</span>
                  <span className="mx-0.5 h-3.5 w-px bg-line" aria-hidden="true" />
                  <span className="min-w-0 truncate text-[10px] font-semibold uppercase tracking-[0.075em] text-ink-3">
                    {item.category || "Notification"}
                  </span>
                  <button
                    type="button"
                    aria-label={`Dismiss ${item.title}`}
                    onClick={() => dismiss(item.id)}
                    className="ml-auto grid h-7 w-7 shrink-0 place-items-center rounded-lg text-ink-3 transition-colors hover:bg-n-50 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                  >
                    <XMarkIcon className="h-4 w-4" aria-hidden="true" strokeWidth={1.8} />
                  </button>
                </div>

                {/* Only the content area is subtly tinted. No colored borders or bars. */}
                <div className={`mx-2 mb-2 rounded-[10px] ${style.tint} px-3 py-3.5`}>
                  <div className="flex min-w-0 items-start gap-3">
                    <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-[10px] ${style.iconSurface}`}>
                      <Icon className={`h-[19px] w-[19px] ${style.color}`} aria-hidden="true" strokeWidth={1.9} />
                    </span>
                    <div className="min-w-0 flex-1 pt-px">
                      <p className={`text-[10px] font-semibold uppercase tracking-[0.085em] ${style.color}`}>
                        {style.label}
                      </p>
                      <p className="mt-1 text-[14px] leading-[20px] font-semibold tracking-[-0.012em] text-ink">
                        {item.title}
                      </p>
                      {item.detail && (
                        <p className="mt-1 text-[12px] leading-[19px] text-ink-2">{item.detail}</p>
                      )}
                      {item.actionLabel && typeof item.onAction === "function" && (
                        <button
                          type="button"
                          onClick={() => { item.onAction(); dismiss(item.id); }}
                          className="mt-3 inline-flex min-h-8 items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-[12px] font-semibold text-primary shadow-sm transition-colors hover:bg-n-25 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                        >
                          {item.actionLabel}
                          <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </section>
            );
          })}
        </div>,
        document.body,
      )}
    </ToastContext.Provider>
  );
}

/** Use from any component within ToastProvider. */
export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error("useToast must be used within <ToastProvider>.");
  return ctx;
}

/** Optional preview: one press cycles through all available scenario templates. */
export function DemoToastButton({ label = "Test toast", className = "btn btn--secondary btn--sm" }) {
  const { notifyScenario } = useToast();
  const index = useRef(0);
  return (
    <button type="button" className={className} onClick={() => {
      const scenario = NOTIFICATION_SCENARIOS[index.current % NOTIFICATION_SCENARIOS.length];
      notifyScenario(scenario.scenario, { detail: `Demo ${index.current % NOTIFICATION_SCENARIOS.length + 1}/${NOTIFICATION_SCENARIOS.length}: ${scenario.detail}` });
      index.current += 1;
    }}>
      {label}
    </button>
  );
}

/** Notification templates are UI examples; call notifyScenario only after a real app event. */
export const TOAST_SCENARIO_KEYS = NOTIFICATION_SCENARIOS.map((item) => item.scenario);
