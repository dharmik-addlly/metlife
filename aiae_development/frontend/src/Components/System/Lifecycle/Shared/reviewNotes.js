import { requirementNoteGroups } from "../Requirements/requirementNotes.js";
import { mappingOpenItems } from "../Design/mappingPresentation.js";

export const reviewNoteTitles = {
  context_package: "Context review",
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

// Context appends full citations and compact aliases in any order. An escaped
// opening bracket marks literal text that belongs to the saved question.
const contextCitation = / (\[|&(?:amp;)*#x5B;)(?:source \d+|(?:[^[\]\\]|\\.)+ \| [\da-f-]{36})\]/g;

export function contextDecisionText(line) {
  const body = line.replace(/^- \*\*Open item:\*\* /, "").trim();
  let end = body.length;
  let literal = "";
  for (const match of [...body.matchAll(contextCitation)].reverse()) {
    if (match.index + match[0].length !== end) break;
    if (match[1] !== "[") {
      literal = match[0].replace(/^ &#x5B;/, " [").replace(/^ &amp;/, " &") + literal;
    } else if (literal) break;
    end = match.index;
  }
  return (body.slice(0, end) + literal).trim();
}

export function reviewNoteGroups(value, kind, sources = []) {
  if (kind === "context_package" && typeof value === "string") {
    const items = value.split(/^## Source register\s*$/m, 1)[0].split(/\r?\n/)
      .filter((line) => line.startsWith("- **Open item:** "))
      .map(contextDecisionText)
      .filter((text) => text && text !== "None recorded");
    // The saved Context review contract identifies decisions as Question N.
    return items.length ? [group("Open decisions", "Question", "question", [...new Set(items)])] : [];
  }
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
