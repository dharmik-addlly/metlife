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

const artifactCitation = /^.+?\s*\|\s*([\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12})$/i;

function resolveClarificationCitation(reference, files) {
  // Saved questions can contain either "file | ID" or "[file | ID]".
  const value = reference.startsWith("[") && reference.endsWith("]") ? reference.slice(1, -1).trim() : reference;
  const link = value.match(artifactCitation);
  if (link) return files.find((file) => file.artifactId.toLowerCase() === link[1].toLowerCase());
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

/** Match the exact cited reply, including earlier batches and corrected answers. */
export function clarificationEvidence(messages = []) {
  const questions = messages.filter((message) => message.message_kind === "clarification_question")
    .sort((a, b) => a.sequence_no - b.sequence_no);
  const byId = new Map(questions.map((question, index) => [question.id, { question, number: index + 1 }]));
  const answers = new Map();
  for (const answer of messages) {
    if (answer.message_kind !== "clarification_answer") continue;
    const entry = byId.get(answer.reply_to_message_id ?? answer.question_id);
    if (!entry) continue;
    const { question, number } = entry;
    if (question.question_batch_id && answer.question_batch_id && question.question_batch_id !== answer.question_batch_id) continue;
    const topic = question.question_topic?.trim() || question.body;
    answers.set(answer.id, { question, answer, label: `Q${number} · ${topic}` });
  }
  return answers;
}

function normalizeAnswer(draft) {
  const text = (draft ?? "").trim();
  return text.toLowerCase() === "not sure" ? "Not sure" : text;
}

export function answerOptions(message) {
  const mode = message.question_answer_mode ?? message.answer_mode;
  const values = readClarificationList(message.suggested_answers_text, message.suggested_answers);
  const options = ["single_choice", "multiple_choice"].includes(mode) && values.length >= 2 ? values : [];
  const recommendation = message.recommended_answer?.trim();
  const recommended = recommendation && (mode === "free_text" ||
    (mode === "single_choice" && options.includes(recommendation))) ? recommendation : "";
  return { options, multiple: mode === "multiple_choice", recommended };
}

export function fillRecommendations(questions, drafts) {
  const next = { ...drafts };
  for (const question of questions) {
    if (question.recommended && !next[question.id]?.trim()) {
      next[question.id] = question.recommended;
    }
  }
  return next;
}

export function selectedOptions(question, draft) {
  if (!question.options?.length || !draft?.trim()) return [];
  const lines = draft.trim().split(/\r?\n/);
  if (!question.multiple && lines.length !== 1) return [];
  if (new Set(lines).size !== lines.length || !lines.every((line) => question.options.includes(line))) return [];
  return lines;
}

export function toggleOption(question, draft, option) {
  const selected = new Set(selectedOptions(question, draft));
  if (selected.has(option)) selected.delete(option);
  else if (!question.multiple) return option;
  else selected.add(option);
  return question.options.filter((value) => selected.has(value)).join("\n");
}

export function updatedAnswer(question, draft, savedDraft) {
  return normalizeAnswer(draft) === normalizeAnswer(savedDraft) ? null : answerFromDraft(question, draft);
}

export function answerFromDraft(question, draft) {
  const text = normalizeAnswer(draft);
  if (!text) return null;
  if (text === "Not sure") return { question_id: question.id, not_sure: true };
  const selected = selectedOptions(question, text);
  return selected.length
    ? { question_id: question.id, selected_answers: selected }
    : { question_id: question.id, custom_answer: text };
}
