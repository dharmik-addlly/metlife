import { titleizeKey } from "../../../features/systems/systemMappers.js";

const statusLabels = {
  confirmed: { label: "Confirmed", tone: "success", statusNote: "The source and destination are supported by the evidence." },
  suggested: { label: "Proposed", tone: "info", statusNote: "This destination is suggested and still needs confirmation." },
  conflict: { label: "Sources disagree", tone: "danger", needsDecision: true, statusNote: "The evidence disagrees. This mapping is not confirmed." },
  missing: { label: "Information missing", tone: "warning", needsDecision: true, statusNote: "There isn’t enough information to confirm this mapping." },
};

const fieldLabel = (name) => titleizeKey(name.replace(/([a-z\d])([A-Z])/g, "$1 $2"));
const ruleLabel = (rule) => /^(identity(?: transform)?|direct copy(?: \(no transformation\))?|copy as is|no change(?:s)?|no transformation)\.?$/i.test(rule.trim())
  ? "Copy as is"
  : rule;
const byName = (a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: "base" });

export function mappingLimitations(value) {
  const mappingIds = new Set(value.mappings.map((row) => row.mapping_id));
  const byMapping = new Map();
  const unlinked = [];
  for (const feature of value.feature_feasibility ?? []) {
    if (!["partially_feasible", "not_feasible", "needs_information"].includes(feature.status)) continue;
    const items = [...new Set([...(feature.limitations ?? []), ...(feature.additional_data_needed ?? [])].filter(Boolean))];
    if (!items.length) continue;
    const note = { id: feature.requirement_id, label: feature.feature, items };
    const ids = [...new Set(feature.mapping_ids ?? [])].filter((id) => mappingIds.has(id));
    if (!ids.length) unlinked.push(note);
    for (const id of ids) {
      if (!byMapping.has(id)) byMapping.set(id, []);
      byMapping.get(id).push(note);
    }
  }
  return { byMapping, unlinked };
}

export function mappingRows(value, sources, limitations = mappingLimitations(value).byMapping) {
  const bySource = new Map(sources.map((source) => [source.source_id, source]));
  const byTarget = new Map(value.target_entities.map((target) => [target.entity_id, target]));
  return value.mappings.map((row) => ({
    ...row,
    sourceName: bySource.get(row.source_id)?.name ?? row.source_id,
    sourceLabel: fieldLabel(row.source_field),
    sourceMeaning: bySource.get(row.source_id)?.fields?.find((field) => field.name === row.source_field)?.business_meaning,
    targetName: byTarget.get(row.target_entity_id)?.name ?? row.target_entity_id,
    targetLabel: fieldLabel(row.target_field),
    targetMeaning: byTarget.get(row.target_entity_id)?.fields?.find((field) => field.name === row.target_field)?.business_meaning,
    limitations: limitations.get(row.mapping_id) ?? [],
    rule: ruleLabel(row.transformation),
    ...(Object.hasOwn(statusLabels, row.status)
      ? statusLabels[row.status]
      : { label: titleizeKey(row.status) || "Not recorded" }),
  })).sort((a, b) => Number(Boolean(b.needsDecision)) - Number(Boolean(a.needsDecision))
    || byName(a.sourceName, b.sourceName) || byName(a.source_id, b.source_id)
    || byName(a.sourceLabel, b.sourceLabel) || byName(a.targetLabel, b.targetLabel));
}

export const mappingFieldKey = (row) => JSON.stringify([row.source_id, row.source_field]);

export function groupMappingFields(rows) {
  const byField = new Map();
  for (const row of rows) {
    const key = mappingFieldKey(row);
    if (!byField.has(key)) byField.set(key, []);
    byField.get(key).push(row);
  }
  return [...byField.values()].sort(([a], [b]) => byName(a.sourceName, b.sourceName)
    || byName(a.source_id, b.source_id) || byName(a.sourceLabel, b.sourceLabel));
}

export function filterMappingRows(rows, search, decisionsOnly) {
  const terms = search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return rows.filter((row) => {
    if (decisionsOnly && !row.needsDecision) return false;
    if (!terms.length) return true;
    const words = [
      row.sourceName, row.source_id, row.sourceLabel, row.source_field,
      row.targetName, row.target_entity_id, row.targetLabel, row.target_field,
      row.sourceMeaning, row.targetMeaning,
      row.rule, row.transformation, row.label, row.status, row.mapping_id,
      ...(row.requirement_ids ?? []),
    ].join(" ").toLowerCase().split(/[^\p{L}\p{N}_-]+/u);
    return terms.every((term) => words.some((word) => word.startsWith(term)));
  });
}
