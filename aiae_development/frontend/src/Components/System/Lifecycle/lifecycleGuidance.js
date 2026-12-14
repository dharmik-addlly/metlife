import { canEditSection, sectionReviewerLabel } from "../../../features/context/reviewAuthority.js";
import { backendStages, isActiveRun, isApproved, isStageFailure, latestStageRun, lifecycleViews } from "./stages.js";

export const guidanceViews = {
  ...lifecycleViews,
  "context/inputs": { title: "Inputs", kind: "source_document", stage: "intake", next: "context/clarification" },
  "context/clarification": { title: "Clarification questions", kind: "clarification", stage: "context", next: "context/package" },
};

const pluralKinds = new Set(["source_document", "clarification", "data_source_catalog", "requirement_baseline", "test_case_baseline"]);
const statement = (view, status) => `${view.title} ${pluralKinds.has(view.kind) ? "are" : "is"} ${status}.`;

export function isSectionComplete(state, view) {
  if (view.kind === "source_document") return Boolean(state.clarification || state.artifacts?.context_package || backendStages.indexOf(state.current_stage) > 0);
  if (view.kind === "clarification") return Boolean(state.artifacts?.context_package || state.clarification?.required > 0 && state.clarification.answered >= state.clarification.required);
  if (view.kind === "data_source_catalog") return Boolean(state.artifacts?.data_mapping_feasibility);
  return isApproved(state.artifacts?.[view.kind]);
}

function pendingMessage(system, user, state, view) {
  const responsible = sectionReviewerLabel(system, view.kind);
  const mine = canEditSection(system, user, view.kind);
  const artifact = state.artifacts?.[view.kind];
  const run = latestStageRun(state.runs ?? [], view);
  if (run && isActiveRun(run)) return `AIAE is preparing ${view.title}. ${mine ? "You can review the results when they are ready." : `${responsible} will review the results when they are ready.`}`;
  if (isStageFailure(run)) return `${view.title} needs attention. ${mine ? "Review the issue and retry when ready." : `${responsible} is responsible for reviewing the issue and retrying. No action is required from you.`}`;
  if (artifact?.approvals?.some((approval) => approval.status === "changes_requested")) return `Changes have been requested to ${view.title}. ${mine ? "Review the feedback before preparing an updated version." : `${responsible} will review the feedback and arrange the update. You have read-only access.`}`;
  if (artifact?.approvals?.some((approval) => approval.status === "pending" && !approval.review_waived)) return `${statement(view, "awaiting approval")} ${mine ? "Review the section and record your decision." : `${responsible} is responsible for the review and approval. You have read-only access.`}`;
  const task = view.kind === "source_document" ? "providing the project documents"
    : view.kind === "clarification" ? "answering the clarification questions"
      : view.kind === "data_source_catalog" ? "selecting the source files for Field mapping"
        : view.kind === "build_candidate" ? "starting Code build and reviewing the build"
          : `reviewing and approving ${view.title} when it is ready`;
  const ownTask = view.kind === "source_document" ? "Add the project documents to start analysis."
    : view.kind === "clarification" ? "Answer the required clarification questions to continue."
      : view.kind === "data_source_catalog" ? "Select the source files to prepare Field mapping."
        : view.kind === "build_candidate" ? "The implementation plan is approved. You can continue to Code build when its setup requirements are complete."
          : `${statement(view, "not ready for review yet")} The results will appear here when preparation is complete.`;
  return mine ? ownTask
    : `${responsible} is responsible for ${task}. No action is required from you at this stage.`;
}

/** Explain the actual work state; completed sections never describe future work as pending. */
export function lifecycleGuidance(system, user, state, view) {
  if (!view || !state) return { message: "", canContinue: false, label: "" };
  const done = isSectionComplete(state, view);
  const next = guidanceViews[view.next];
  if (!done) return { completed: false, message: pendingMessage(system, user, state, view), canContinue: false, label: "" };
  if (!next) return { completed: true, message: view.handover ? "Application testing is approved. View the tested application and available handover materials." : `${statement(view, "complete")} No further action is required in this section.`, canContinue: false, label: "" };
  const nextDone = isSectionComplete(state, next);
  const nextArtifact = state.artifacts?.[next.kind];
  const assigned = canEditSection(system, user, next.kind);
  const completion = ["source_document", "clarification", "data_source_catalog"].includes(view.kind) ? "complete" : "approved";
  const prefix = statement(view, completion);
  const canContinue = nextDone || assigned || Boolean(next.handover && isApproved(nextArtifact));
  return { completed: true, canContinue,
    label: next.handover ? "Open handover pack" : nextDone ? `View ${next.title}` : `Open ${next.title}`,
    message: next.handover ? `${prefix} Open Handover to view the tested application and the status of its handover materials.`
      : nextDone ? `${prefix} ${statement(next, "also complete")} You can view the saved results.`
        : `${prefix} ${pendingMessage(system, user, state, next)}`,
  };
}
