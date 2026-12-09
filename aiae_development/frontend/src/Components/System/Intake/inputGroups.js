export const inputGroups = [
  { id: "brd", title: "Business requirements (BRD)", description: "Project briefs, scope, goals, and requirements.", keys: ["business_requirements"] },
  { id: "notes", title: "Meeting notes", description: "Workshop notes, minutes, and transcripts.", keys: ["meeting_transcript"] },
  { id: "rules", title: "Business rules", description: "Policies, decision tables, and eligibility rules.", keys: ["business_rules"] },
  { id: "data", title: "Synthetic or sample data", description: "Sample records in CSV, Excel, or JSON.", keys: ["data_sample"] },
  { id: "other", title: "Other documents", description: "Workflow diagrams, questionnaires, and supporting files.",
    keys: ["general_document", "architecture_document", "questionnaire", "response_sheet", "data_mapping"] },
];

export function groupInputFiles(files) {
  return Object.groupBy(files, (file) =>
    inputGroups.find((group) => group.keys.includes(file.categoryKey))?.id ?? "other");
}
