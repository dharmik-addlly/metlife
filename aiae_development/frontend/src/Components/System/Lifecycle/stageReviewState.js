import { canApproveReview, canReview, namedReviewerIds } from "../../../features/context/reviewAuthority.js";
import { mapSystemMember, roleLabel } from "../../../features/systems/systemMappers.js";
import { isApproved, needsRecheck, prerequisiteStep, retryStageCommand } from "./stages.js";

// A recheck is a decision on the exact pending revision. The service supplies
// its saved findings, keeping generated review text out of the user's comment.
const recheckComments = {
  data_flow_design: "Resolve the outstanding Data Flow review findings and recheck the affected paths.",
  requirement_baseline: "Resolve the outstanding Business Requirements review findings and recheck the affected stories.",
};

function assignedReviewers(pending, reviewerName) {
  const ids = [...new Set(pending.flatMap(namedReviewerIds))];
  if (ids.length > 2) return ids.length + " assigned reviewers";
  if (ids.length) return ids.map(reviewerName).join(" or ");
  return pending.map((item) => roleLabel(item.role)).join(" or ");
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
  const onHold = needsRecheck(artifact) || Boolean(answerArtifactId);
  const prerequisite = needsApproval && !changes && prerequisiteStep(state, view.stage);
  const reviewIsCurrent = Boolean(needsApproval && state.current_stage === view.stage && artifact.conversation_id);
  const assigned = (item) => canReview(item, user?.user_id, system.currentUserRoles);
  const canRecheck = onHold && reviewIsCurrent && !changes && !prerequisite && pending.some(assigned);
  const reviewerName = (id) => {
    const member = system.raw?.owners?.find(({ user_id }) => user_id === id);
    return member ? mapSystemMember(member).name : "Assigned reviewer";
  };
  return {
    approved: isApproved(artifact),
    reviewWaived: approvals.some((item) => item.review_waived),
    pending, decisions, hasPriorApproval, changes, reviewIsCurrent, onHold, answerArtifactId, answerStage, prerequisite,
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
  if (review.approved) {
    return { status: "approved", label: review.reviewWaived ? "Review not required" : "Approved" };
  }
  if (review.changes) return { status: "changes-requested", label: "Changes requested" };
  if (historical) return { status: "draft", label: "Previous draft" };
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
