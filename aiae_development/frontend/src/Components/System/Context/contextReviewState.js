import { isActiveRun, isApproved, isContextReviewRun } from "../Lifecycle/stages.js";

export function contextReviewState(state) {
  const contextPackage = state?.artifacts?.context_package;
  const packageApproved = Boolean(contextPackage?.approvals?.length) && isApproved(contextPackage);
  const active = (state?.runs ?? []).find((run) =>
    isContextReviewRun(run) && isActiveRun(run),
  );
  const preparingQuestions = state?.runs?.some((run) =>
    isActiveRun(run) && !isContextReviewRun(run) && (
      ["start_context", "submit_answers"].includes(run.action) || run.current_stage === "clarification"
    ),
  );
  const base = { target: "package", packageApproved };
  return contextPackage
    ? { ...base, label: packageApproved ? "View Context package" : "Review Context package", disabled: false, hint: packageApproved ? "The approved Context package is available." : "Review the scope, rules and open decisions before approving." }
    : { ...base, label: active ? "View Context review progress" : "View Context status", disabled: Boolean(preparingQuestions && !active), hint: active ? "The Context package is being drafted and checked." : "The Context package is not available yet." };
}
