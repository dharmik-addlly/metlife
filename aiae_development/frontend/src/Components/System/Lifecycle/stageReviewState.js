import { canApproveReview, canReview, namedReviewerIds } from "../../../features/context/reviewAuthority.js";
import { mapSystemMember, roleLabel } from "../../../features/systems/systemMappers.js";
import { isApproved, needsRecheck, prerequisiteStep, retryStageCommand } from "./stages.js";
import { architectureQuestions, reviewNoteGroups } from "./reviewNotes.js";
import { applyReviewAnswers, reviewCounts } from "./reviewNoteAnswers.js";

// A recheck is a decision on the exact pending revision. The service supplies
// its saved findings, keeping generated review text out of the user's comment.
const recheckComments = {
  data_flow_design: "Resolve the outstanding Data Flow review findings and recheck the affected paths.",
  requirement_baseline: "Resolve the outstanding Business Requirements review findings and recheck the affected stories.",
};

const nonblank = (value) => typeof value === "string" && Boolean(value.trim());
const populated = (value) => Array.isArray(value) && value.length > 0;
export const ARCHITECTURE_QUESTIONS_BLOCKER = "Resolve the outstanding architecture inputs before approval.";

export function architectureApprovalResolution({ artifact, document, answers, loading, error }) {
  const groups = reviewNoteGroups(document?.data, "architecture_design");
  if (!groups[0]?.notes.length) return null;
  if (loading) return { canRecheck: false, message: "Checking saved answers before the Architecture recheck." };
  if (error || !Array.isArray(answers)) return { canRecheck: false,
    message: "Could not verify saved answers. Open Review in conversation and retry the answer check." };
  const { open } = reviewCounts(applyReviewAnswers(groups, answers));
  if (open) return { canRecheck: false,
    message: `${open} ${open === 1 ? "question still needs" : "questions still need"} a saved answer. Open Review in conversation.` };
  return { canRecheck: true,
    message: `All questions have saved answers. Architecture Version ${artifact.revision} still has an approval hold. Recheck it to apply the saved decisions.` };
}

// Presentation readiness only. Reviewer authority and server approval gates still apply.
export function approvalBlocker({ artifact, kind, systemId, document, loading }) {
  if (!artifact) return "The review artifact is unavailable.";
  if (needsRecheck(artifact)) return "Complete the draft review and recheck it before approval.";
  if (artifact.requires_er_answers) return "Submit the saved ER answers for independent review before approval.";
  if (artifact.requires_architecture_answers) return ARCHITECTURE_QUESTIONS_BLOCKER;
  if (kind === "test_case_baseline" && artifact.test_approval_blocker) return artifact.test_approval_blocker;
  if (loading) return "Wait for this version to finish loading before approval.";
  if (document?.error) return "Load this version successfully before approval. Use Retry loading in the review page.";
  if (!document || document.artifactId !== artifact.artifact_id || document.systemId !== systemId || document.kind !== kind) {
    return "Load the current version before approval.";
  }
  return contentApprovalBlocker(kind, document.data);
}

function contentApprovalBlocker(kind, value) {
  if (value == null) return "This version has no review content.";
  let ready = false;
  switch (kind) {
    case "context_package": ready = nonblank(value); break;
    case "requirement_baseline": ready = typeof value === "string" && /^## REQ-\d+(?: · |\s*$)/m.test(value); break;
    case "test_case_baseline": ready = typeof value === "string" && /^## TC-\d+(?: · |\s*$)/m.test(value); break;
    case "data_mapping_feasibility":
      ready = Array.isArray(value.target_entities) && Array.isArray(value.mappings) &&
        (populated(value.target_entities) || populated(value.mappings) ||
          (nonblank(value.design_rationale) && populated(value.feature_feasibility)));
      break;
    case "data_flow_design": {
      if (!Array.isArray(value.steps)) break;
      if (!value.steps.length) {
        ready = value.start_step_id === null && !populated(value.unresolved_questions) &&
          populated(value.non_data_requirements) && value.non_data_requirements.every((item) => nonblank(item?.reason));
        break;
      }
      const ids = new Set(value.steps.map((step) => step?.step_id));
      ready = ids.size === value.steps.length && ids.has(value.start_step_id) && value.steps.every((step) =>
        nonblank(step?.step_id) && nonblank(step.name) && Array.isArray(step.transitions) &&
        step.transitions.every((edge) => ids.has(edge?.to_step_id)));
      break;
    }
    case "entity_relationship_design":
      if (populated(value.mapping_blockers)) return "Resolve the ER mapping blockers and recheck this version before approval.";
      ready = Array.isArray(value.entities) && Array.isArray(value.relationships) &&
        (populated(value.entities) || nonblank(value.design_rationale));
      break;
    case "architecture_design":
      if (value.unresolved_inputs != null && !Array.isArray(value.unresolved_inputs)) break;
      if (architectureQuestions(value.unresolved_inputs).length) return ARCHITECTURE_QUESTIONS_BLOCKER;
      ready = populated(value.views) && value.views.every((view) => populated(view?.nodes) ||
        (Array.isArray(view?.nodes) && nonblank(view.not_applicable?.reason) && populated(view.not_applicable?.evidence)));
      break;
    case "html_prototype": ready = populated(value.plan?.screens) && nonblank(value.preview); break;
    case "synthetic_dataset":
      ready = nonblank(value.title) && Array.isArray(value.tables) && (value.tables.length
        ? value.tables.every((table) => populated(table?.columns) && Array.isArray(table.rows) &&
          (table.rows.length > 0 || nonblank(table.record_count_rationale)))
        : populated(value.scenario_coverage));
      break;
    case "implementation_plan": ready = populated(value.plan?.tasks); break;
    case "build_candidate":
      if (value.status !== "checks_passed") return "Build checks must pass before approval.";
      ready = populated(value.checks);
      break;
    case "final_test_report":
      if (value.passed !== true) return "Application tests must pass before approval.";
      ready = populated(value.cases);
      break;
  }
  return ready ? null : "This version has no complete review content. Request changes to generate a reviewable version.";
}

function assignedReviewers(pending, reviewerName) {
  const ids = [...new Set(pending.flatMap(namedReviewerIds))];
  if (ids.length > 2) return ids.length + " assigned reviewers";
  if (ids.length) return ids.map(reviewerName).join(" or ");
  return pending.map((item) => roleLabel(item.role)).join(" or ");
}

function earlierDataDesignReview({ artifact, state, view, historical }) {
  if (historical || !artifact || state.current_stage !== "data_design" || (view.step !== "flow" && view.step !== "model")) {
    return null;
  }
  const mapping = state.artifacts?.data_mapping_feasibility;
  const flow = state.artifacts?.data_flow_design;
  if (mapping?.approvals?.length && !isApproved(mapping)) {
    return { path: "data/mapping", label: "Review Field mapping" };
  }
  if (view.step === "model" && flow?.approvals?.length && !isApproved(flow)) {
    return { path: "data/flow", label: "Review Data flow" };
  }
  return null;
}

export function stageReview({ artifact, state, view, system, user, historical }) {
  const approvals = artifact?.approvals ?? [];
  const pending = approvals.filter((item) => item.status === "pending");
  const decisions = approvals.filter((item) => item.status !== "pending");
  const hasPriorApproval = pending.length > 0 && decisions.some((item) => item.status === "approved");
  const changes = decisions.some((item) => item.status === "changes_requested");
  const eligible = approvals.filter((item) => item.status === "pending" || item.status === "approved");
  const needsApproval = !historical && view.action && pending.length > 0;
  let answerStage = null;
  if (needsApproval && view.kind === "entity_relationship_design" && artifact.requires_er_answers) answerStage = "ER";
  if (needsApproval && view.kind === "architecture_design" && artifact.requires_architecture_answers) answerStage = "Architecture";
  const answerArtifactId = answerStage ? artifact.artifact_id : null;
  const testBlocker = needsApproval && view.kind === "test_case_baseline" ? artifact.test_approval_blocker : null;
  const onHold = needsRecheck(artifact) || Boolean(answerArtifactId || testBlocker);
  // An earlier Data Design review can supersede a saved downstream diagram.
  const earlierDataReview = earlierDataDesignReview({ artifact, state, view, historical });
  const prerequisite = earlierDataReview || (needsApproval && !changes && prerequisiteStep(state, view.stage));
  const reviewIsCurrent = Boolean(needsApproval && !earlierDataReview &&
    state.current_stage === view.stage && artifact.conversation_id);
  const assigned = (item) => canReview(item, user?.user_id, system.currentUserRoles);
  const canRecheck = onHold && reviewIsCurrent && !changes && !prerequisite && pending.some(assigned);
  const reviewerName = (id) => {
    const member = system.raw?.owners?.find(({ user_id }) => user_id === id);
    return member ? mapSystemMember(member).name : "Assigned reviewer";
  };
  return {
    approved: !earlierDataReview && isApproved(artifact),
    reviewWaived: approvals.some((item) => item.review_waived),
    pending, decisions, hasPriorApproval, changes, reviewIsCurrent, onHold, testBlocker, answerArtifactId, answerStage, prerequisite,
    earlierDataReview: Boolean(earlierDataReview),
    canDecide: reviewIsCurrent && eligible.some(assigned),
    recheckComment: canRecheck ? recheckComments[view.kind] : null,
    canApprove: reviewIsCurrent && !onHold && eligible.some((item) => canApproveReview(item, user, system.currentUserRoles)),
    waitingOn: needsApproval && !prerequisite && !hasPriorApproval && !changes && !onHold
      ? assignedReviewers(pending, reviewerName) : null,
    decisionAuthor: (item) => item.approver_id ? reviewerName(item.approver_id) : roleLabel(item.role),
  };
}

export function reviewRecovery({ artifact, review, view, currentStage, latest }) {
  const retryCommand = retryStageCommand(latest, view, review.answerArtifactId);
  if (view.kind !== "requirement_baseline" || !review.onHold || !review.changes ||
      currentStage !== view.stage || !artifact?.conversation_id) return { retryCommand };
  // A failed or cancelled generation can resume its checkpoint. If only the
  // decision was saved, start its revision without repeating that decision.
  return retryCommand?.conversation_id === artifact.conversation_id
    ? { retryCommand }
    : { resumeRequirements: true };
}

export function reviewSubmission(review, incomplete, groups, answersLoaded) {
  if (review.recheckComment) return {
    label: incomplete ? "Recheck draft" : "Fix and recheck",
    comment: review.recheckComment,
  };
  if (!review.answerArtifactId || !answersLoaded) return null;
  const questions = groups?.find((group) => group.title === "Open questions")?.notes;
  if (!questions?.length || !questions.every((note) => note.answer)) return null;
  return {
    label: "Submit answers for review",
    comment: review.answerStage === "Architecture"
      ? "Apply the saved Architecture answers and submit the revised design for independent review."
      : "Apply the saved ER answers and submit the revised diagram for independent review.",
  };
}

export function reviewStatus(review, { historical, isBuild, isApplicationTesting, checkStatus, submission }) {
  if (review.earlierDataReview) return { status: "draft", label: "Previous version" };
  if (review.approved) {
    return { status: "approved", label: review.reviewWaived ? "Review not required" : "Approved" };
  }
  if (review.changes) return { status: "changes-requested", label: "Changes requested" };
  if (historical) return { status: "draft", label: "Previous draft" };
  if (review.testBlocker) return { status: "needs-attention", label: "Required test coverage is blocked" };
  if (review.answerArtifactId) return { status: "needs-attention", label: submission ? "Answers ready for review" : `${review.answerStage} answers required` };
  if (review.onHold) return { status: "needs-attention", label: "Approval on hold" };
  if ((isBuild || isApplicationTesting) && !review.pending.length && !review.decisions.length) {
    if (!isBuild) return { status: "needs-attention", label: "Checks need attention" };
    return {
      status: "needs-attention",
      label: checkStatus === "checks_failed" ? "Build checks failed" : "Awaiting verification",
    };
  }
  return { status: "for-review", label: review.prerequisite ? "Waiting for an earlier stage" : "For review" };
}
