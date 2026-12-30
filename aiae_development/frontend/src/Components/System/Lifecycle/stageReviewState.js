import { canApproveReview, canReview, namedReviewerIds } from "../../../features/context/reviewAuthority.js";
import { mapSystemMember, roleLabel } from "../../../features/systems/systemMappers.js";
import { isApproved, needsRecheck, prerequisiteStep } from "./stages.js";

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
  const onHold = needsRecheck(artifact);
  const prerequisite = needsApproval && !changes && prerequisiteStep(state, view.stage);
  const reviewIsCurrent = Boolean(needsApproval && state.current_stage === view.stage && artifact.conversation_id);
  const reviewerName = (id) => {
    const member = system.raw?.owners?.find(({ user_id }) => user_id === id);
    return member ? mapSystemMember(member).name : "Assigned reviewer";
  };
  return {
    approved: isApproved(artifact),
    reviewWaived: approvals.some((item) => item.review_waived),
    pending, decisions, hasPriorApproval, changes, reviewIsCurrent, onHold, prerequisite,
    canDecide: reviewIsCurrent && eligible.some((item) => canReview(item, user?.user_id, system.currentUserRoles)),
    canApprove: reviewIsCurrent && !onHold && eligible.some((item) => canApproveReview(item, user, system.currentUserRoles)),
    waitingOn: needsApproval && !prerequisite && !hasPriorApproval && !changes && !onHold
      ? assignedReviewers(pending, reviewerName) : null,
    decisionAuthor: (item) => item.approver_id ? reviewerName(item.approver_id) : roleLabel(item.role),
  };
}

export function reviewStatus(review, { historical, isBuild, isApplicationTesting, checkStatus }) {
  if (review.approved) {
    return { status: "approved", label: review.reviewWaived ? "Review not required" : "Approved" };
  }
  if (review.changes) return { status: "changes-requested", label: "Changes requested" };
  if (historical) return { status: "draft", label: "Previous draft" };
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
