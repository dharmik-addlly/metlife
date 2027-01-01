import { conversationBlocks } from "../../conversation/conversationBlocks.js";

const separator = "\n\nResponse:\n";
const normalize = (text) => text.replace(/\r\n/g, "\n").trim();
const header = /(?:^|\n\n| · )(Question|Assumption|Unmapped field|Clarification|Scope note|Decision) \d+ · (Context review|Business requirements|Requirements|Data sources|Field mapping|Data flow|ER diagram|Architecture|Interactive prototype|Implementation plan) (?:version|working draft based on version) \d+\n/g;

export const unresolved = /^(?:not sure|unknown|tbd|unresolved|still open|needs confirmation)[.!]?$/i;

// Preserve the user's words so the chat service can resolve their intent in context.
export function composeReviewReply(context, message) {
  return context.replace(/Response:\n$/, "Discussion:\n") + message;
}

const batchPrefix = "Review answers\n";

export function composeReviewBatch(items) {
  return items.length === 1 ? items[0] : batchPrefix + JSON.stringify(items);
}

export function reviewChatItems(body) {
  if (body.startsWith(batchPrefix)) {
    try {
      const items = JSON.parse(body.slice(batchPrefix.length));
      if (Array.isArray(items) && items.length > 1 && items.every((item) =>
        typeof item === "string" && reviewChatTurn(item))) return items;
    } catch {
      // Free-form chat may start with the same words.
    }
  }
  return [body];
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

// Keep the original numbering when reading older artifacts, as in saved_questions.
const brd = String.raw`(?:the )?(?:draft )?(?:business requirements document|(?:[\w.-]+[_-])?brd(?:\.(?:docx?|pdf))?)`;
const signoffRequest = new RegExp(
  `^has ${brd} (?:received (?:formal )?(?:approval|sign[- ]off)|been (?:formally )?(?:approved|signed off))`
  + String.raw`(?: \(name, date, and signature\))?(?: (?:from|by) (?:both )?(?:the )?business owner(?: and (?:the )?project representative)?)?\??$`,
);
const signoffStatement = new RegExp(
  String.raw`^formal approval \(name, date, and signature\) of ${brd} [^?;]+ is required to confirm agreement with [^?;]+$`,
);

function visibleReviewNote(note) {
  if (note.answer || !note.label.startsWith("Question ")) return true;
  const text = note.text.trim().toLowerCase().replace(/\s+/g, " ");
  return !signoffRequest.test(text) && !signoffStatement.test(text);
}

export function suggestedReviewAnswer(body, question) {
  if (!body) return "";
  // Keep the single answer line separate from any explanation that follows it.
  const blocks = conversationBlocks(body.replace(/\r?\n/g, "\n\n"));
  const suggestions = blocks.filter((block) => block.type === "suggestion");
  if (suggestions.length !== 1) return "";
  const { question: asked, answer } = suggestions[0];
  if (asked.replace(/\s+/g, " ").trim() !== question.replace(/\s+/g, " ").trim()) return "";
  if (/\b(?:Question|Suggested answer)(?:\*\*)?:/i.test(answer)) return "";
  const explanation = /(?:^|\s)(?:\*\*)?(?:(?:Reason|Rationale)(?:\*\*)?:|Sources?(?:\*\*)?:(?:\*\*)?\s*\[)/i;
  // Older suggestions sometimes appended the owner's confirmation reminder inline.
  return answer.split(explanation, 1)[0]
    .split(/(?<=[.!?])\s+This is a suggestion for the owner to confirm(?:, as\b|[.!]?$)/i, 1)[0].trim();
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
      ...record, answer, type: match[1], title: match[2],
      text: normalize(context.slice(match.index + match[0].length, headers[index + 1]?.index ?? context.length)),
    }));
  });
  return groups?.map((group) => ({ ...group, notes: group.notes.map((note) => {
    const type = note.label.replace(/ \d+$/, "");
    const text = normalize(note.text);
    const response = responses.find((record) => record.type === type && (
      record.text === text ||
      // Older Context replies retained compact aliases after the question.
      (note.section === "Open decisions" && record.title === "Context review" &&
        record.text.replace(/(?: \[source \d+\])+$/, "") === text)
    ));
    const answer = response && !unresolved.test(response.answer) ? {
      text: response.answer, savedAt: response.created_at, id: response.id,
      conversationId: response.conversation_id, stage: response.stage_key,
      ...(response.outcome ? { outcome: response.outcome } : {}),
    } : undefined;
    return { ...note, answer };
  }).filter(visibleReviewNote) }));
}
