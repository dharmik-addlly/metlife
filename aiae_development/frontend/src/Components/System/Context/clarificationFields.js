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

const conditionSeparator = "\n\nCondition: ";

export function savedChoiceText(choices, condition = "") {
  return choices.join("\n") + (condition.trim() ? conditionSeparator + condition.trim() : "");
}

function draftText(draft) {
  return draft?.choices ? savedChoiceText(draft.choices, draft.condition) : draft;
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
    if (question.recommended && !draftText(next[question.id])?.trim()) {
      next[question.id] = editableDraft(question, question.recommended);
    }
  }
  return next;
}

export function editableDraft(question, saved = "") {
  if (!question.options?.length || !saved) return saved;
  const split = saved.indexOf(conditionSeparator);
  const labels = split < 0 ? saved : saved.slice(0, split);
  const choices = labels.trim().split(/\r?\n/);
  if ((!question.multiple && choices.length !== 1) || new Set(choices).size !== choices.length ||
    !choices.every((choice) => question.options.includes(choice))) return saved;
  return { choices, condition: split < 0 ? "" : saved.slice(split + conditionSeparator.length) };
}

export function toggleChoiceDraft(question, draft, option) {
  const selected = new Set(draft?.choices);
  if (selected.has(option)) selected.delete(option);
  else {
    if (!question.multiple) selected.clear();
    selected.add(option);
  }
  const choices = question.options.filter((value) => selected.has(value));
  const condition = typeof draft === "string"
    ? (normalizeAnswer(draft) === "Not sure" ? "" : draft)
    : draft?.condition ?? "";
  return choices.length ? { choices, condition } : condition;
}

export function updatedAnswer(question, draft, savedDraft) {
  return normalizeAnswer(draftText(draft)) === normalizeAnswer(savedDraft) ? null : answerFromDraft(question, draft);
}

export function answerFromDraft(question, draft) {
  if (draft?.choices?.length) {
    const condition = draft.condition?.trim();
    return { question_id: question.id, selected_answers: draft.choices,
      ...(condition ? { selection_condition: condition } : {}) };
  }
  const text = normalizeAnswer(draft);
  if (!text) return null;
  if (text === "Not sure") return { question_id: question.id, not_sure: true };
  return { question_id: question.id, custom_answer: text };
}
