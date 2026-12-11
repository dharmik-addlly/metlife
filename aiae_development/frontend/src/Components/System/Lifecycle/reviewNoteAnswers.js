const separator = "\n\nResponse:\n";
const normalize = (text) => text.replace(/\r\n/g, "\n").trim();
const header = /(?:^|\n\n| · )(Question|Assumption|Unmapped field|Clarification|Scope note|Decision) \d+ · (Business requirements|Requirements|Field mapping|Data flow|ER diagram|Implementation plan) (?:version|working draft based on version) \d+\n/g;
const unresolved = /^(?:not sure|unknown|tbd|unresolved|still open|needs confirmation)[.!]?$/i;

// Preserve the user's words so the chat service can resolve their intent in context.
export function composeReviewReply(context, message) {
  return context.replace(/Response:\n$/, "Discussion:\n") + message;
}

/** Keep the saved review linkage out of the message body shown in chat. */
export function reviewChatTurn(body) {
  const normalized = body.replace(/\r\n/g, "\n");
  const boundary = /\n\n(?:Discussion|Response):\n/.exec(normalized);
  if (!boundary) return null;
  const context = normalized.slice(0, boundary.index);
  const references = [...context.matchAll(header)];
  if (references.length !== 1 || references[0].index !== 0) return null;
  const heading = context.slice(0, references[0][0].length).trim();
  const question = context.slice(references[0][0].length).trim();
  const text = normalized.slice(boundary.index + boundary[0].length).trim();
  return question && text ? { heading, question, text } : null;
}

export const isReviewQuestion = (note) => /^(?:Question|Decision) /.test(note.label);

export function suggestedReviewAnswer(body, question) {
  const match = body?.match(/^Question: ([^\n]+)\nSuggested answer: ([^\n]+)$/mi);
  return match && match[1].replace(/\s+/g, " ").trim() === question.replace(/\s+/g, " ").trim()
    ? match[2].trim() : "";
}

export function reviewCounts(groups) {
  let open = 0;
  let answered = 0;
  let notes = 0;
  for (const group of groups ?? []) {
    for (const note of group.notes) {
      if (note.answer) answered++;
      else if (isReviewQuestion(note)) open++;
      else notes++;
    }
  }
  return { open, answered, notes };
}

/** Saved answers follow identical review items across this project's stages. */
export function applyReviewAnswers(groups, records) {
  const responses = records.flatMap((record) => {
    if (typeof record.body !== "string") return [];
    const body = normalize(record.body);
    const split = body.indexOf(separator);
    const answer = split < 0 ? "" : body.slice(split + separator.length).trim();
    if (!answer) return [];
    const context = body.slice(0, split);
    const headers = [...context.matchAll(header)];
    return headers.map((match, index) => ({
      ...record, answer, type: match[1],
      text: normalize(context.slice(match.index + match[0].length, headers[index + 1]?.index ?? context.length)),
    }));
  });
  return groups?.map((group) => ({ ...group, notes: group.notes.map((note) => {
    const type = note.label.replace(/ \d+$/, "");
    const response = responses.find((record) => record.type === type && record.text === normalize(note.text));
    const answer = response && !unresolved.test(response.answer) ? {
      text: response.answer, savedAt: response.created_at, id: response.id,
      conversationId: response.conversation_id, stage: response.stage_key,
    } : undefined;
    return { ...note, answer };
  }) }));
}
