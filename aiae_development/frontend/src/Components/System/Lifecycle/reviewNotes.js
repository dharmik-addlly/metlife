import { requirementNoteGroups } from "./requirementNotes.js";
import { mappingOpenItems } from "./mappingPresentation.js";

export const reviewNoteTitles = {
  requirement_baseline: "Business requirements",
  data_mapping_feasibility: "Field mapping",
  data_flow_design: "Data flow",
  entity_relationship_design: "ER diagram",
  architecture_design: "Architecture",
  implementation_plan: "Implementation plan",
};

export const supportsReviewNotes = (kind) => Object.hasOwn(reviewNoteTitles, kind);

function group(title, label, id, texts) {
  return { title, notes: texts.map((text, index) => ({
    id: `${id}:${index + 1}`, label: `${label} ${index + 1}`, section: title, text,
  })) };
}

export function architectureQuestions(inputs) {
  if (!Array.isArray(inputs)) return [];
  return inputs.filter((text) => typeof text === "string")
    .map((text) => text.trim())
    .filter((text) => text && text !== "None recorded");
}

export function reviewNoteGroups(value, kind, sources = []) {
  if (kind === "requirement_baseline") return requirementNoteGroups(value);
  if (!value || typeof value !== "object") return [];
  const questions = kind === "architecture_design"
    ? architectureQuestions(value.unresolved_inputs)
    : value.unresolved_questions ?? [];
  const groups = [group("Open questions", "Question", "question", [...new Set(questions)])];
  if (kind === "data_mapping_feasibility") {
    const sourceNames = new Map(sources.map((source) => [source.source_id, source.name]));
    groups.push(group("Fields not mapped", "Unmapped field", "unmapped", (value.unmapped_fields ?? [])
      .map((field) => `${sourceNames.get(field.source_id) ?? field.source_id} · ${field.source_field}\n${field.reason}`)));
    groups.push(group("Requirement notes", "Clarification", "clarification", mappingOpenItems(value)
      .map((item) => `${item.id} · ${item.label}\n${item.items.join("\n")}`)));
  }
  if (kind === "data_flow_design") {
    groups.push(group("Not part of this data flow", "Scope note", "scope", (value.non_data_requirements ?? [])
      .map((item) => `${item.requirement_id} · ${item.reason}`)));
  }
  if (kind === "implementation_plan") {
    groups.push(group("Open decisions", "Decision", "decision", value.plan?.open_decisions ?? []));
  }
  if (value.assumptions?.length) groups.push(group("Assumptions", "Assumption", "assumption", value.assumptions));
  return groups;
}
