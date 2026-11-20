import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  CheckCircleIcon, ExclamationTriangleIcon, InformationCircleIcon,
  XCircleIcon, XMarkIcon, ArrowRightIcon, BellIcon,
} from "@heroicons/react/24/outline";

export const NOTIFICATION_SCENARIOS = [
  // Context and clarifications
  { scenario: "source_uploaded", category: "Context", level: "success", title: "New source uploaded", detail: "A document was added to the system and is awaiting analysis." },
  { scenario: "source_rejected", category: "Context", level: "warning", title: "Source needs attention", detail: "An uploaded source was rejected or needs to be replaced." },
  { scenario: "source_changed", category: "Context", level: "action", title: "An accepted source changed", detail: "Review the change before relying on the existing context." },
  { scenario: "clarification_requested", category: "Context", level: "action", title: "Clarification requested", detail: "AIAE needs an answer before it can finalize an assumption." },
  { scenario: "clarification_answered", category: "Context", level: "success", title: "Clarification answered", detail: "A question now has a recorded answer." },
  { scenario: "understanding_ready", category: "Context", level: "info", title: "Understanding ready for review", detail: "The evidence-backed understanding has been generated." },
  { scenario: "understanding_conflict", category: "Context", level: "action", title: "Conflicting evidence found", detail: "Two sources disagree and a decision is required." },
  { scenario: "pending_owner_missing", category: "Context", level: "action", title: "Pending input has no owner", detail: "Assign an owner and document the next step." },
  { scenario: "context_package_created", category: "Context", level: "success", title: "Context Package created", detail: "A versioned Context Package is available for review." },
  { scenario: "context_package_updated", category: "Context", level: "info", title: "Context Package updated", detail: "Source or clarification changes produced a new version." },
  { scenario: "context_approval_requested", category: "Approvals", level: "action", title: "Context approval requested", detail: "A named owner needs to review the Context Package." },
  { scenario: "context_approved", category: "Approvals", level: "success", title: "Context approved", detail: "The required owner signed off on the package." },
  { scenario: "context_changes_requested", category: "Approvals", level: "warning", title: "Changes requested to context", detail: "The reviewer requested revisions before approval." },
  // Requirements
  { scenario: "requirements_generated", category: "Requirements", level: "info", title: "Requirements generated", detail: "The requirement set is ready for review." },
  { scenario: "requirement_gap", category: "Requirements", level: "action", title: "Requirement has an open gap", detail: "A requirement needs a decision or additional evidence." },
  { scenario: "requirements_review_requested", category: "Approvals", level: "action", title: "Requirements approval requested", detail: "Review and sign off on the requirements version." },
  { scenario: "requirements_approved", category: "Approvals", level: "success", title: "Requirements approved", detail: "The requirement version was accepted." },
  { scenario: "requirements_reopened", category: "Requirements", level: "warning", title: "Requirements reopened", detail: "An approved requirement was reopened for changes." },
  // Data
  { scenario: "data_source_discovered", category: "Data", level: "info", title: "Data source discovered", detail: "AIAE identified another source system in the documents." },
  { scenario: "source_access_needed", category: "Data", level: "action", title: "Source access not confirmed", detail: "Confirm the source owner and permitted access before mapping." },
  { scenario: "field_sheet_needed", category: "Data", level: "action", title: "Field sheet required", detail: "A source's schema or field list is missing." },
  { scenario: "field_mapping_ready", category: "Data", level: "success", title: "Field mapping ready", detail: "The field mapping can be reviewed." },
  { scenario: "field_mapping_conflict", category: "Data", level: "warning", title: "Field mapping needs a decision", detail: "A mapped field has conflicting or missing source evidence." },
  { scenario: "data_flow_ready", category: "Data", level: "info", title: "Data flow ready", detail: "The data flow is available for inspection." },
  { scenario: "erd_ready", category: "Data", level: "info", title: "ER diagram generated", detail: "The data model diagram is available for review." },
  { scenario: "test_cases_locked", category: "Data", level: "success", title: "Test cases locked", detail: "The agreed test specification is locked for downstream use." },
  { scenario: "synthetic_data_ready", category: "Data", level: "info", title: "Synthetic dataset prepared", detail: "Generated test records and mock contracts are ready." },
  { scenario: "synthetic_placeholder", category: "Data", level: "warning", title: "Synthetic data contains placeholders", detail: "A field lacks a confirmed source; generated values remain placeholders." },
  { scenario: "synthetic_signoff_requested", category: "Approvals", level: "action", title: "Synthetic data approval required", detail: "Data Owner and Business Owner sign-off is needed." },
  { scenario: "synthetic_approved", category: "Approvals", level: "success", title: "Synthetic dataset approved", detail: "The accepted version is ready for the next stage." },
  // Design and plan
  { scenario: "architecture_ready", category: "Design", level: "info", title: "Architecture ready for review", detail: "A design version has been generated." },
  { scenario: "prototype_ready", category: "Design", level: "info", title: "Prototype available", detail: "The prototype and its versioned screens are ready." },
  { scenario: "design_changes_requested", category: "Design", level: "warning", title: "Design changes requested", detail: "Review the requested updates before proceeding." },
  { scenario: "plan_generated", category: "Plan", level: "info", title: "Build plan generated", detail: "Tasks, dependencies, risks and estimates are ready." },
  { scenario: "plan_dependency_blocked", category: "Plan", level: "action", title: "Build task blocked by a dependency", detail: "A required enabler or owner action is still outstanding." },
  { scenario: "plan_approval_requested", category: "Approvals", level: "action", title: "Build plan approval requested", detail: "The Business Owner or Technical Owner needs to sign off." },
  { scenario: "plan_approved", category: "Approvals", level: "success", title: "Build plan approved", detail: "The plan and test scenarios were signed off." },
  { scenario: "plan_reopened", category: "Plan", level: "warning", title: "Build plan reopened", detail: "The existing approval must be reviewed after changes." },
  // Build
  { scenario: "candidate_prepared", category: "Build", level: "info", title: "Build candidate prepared", detail: "The versioned candidate manifest is available for review." },
  { scenario: "candidate_changed", category: "Build", level: "warning", title: "Candidate changed after review", detail: "Review the new version and its proposed file changes." },
  { scenario: "candidate_checks_attached", category: "Build", level: "info", title: "Candidate check fixtures attached", detail: "Mock check records are available; no live CI run is implied." },
  { scenario: "candidate_check_failed", category: "Build", level: "action", title: "Candidate check requires attention", detail: "A recorded check failed or needs investigation." },
  { scenario: "g9_approval_requested", category: "Approvals", level: "action", title: "G9 Build Review approval required", detail: "Technical Owner and QA Lead review the exact candidate." },
  { scenario: "g9_approved", category: "Approvals", level: "success", title: "G9 Build Review approved", detail: "The candidate version was approved." },
  { scenario: "patch_baseline_mismatch", category: "Build", level: "action", title: "Patch baseline mismatch", detail: "Source files changed; the proposal must be refreshed before review." },
  { scenario: "development_environment_blocked", category: "Build", level: "action", title: "Development environment blocked", detail: "Required access, preview or runner setup is not ready." },
  { scenario: "development_environment_ready", category: "Build", level: "success", title: "Development environment ready", detail: "The required environment prerequisites have been verified." },
  // Tests
  { scenario: "testing_started", category: "Testing", level: "info", title: "Task tests started", detail: "Development validation has begun." },
  { scenario: "testing_completed", category: "Testing", level: "success", title: "Task tests completed", detail: "The test run finished and results are available." },
  { scenario: "testing_stopped", category: "Testing", level: "warning", title: "Test run stopped", detail: "Testing was cancelled or interrupted." },
  { scenario: "test_failure", category: "Testing", level: "action", title: "Test scenario failed", detail: "A failed scenario needs investigation and a recorded decision." },
  { scenario: "fix_proposed", category: "Testing", level: "action", title: "AI-proposed fix ready for review", detail: "Review the root cause, code diff, and re-test plan." },
  { scenario: "fix_changes_requested", category: "Testing", level: "warning", title: "Different fix requested", detail: "The proposed fix requires revision." },
  { scenario: "fix_approved", category: "Testing", level: "info", title: "Fix approved for re-test", detail: "The approved patch can be applied to the candidate." },
  { scenario: "retest_completed", category: "Testing", level: "success", title: "Re-test completed", detail: "The affected case was re-verified." },
  { scenario: "failed_case_accepted", category: "Testing", level: "warning", title: "Failed case accepted with reason", detail: "An accepted risk remains visible in the test record." },
  { scenario: "final_system_testing_ready", category: "Testing", level: "info", title: "Final system testing ready", detail: "Whole-candidate validation is ready to review." },
  { scenario: "final_system_testing_completed", category: "Testing", level: "success", title: "Final system testing recorded", detail: "AIAE-owned development checks were recorded." },
  { scenario: "external_sit_open", category: "Testing", level: "warning", title: "External SIT / QA checks remain open", detail: "MetLife-owned testing has not been recorded as passed." },
  // Evidence and handover
  { scenario: "evidence_report_ready", category: "Handover", level: "success", title: "Evidence report recorded", detail: "The versioned evidence report is available." },
  { scenario: "evidence_missing", category: "Handover", level: "action", title: "Evidence record incomplete", detail: "A required test outcome or issue decision is missing." },
  { scenario: "handover_ready", category: "Handover", level: "success", title: "Handover link ready", detail: "The read-only report link is available to share." },
  { scenario: "handover_link_copied", category: "Handover", level: "info", title: "Handover link copied", detail: "The report link was copied for sharing." },
  { scenario: "handover_requested_changes", category: "Handover", level: "action", title: "Handover changes requested", detail: "The recipient requested corrections or additional evidence." },
  // Cross-cutting
  { scenario: "agent_run_completed", category: "Activity", level: "success", title: "AIAE generation completed", detail: "A background generation step finished." },
  { scenario: "agent_run_failed", category: "Activity", level: "action", title: "AIAE generation failed", detail: "The task failed; review the error or retry." },
  { scenario: "owner_assigned", category: "Activity", level: "info", title: "Item assigned to you", detail: "You were assigned responsibility for an action." },
  { scenario: "comment_mention", category: "Activity", level: "info", title: "You were mentioned", detail: "A teammate mentioned you in a conversation." },
  { scenario: "deadline_approaching", category: "Activity", level: "action", title: "Action due soon", detail: "An assigned decision or approval is approaching its due date." },
];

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
  const idRef = useRef(0);
  const timers = useRef(new Map());

  const dismiss = useCallback((id) => {
    const timer = timers.current.get(id);
    if (timer) clearTimeout(timer);
    timers.current.delete(id);
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback((notification) => {
    if (!notification || typeof notification !== "object") return null;
    const id = ++idRef.current;
    const kind = notification.kind || (notification.level === "action" ? "action" : notification.level) || "info";
    const duration = notification.duration === undefined
      ? (kind === "action" || kind === "error" ? 8000 : 5000)
      : notification.duration;
    const item = { ...notification, id, kind };
    setItems((current) => [...current, item].slice(-Math.max(1, maxVisible)));
    if (duration > 0) {
      const timer = setTimeout(() => dismiss(id), duration);
      timers.current.set(id, timer);
    }
    return id;
  }, [dismiss, maxVisible]);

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
