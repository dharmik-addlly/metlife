import { titleizeKey } from "../../../../features/systems/systemMappers.js";

const statusLabels = {
  confirmed: { label: "Supported by sources", tone: "success" },
  suggested: { label: "Proposed", tone: "info" },
  conflict: { label: "Sources disagree", tone: "danger", needsDecision: true },
  missing: { label: "Information missing", tone: "warning", needsDecision: true },
};

const readableName = (name) => name.replace(/([a-z\d])([A-Z])/g, "$1 $2");
const fieldLabel = (name) => titleizeKey(readableName(name))
  .replace(/\b(?:Id|Api|Url)\b/g, (word) => word.toUpperCase());
const ruleLabel = (rule) => /^(identity(?: transform)?|direct copy(?: \(no transformation\))?|copy as is|no change(?:s)?|no transformation)\.?$/i.test(rule.trim())
  ? "Copy as is"
  : rule;
const displayKey = (text) => text.trim().toLowerCase().replace(/[.!?]$/, "");
const fieldNames = new Map([["setting_key", "Setting name"], ["is_active", "Account status"]]);
const recordNames = new Map([
  ["application system settings store", "App settings"],
  ["application user store", "User accounts"],
  ["task audit activity log store", "Task activity log"],
  ["system setting", "Settings"],
  ["user", "User account"],
  ["task audit log", "Task history"],
]);
function displayRecord(name) {
  const readable = readableName(name);
  return recordNames.get(displayKey(readable)) ?? readable;
}

const directions = new Map([
  ["direct copy of setting key identifier string", "Keep the setting name."],
  ["direct copy of setting value string", "Keep the setting value."],
  ["direct copy after string trimming and lowercasing for authentication index matching", "Remove spaces at the start and end of the email address and make it lowercase."],
  ["direct copy of boolean active flag", "Keep the account’s active or inactive status."],
  ["store securely using application password hashing algorithm upon receipt", "Save a version of the password that can be checked but not read back."],
  ["direct copy of role string (administrator, manager, employee)", "Keep the assigned role: Administrator, Manager, or Employee."],
  ["direct copy of action string describing task change", "Record what changed on the task."],
  ["direct copy of system-generated unique log entry identifier", "Keep the unique ID the app gives each log entry."],
  ["direct copy of affected task id string", "Keep the ID of the task that changed."],
  ["system timestamp captured when audit record is generated", "Record when the log entry is created."],
]);

const missingActions = new Map([
  ["reject nulls; mandatory configuration key", "Every setting needs a name."],
  ["preserve null or empty string if setting value is cleared", "Keep the value unset or blank when cleared."],
  ["reject null or empty values; email is required for authentication", "An email address is required for sign-in."],
  ["reject null or empty password strings during user creation", "A password is required to create an account."],
  ["reject null values; mandatory for rbac authorization enforcement", "A role is required to control access."],
  ["reject nulls; mandatory action description", "A change description is required."],
  ["reject nulls; system-generated key", "The ID is required."],
  ["reject nulls; mandatory parent task foreign key", "A task is required."],
  ["reject nulls; system-captured timestamp", "The time is required."],
]);

const byName = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });

const plainText = (text) => text
  .replace(/\bauthenticated (?=user|member|account)/gi, "signed-in ")
  .replace(/\bfor workspace data isolation\b/gi, "to keep each member’s data separate");

function displayRule(row, target) {
  const rule = ruleLabel(row.transformation);
  if (row.target_field === "owner_id" && /^lead(?:[ _-]*record)?$/i.test(target?.name ?? "") &&
    /^set to authenticated member account id for workspace data isolation\.?$/i.test(rule.trim())) {
    return "The signed-in member owns the lead. Their leads stay separate from other members’ leads.";
  }
  return directions.get(displayKey(rule)) ?? plainText(rule).replace(/^Set to /i, "Use ");
}

function missingValueRule(text = "", field) {
  const rule = plainText(text.trim());
  const key = displayKey(rule);
  if (key === "not applicable" || key === "n/a") return "";
  if (field === "is_active" && key === "default to true upon provisioning if unspecified") {
    return "New accounts are active by default.";
  }
  const action = missingActions.get(key);
  if (action) return action;
  const rejected = rule.match(/^reject nulls?\b(?:\s*[;:.]\s*(.*))?$/i);
  if (!rejected) return rule;
  const reason = rejected[1]?.trim();
  if (/^lead(?: record)? must belong to a (?:specific )?member(?: owner)?\.?$/i.test(reason ?? "")) {
    return "The lead can’t be saved without an owner.";
  }
  if (!reason || /^(?:mandatory|required)\.?$/i.test(reason)) return "A value is required.";
  return `A value is required. ${reason[0].toUpperCase()}${reason.slice(1)}`;
}

export function mappingOpenItems(value) {
  const notes = [];
  for (const feature of value.feature_feasibility ?? []) {
    if (!["partially_feasible", "not_feasible", "needs_information"].includes(feature.status)) continue;
    const items = [...new Set([...(feature.limitations ?? []), ...(feature.additional_data_needed ?? [])].map((text) => text.trim()).filter(Boolean))];
    const leadDetails = items.some((item) => /^specific schema fields and business operations for lead records in the workspace are unknown\.?$/i.test(item));
    if (leadDetails) {
      const remaining = items.filter((item) => !/^(specific schema fields and business operations for lead records in the workspace are unknown|specification of lead record fields, data structure, and supported business operations)\.?$/i.test(item));
      notes.push({
        id: feature.requirement_id,
        label: /^workspace authorization and lead isolation$/i.test(feature.feature) ? "Workspace access and lead privacy" : feature.feature,
        items: ["Decide what information to keep about each lead and what users can do with leads.", ...remaining],
      });
    } else if (items.length) notes.push({ id: feature.requirement_id, label: feature.feature, items });
  }
  return groupSharedNotes(notes);
}

function groupSharedNotes(notes) {
  const owners = new Map();
  for (const note of notes) {
    for (const item of note.items) {
      if (!owners.has(item)) owners.set(item, []);
      owners.get(item).push(note);
    }
  }
  const groups = new Map();
  for (const [item, affected] of owners) {
    const id = affected.map(note => note.id).join(", ");
    if (!groups.has(id)) {
      const label = affected.length === 1 ? affected[0].label : "Shared limitation or data need";
      groups.set(id, { id, label, items: [] });
    }
    groups.get(id).items.push(item);
  }
  return [...groups.values()];
}

const fileNamePattern = /\.(?:csv|tsv|xlsx?|jsonl?|ndjson|xml|parquet|txt|pdf|docx?|html?)$/i;
const artifactIdPattern = /\b[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}\b/gi;

function mappingFileNames(row, source, files) {
  if (source?.source_type !== "file") return [];
  const namedFile = [source.name, source.system_name, source.object_name]
    .find(name => typeof name === "string" && fileNamePattern.test(name));
  if (source.origin !== "application_created") {
    const field = source.fields?.find(item => item.name === row.source_field);
    // Row/field citations are more precise than the shared catalog citations.
    for (const references of [row.source_references, field?.source_references, source.source_references]) {
      const refs = (references ?? []).filter(ref => typeof ref === "string");
      const ids = new Set(refs.flatMap(ref => ref.match(artifactIdPattern) ?? []).map(id => id.toLowerCase()));
      const matches = files.filter(file =>
        ids.has(String(file.artifactId ?? file.id).toLowerCase()) || refs.some(ref =>
          ref === file.name || ref.startsWith(`${file.name} |`) || ref.startsWith(`[${file.name} |`)));
      if (matches.length) return [...new Set(matches.map(file => file.name).filter(Boolean))];
    }
    const matches = files.filter(file => [source.name, source.system_name, source.object_name].includes(file.name));
    if (matches.length) return [...new Set(matches.map(file => file.name).filter(Boolean))];
  }
  return namedFile ? [namedFile] : [];
}

export function mappingSourceOptions(rows) {
  const labels = new Map();
  for (const row of rows) {
    const names = labels.get(row.source_id) ?? new Set([row.sourceDisplayName]);
    for (const name of row.sourceFileNames ?? []) names.add(name);
    labels.set(row.source_id, names);
  }
  return [...labels].map(([id, names]) => [id, [...names].join(" · ")])
    .sort(([, a], [, b]) => a.localeCompare(b));
}

export function mappingRows(value, sources, files = []) {
  const bySource = new Map(sources.map((source) => [source.source_id, source]));
  const byTarget = new Map(value.target_entities.map((target) => [target.entity_id, target]));
  const rows = value.mappings.map((row) => {
    const source = bySource.get(row.source_id);
    const sourceFileNames = mappingFileNames(row, source, files);
    const target = byTarget.get(row.target_entity_id);
    const targetName = target?.name ?? row.target_entity_id;
    const status = Object.hasOwn(statusLabels, row.status)
      ? statusLabels[row.status]
      : { label: titleizeKey(row.status) || "Not recorded" };
    return {
      ...row,
      sourceName: source?.name ?? row.source_id,
      sourceFileName: sourceFileNames[0],
      sourceFileNames,
      sourceDisplayName: source?.name ? source.source_type === "file" && fileNamePattern.test(source.name)
        ? source.name : displayRecord(source.name) : "Not specified",
      sourceLabel: fieldNames.get(row.source_field) ?? fieldLabel(row.source_field),
      sourceMeaning: source?.fields?.find((field) => field.name === row.source_field)?.business_meaning,
      targetName,
      targetDisplayName: displayRecord(targetName),
      targetLabel: fieldNames.get(row.target_field) ?? fieldLabel(row.target_field),
      targetMeaning: target?.fields?.find((field) => field.name === row.target_field)?.business_meaning,
      rule: displayRule(row, target),
      missingRule: missingValueRule(row.null_handling, row.target_field),
      ...status,
    };
  });
  return rows.sort((a, b) => Number(Boolean(b.needsDecision)) - Number(Boolean(a.needsDecision))
    || byName(a.sourceName, b.sourceName) || byName(a.source_id, b.source_id)
    || byName(a.sourceLabel, b.sourceLabel) || byName(a.targetLabel, b.targetLabel));
}

export function filterMappingRows(rows, search, decisionsOnly) {
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return rows.filter((row) => {
    if (decisionsOnly && !row.needsDecision) return false;
    if (!terms.length) return true;
    const words = [
      row.sourceName, row.sourceDisplayName, row.source_id, row.sourceLabel, fieldLabel(row.source_field), row.source_field,
      ...(row.sourceFileNames ?? []),
      row.targetName, row.targetDisplayName, row.target_entity_id, row.targetLabel, fieldLabel(row.target_field), row.target_field,
      row.sourceMeaning, row.targetMeaning,
      row.rule, row.transformation, row.missingRule, row.label, row.status, row.mapping_id,
      ...(row.requirement_ids ?? []),
    ].join(" ").toLowerCase().split(/[^\p{L}\p{N}_-]+/u);
    return terms.every((term) => words.some((word) => word.startsWith(term)) ||
      (row.sourceFileNames ?? []).some(name => name.toLowerCase().includes(term)));
  });
}
