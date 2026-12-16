function readList(value) {
  if (typeof value === "string") {
    try {
      const parsed = JSON.parse(value);
      if (Array.isArray(parsed)) return readList(parsed);
    } catch {
      // The current API stores list values as newline-separated text.
    }
    value = value.split(/\r?\n/);
  }
  return Array.isArray(value)
    ? [...new Set(value.filter((item) => typeof item === "string").map((item) => item.trim()).filter(Boolean))]
    : [];
}

export function readClarificationList(value, fallback) {
  const items = readList(value);
  return items.length ? items : readList(fallback);
}

const artifactCitation = /^\[([^\n]+?)\s*\|\s*([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})\]$/i;

function resolveClarificationCitation(reference, files) {
  const link = reference.match(artifactCitation);
  if (link) return files.find((file) => file.artifactId.toLowerCase() === link[2].toLowerCase());
  const named = files.filter((file) => file.name.toLowerCase() === reference.toLowerCase());
  const isLocator = /^(?:(?:section|table|page|figure|rule)\s+\d|[a-z]+-\d)/i.test(reference);
  return named.length === 1 ? named[0] : isLocator && files.length === 1 ? files[0] : undefined;
}

export function clarificationSourceFiles(references, files, questionCreatedAt) {
  const latest = Date.parse(questionCreatedAt);
  const available = files.filter((file) => file.artifactId && !(Date.parse(file.uploadedAt) > latest));
  return [...new Map(references.map((reference) => resolveClarificationCitation(reference, available))
    .filter(Boolean).map((file) => [file.artifactId, file])).values()];
}

function normalizeAnswer(draft) {
  const text = (draft ?? "").trim();
  return text.toLowerCase() === "not sure" ? "Not sure" : text;
}

export function updatedAnswer(question, draft, savedDraft) {
  return normalizeAnswer(draft) === normalizeAnswer(savedDraft) ? null : answerFromDraft(question, draft);
}

export function answerFromDraft(question, draft) {
  const text = normalizeAnswer(draft);
  if (!text) return null;
  return text === "Not sure"
    ? { question_id: question.id, not_sure: true }
    : { question_id: question.id, custom_answer: text };
}

/** Context drafting starts only after clarification has completed. */
export function hasNoClarificationQuestions({ batch, loading, error, contextFailure, contextDraftId, preparingPackage }) {
  return Boolean(contextDraftId || preparingPackage) && !batch && !loading && !error && !contextFailure;
}
