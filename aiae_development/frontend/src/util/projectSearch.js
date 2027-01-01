import { lifecycleViews } from "../Components/System/Lifecycle/Shared/stages.js";

const aliases = {
  "context/inputs": "upload source files documents inputs",
  "context/clarification": "questions answers clarification",
  "context/package": "context scope business rules decisions",
  "requirements/review": "requirements BRD acceptance criteria",
  "data/mapping": "fields source destination transformation mapping",
  "data/model": "ERD entities relationships database schema",
  "design/architecture": "solution infrastructure architecture",
  "cases/cases": "test cases scenarios validation",
  "interactive-prototype/prototype": "interactive prototype screens UI preview",
  "synthetic-data/data": "synthetic sample dataset test data",
  "build/tasks": "build tasks activity code logs",
  "test/final": "application testing final test report regression",
};

export function projectSearchEntries({ systemId, navigation = [], files = [], understanding, isAdmin, isOwner }) {
  if (!systemId) return [];
  const sections = navigation.flatMap((group) => group.steps.filter((step) => step.open).map((step) => ({
    id: step.path, title: step.label, group: "Sections", detail: group.label,
    terms: `${step.label} ${group.label} ${aliases[step.path] ?? ""} ${lifecycleViews[step.path]?.description ?? ""}`,
    href: `/systems/${systemId}/${step.href ?? step.path}`,
  })));
  if (understanding) sections.push({ id: "understanding", title: "Saved Understanding", group: "Sections", detail: "Requirements", terms: "saved understanding context document", href: `/systems/${systemId}/context/understanding` });
  const settings = [
    ["general", "Project details", "name description general"],
    ["token-usage", "Token usage", "AI input output tokens usage"],
    ["repository", "Code repository", "GitHub branch connection repository"],
    ...isAdmin ? [["reviews", "Review policy", "reviewer assignment approvals"]] : [],
    ...isAdmin || isOwner ? [["activity", "Project activity", "human conversations approvals edits documents"], ["archive", "Archive and deletion", "archive reactivate delete"]] : [],
  ].map(([id, title, terms]) => ({ id: `settings-${id}`, title, group: "Settings", detail: "Project settings", terms: `${title} ${terms}`, href: `/systems/${systemId}/settings#system-settings-${id}` }));
  const documents = files.filter((file) => file.systemId === systemId).map((file) => ({
    id: `file-${file.id}`, title: file.name, group: "Documents", detail: file.sourceType || "Input document",
    terms: `${file.name} ${file.sourceType ?? ""}`, file,
  }));
  return [...sections, ...documents, ...settings];
}

export function matchProjectSearch(entries, query) {
  const words = query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  return entries.filter((entry) => words.every((word) => entry.terms.toLocaleLowerCase().includes(word)))
    .sort((a, b) => Number(b.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())) - Number(a.title.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())));
}
