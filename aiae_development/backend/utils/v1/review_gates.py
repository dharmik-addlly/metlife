"""Existing lifecycle approval authority by artifact and gate."""

from utils.v1.enum import ReviewGate, RoleKey


def required_roles(artifact_kind: str) -> tuple[RoleKey, ...]:
    """Return the roles eligible to approve the artifact."""
    if artifact_kind == "final_test_report":
        return (RoleKey.QA_LEAD,)
    if artifact_kind == "architecture_design":
        return (RoleKey.TECHNICAL_OWNER, RoleKey.BUSINESS_OWNER)
    if artifact_kind == "synthetic_dataset":
        return (RoleKey.DATA_OWNER, RoleKey.QA_LEAD)
    if artifact_kind == "build_candidate":
        return (RoleKey.TECHNICAL_OWNER, RoleKey.QA_LEAD)
    if artifact_kind == "understanding":
        return (RoleKey.DATA_OWNER,)
    if artifact_kind == "context_package":
        return (RoleKey.DATA_OWNER,)
    if artifact_kind == "requirement_baseline":
        return (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
    if artifact_kind in {"html_prototype", "implementation_plan"}:
        return (RoleKey.BUSINESS_OWNER, RoleKey.TECHNICAL_OWNER)
    if artifact_kind == "test_case_baseline":
        return (RoleKey.QA_LEAD, RoleKey.BUSINESS_OWNER)
    if artifact_kind == "data_mapping_feasibility":
        return (RoleKey.DATA_OWNER, RoleKey.BUSINESS_OWNER)
    if artifact_kind in {"data_flow_design", "entity_relationship_design"}:
        return (RoleKey.DATA_OWNER, RoleKey.TECHNICAL_OWNER)
    raise ValueError("Unsupported Requirements evidence kind.")


REVIEW_GATE_KINDS = {
    ReviewGate.CONTEXT: "context_package",
    ReviewGate.REQUIREMENTS: "requirement_baseline",
    ReviewGate.DATA_MAPPING: "data_mapping_feasibility",
    ReviewGate.DATA_FLOW: "data_flow_design",
    ReviewGate.DATA_MODEL: "entity_relationship_design",
    ReviewGate.ARCHITECTURE: "architecture_design",
    ReviewGate.TEST_CASES: "test_case_baseline",
    ReviewGate.PROTOTYPE: "html_prototype",
    ReviewGate.SYNTHETIC_DATA: "synthetic_dataset",
    ReviewGate.IMPLEMENTATION_PLANNING: "implementation_plan",
    ReviewGate.BUILD: "build_candidate",
    ReviewGate.FINAL_TESTS: "final_test_report",
}
REVIEW_GATE_ROLES = {
    gate: required_roles(kind) for gate, kind in REVIEW_GATE_KINDS.items()
}

NAMED_REVIEW_GATE_ROLES = {
    gate: (*roles, RoleKey.REVIEWER) for gate, roles in REVIEW_GATE_ROLES.items()
}
