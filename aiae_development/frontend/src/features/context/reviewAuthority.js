import { mapSystemMember, roleLabel } from "../systems/systemMappers.js";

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
  return Boolean(user && canReview(approval, user.user_id, projectRoles));
}


const gatesByKind = {
  source_document: "context", understanding: "context", clarification: "context", context_package: "context",
  requirement_baseline: "requirements", data_source_catalog: "data_mapping",
  data_mapping_feasibility: "data_mapping", data_flow_design: "data_flow",
  entity_relationship_design: "data_model", architecture_design: "architecture",
  test_case_baseline: "test_cases", html_prototype: "prototype",
  synthetic_dataset: "synthetic_data", implementation_plan: "implementation_planning",
  build_candidate: "build", final_test_report: "final_tests",
};
export function canEditSection(system, user, kindOrGate) {
  if (!system || !user || system.status === "archived") return false;
  const gate = gatesByKind[kindOrGate] ?? kindOrGate;
  const configured = system.raw?.review_gate_approvers?.[gate];
  const named = Array.isArray(configured) ? configured : configured ? [configured] : [];
  const roles = system.currentUserRoles ?? [];
  const eligibleRoles = system.raw?.review_gate_roles?.[gate] ?? [];
  const eligible = roles.some((role) => eligibleRoles.includes(role) && (named.length || role !== "reviewer"));
  return eligible && (!named.length || named.includes(user.user_id));
}

export function sectionReviewerLabel(system, kind) {
  const gate = gatesByKind[kind] ?? kind;
  const configured = system?.raw?.review_gate_approvers?.[gate];
  const named = Array.isArray(configured) ? configured : configured ? [configured] : [];
  const roles = system?.raw?.review_gate_roles?.[gate] ?? [];
  const members = (system?.raw?.owners ?? []).filter((member) => member.status === "active" &&
    (named.length ? named.includes(member.user_id) : roles.includes(member.role_key)));
  const people = [...new Set(members.map((member) => member.user_id))].map((id) => {
    const assignments = members.filter((member) => member.user_id === id);
    const member = assignments.find((item) => roles.includes(item.role_key) &&
      !["reviewer", "workspace_admin", "project_owner"].includes(item.role_key)) ?? assignments[0];
    return `${mapSystemMember(member).name} (${roleLabel(member.role_key)})`;
  });
  return people.length ? people.join(" and ") : "The assigned reviewer";
}

