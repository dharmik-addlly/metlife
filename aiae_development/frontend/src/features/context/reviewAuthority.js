export function namedReviewerIds(approval) {
  return approval.assigned_user_ids ?? (approval.assigned_user_id ? [approval.assigned_user_id] : []);
}

export function canReview(approval, userId, projectRoles) {
  const ids = namedReviewerIds(approval);
  return ids.length
    ? ids.includes(userId) && (projectRoles.includes(approval.role) || projectRoles.includes("reviewer"))
    : projectRoles.includes(approval.role);
}

export function canApproveReview(approval, user, projectRoles) {
  return Boolean(user && (user.is_workspace_admin || canReview(approval, user.user_id, projectRoles)));
}
