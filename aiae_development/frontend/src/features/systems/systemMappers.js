/**
 * Map backend Section 4 contracts onto the shapes the existing screens use.
 *
 * Older projects fall back to their stable system key for display.
 */

export const ROLE_LABELS = {
  workspace_admin: "Workspace Admin",
  project_owner: "Project owner",
  business_owner: "Business Owner",
  data_owner: "Data Owner",
  technical_owner: "Technical Owner",
  qa_lead: "QA Lead",
  reviewer: "Reviewer",
  operations_owner: "Operations Owner",
};

/** Project roles the backend accepts for system members. */
export const SYSTEM_ROLE_LABELS = Object.fromEntries(
  Object.entries(ROLE_LABELS).filter(([key]) => key !== "workspace_admin"),
);

export const STAGE_LABELS = {
  intake: "Intake",
  context: "Context",
  requirements: "Requirements",
  data_design: "Data design",
  solution_design: "Solution design",
  test_cases: "Test cases",
  interactive_prototype: "Prototype",
  synthetic_data: "Synthetic data",
  planning: "Planning",
  build: "Build",
  test: "Testing",
  uat: "UAT",
  release: "Release",
  live: "Live",
  monitoring: "Monitoring",
};

const STAGE_MODULES = {
  intake: "context",
  context: "context",
  requirements: "requirements",
  data_design: "data",
  solution_design: "design",
  test_cases: "cases",
  interactive_prototype: "interactive-prototype",
  synthetic_data: "synthetic-data",
  planning: "plan",
  build: "build",
  test: "test",
  uat: "test",
  release: "test",
  live: "test",
  monitoring: "test",
};

const STATUS_LABELS = {
  active: "Healthy",
  paused: "Paused",
  archived: "Archived",
};

const ASSIGNMENT_STATUS_LABELS = {
  pending: "Pending",
  active: "Active",
  revoked: "Revoked",
};

/** "india-lead-nurturing" -> "India Lead Nurturing". */
export function titleizeKey(value = "") {
  return String(value)
    .split(/[-_\s]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function roleLabel(roleKey) {
  return ROLE_LABELS[roleKey] ?? titleizeKey(roleKey ?? "");
}

export function stageLabel(stage) {
  return STAGE_LABELS[stage] ?? titleizeKey(stage ?? "Intake");
}

export function moduleIdFromStage(stage) {
  return STAGE_MODULES[stage] ?? "context";
}

/** "aiae-admin@dev.metlife.com" -> "Aiae Admin". */
export function displayNameFromEmail(email = "") {
  const local = String(email).split("@")[0] || "User";
  return titleizeKey(local.replace(/[.+]/g, "-"));
}

export function initialsFromEmail(email = "") {
  const name = displayNameFromEmail(email);
  const parts = name.split(" ").filter(Boolean);
  const first = parts[0]?.[0] ?? "U";
  const second = parts.length > 1 ? parts[parts.length - 1][0] : parts[0]?.[1] ?? "";
  return `${first}${second}`.toUpperCase();
}

export function mapApiSystem(system) {
  if (!system) return null;

  const status = system.status ?? "active";
  const stage = system.current_stage ?? "intake";
  const roles = system.current_user_roles ?? [];
  const marketCode = system.market_code ?? "";
  const projectStatus = ["paused", "archived", "deleted"].includes(status) ? "inactive"
    : system.project_status ?? (["release", "live", "monitoring"].includes(stage) ? "complete" : "active");

  return {
    // Identity
    id: system.id,
    systemKey: system.system_key,
    name: system.display_name || titleizeKey(system.system_key),
    description: system.description ?? "",

    // Presentation used by the project registry, switcher and header
    release: `Version ${system.working_version_no ?? 1}`,
    summary: system.description || [
      marketCode,
      titleizeKey(system.lifecycle_template_key),
    ]
      .filter(Boolean)
      .join(" · "),
    projectStatus,
    projectStatusLabel: { active: "Active", complete: "Complete", inactive: "Inactive" }[projectStatus],
    health: STATUS_LABELS[status] ?? titleizeKey(status),
    stage: stageLabel(stage),
    currentModule: moduleIdFromStage(stage),
    owner: roles.length ? roleLabel(roles[0]) : "—",
    ownerRoles: roles.map(roleLabel),
    journeys: [],
    channels: [],
    pendingApprovals: 0,
    handoffs: 0,
    handoffWindow: "No activity",
    trend: [],
    note: marketCode ? `Market ${marketCode}` : "No activity yet",

    // Raw contract fields kept for screens that need them
    canOpen: system.can_open ?? status !== "archived",
    status,
    currentStage: stage,
    marketCode,
    lifecycleTemplateKey: system.lifecycle_template_key,
    workingVersionId: system.working_version_id,
    workingVersionNo: system.working_version_no,
    currentUserRoles: roles,
    raw: system,
  };
}

export function mapWorkspace(workspace) {
  const workspaceKey = workspace?.workspace_key ?? "";
  const regionalName = titleizeKey(workspaceKey);
  return {
    productName: "AIAE Lead Management",
    workspaceKey,
    regionCode: workspace?.region_code,
    workspaceName: regionalName ? `${regionalName} Workspace` : "Workspace",
    systemLabel: "All projects",
    status: workspace?.status,
    currentUserRole: workspace?.current_user_role,
    raw: workspace ?? null,
  };
}

export function mapWorkspaceMember(member) {
  return {
    id: member.assignment_id,
    assignmentId: member.assignment_id,
    userId: member.user_id,
    tenantId: member.tenant_id,
    objectId: member.object_id,
    email: member.email,
    name: displayNameFromEmail(member.email),
    initials: initialsFromEmail(member.email),
    title: roleLabel(member.role_key),
    roles: [roleLabel(member.role_key)],
    roleKey: member.role_key,
    accessGroup: ASSIGNMENT_STATUS_LABELS[member.status] ?? member.status,
    status: member.status,
    isPrimary: member.is_primary,
    assignedAt: member.assigned_at,
    isCurrentUser: false,
  };
}

/** The shared assignment choices come only from active workspace memberships. */
export function workspaceReviewers(items = []) {
  const people = new Map();
  for (const member of items) {
    if (member.status !== "active") continue;
    const person = mapWorkspaceMember(member);
    const previous = people.get(person.userId);
    const roles = [...new Set([...(previous?.roles ?? []), person.title])];
    people.set(person.userId, { ...person, id: person.userId, roles, title: roles.join(", ") });
  }
  return [...people.values()];
}

export function mapSystemMember(member) {
  return {
    id: member.assignment_id,
    assignmentId: member.assignment_id,
    userId: member.user_id,
    email: member.email,
    name: displayNameFromEmail(member.email),
    initials: initialsFromEmail(member.email),
    roleKey: member.role_key,
    role: roleLabel(member.role_key),
    isPrimary: member.is_primary,
    status: member.status,
    assignedAt: member.assigned_at,
  };
}

export function mapArtifact(artifact) {
  const category = artifact.source_category;
  return {
    id: artifact.id,
    filename: artifact.original_filename ?? "Source file",
    mediaType: artifact.media_type,
    extension: artifact.file_extension,
    sizeBytes: artifact.current_object?.size_bytes ?? 0,
    categoryKey: category?.category_key,
    categoryLabel: category?.label ?? "Uncategorised",
    scanStatus: artifact.scan_status,
    extractionStatus: artifact.extraction_status,
    classification: artifact.classification,
    uploadedAt: artifact.uploaded_at,
    blobVersionId: artifact.current_object?.blob_version_id,
    raw: artifact,
  };
}

export function mapSourceFile(artifact) {
  const source = mapArtifact(artifact);
  const blocked =
    source.scanStatus === "rejected" ||
    artifact.current_object?.storage_status !== "available";
  return {
    id: source.id,
    artifactId: source.id,
    systemId: artifact.system_id,
    versionId: artifact.introduced_in_version_id,
    name: source.filename,
    type: source.extension?.replace(/^\./, "").toUpperCase() || "File",
    size: formatBytes(source.sizeBytes),
    sourceType: source.categoryLabel,
    categoryKey: source.categoryKey,
    scanStatus: source.scanStatus,
    extractionStatus: source.extractionStatus,
    uploadedAt: source.uploadedAt,
    guardrail: blocked ? "rejected" : "passed",
    permission: "permitted",
    ownerId: artifact.created_by_id,
    date: source.uploadedAt?.slice(0, 10),
  };
}

/** Human-readable byte size used by the sources panels. */
export function formatBytes(bytes = 0) {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}
