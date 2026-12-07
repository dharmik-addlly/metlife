import { isActiveRun, isApproved } from "../Lifecycle/stages.js";

export function contextReviewState(state) {
  const contextPackage = state?.artifacts?.context_package;
  const packageApproved = Boolean(contextPackage?.approvals?.length) && isApproved(contextPackage);
  const active = (state?.runs ?? []).find((run) =>
    ["start_context", "submit_answers", "revise_context_package"].includes(run.action) && isActiveRun(run),
  );
  const base = { target: "package", packageApproved };
  return contextPackage
    ? { ...base, label: packageApproved ? "View Context package" : "Review Context package", disabled: false, hint: packageApproved ? "The approved Context package is available." : "Review the scope, rules and open decisions before approving." }
    : { ...base, label: active ? "Preparing Context package…" : "View Context status", disabled: Boolean(active), hint: active ? "The Context package is being drafted and checked." : "The Context package is not available yet." };
}
