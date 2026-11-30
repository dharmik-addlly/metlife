import { createSessionStore } from "../../../util/sessionStore";

/**
 * Everything done in the Context stage, per system.
 *
 * It lives in its own file, like every other stage's progress, rather than in
 * the layout: leaving a system and coming back remounts the screen, and so does
 * editing the layout while the app is open. Work that was already finished must
 * not start again or lock itself either time — and the stages must reset
 * together or not at all, never Context alone.
 */
export const contextProgress = createSessionStore(() => ({
  finished: [],
  approved: false,
  /** True once the Understanding analysis has been started and completed. */
  analysisDone: false,
  answers: {},
  /** Package version; a material source change makes the next one. */
  version: 1,
  /** Who has signed the gate: "data", "business". */
  signoffs: [],
  /** One entry per version after the first: what changed, and why. */
  changes: [],
  /**
   * Who handles each open item on the Understanding page, by item id:
   * { impact, priority, ownerId, treatment, action }.
   */
  pending: {},
}));

/*
 * A stored answer is one string, so the rest of the app reads it unchanged:
 *   "Not sure" / "Skip"        no detail
 *   "Sure: a\nb"               the listed answers picked (choice questions), or
 *                              the written answer (free-text questions)
 *   "Other: text"              the owner's own answer, in words
 *   "Document: name.pdf"       a document attached as the answer
 * Selected answers are joined with a newline, as the backend stores them.
 */
export const SURE_PREFIX = "Sure: ";
export const OTHER_PREFIX = "Other: ";
export const DOCUMENT_PREFIX = "Document: ";
export const SKIP_ANSWER = "Skip";
export const NOT_SURE = "Not sure";

const prefixOf = (answer) =>
  [SURE_PREFIX, OTHER_PREFIX, DOCUMENT_PREFIX].find((prefix) =>
    answer.startsWith(prefix),
  );

/** The option an answer belongs to ("Other: …" and "Document: …" → "Other"). */
export const answerChoice = (answer) => {
  if (typeof answer !== "string" || answer.length === 0) return null;
  const prefix = prefixOf(answer);
  if (prefix === SURE_PREFIX || answer === "Sure") return "Sure";
  if (prefix === OTHER_PREFIX || prefix === DOCUMENT_PREFIX || answer === "Other") {
    return "Other";
  }
  return answer;
};

/** What follows the prefix: the picks, the typed answer or the file name. */
export const answerDetail = (answer) => {
  if (typeof answer !== "string") return "";
  const prefix = prefixOf(answer);
  return prefix ? answer.slice(prefix.length) : "";
};

/** The listed answers picked under Sure. */
export const selectedAnswers = (answer) =>
  answerChoice(answer) === "Sure"
    ? answerDetail(answer).split("\n").filter(Boolean)
    : [];

/** The description typed for "Other", or "" when there is none. */
export const otherNote = (answer) =>
  typeof answer === "string" && answer.startsWith(OTHER_PREFIX)
    ? answerDetail(answer)
    : "";

/** The attached file's name when the answer is a document, or "". */
export const attachedDocument = (answer) =>
  typeof answer === "string" && answer.startsWith(DOCUMENT_PREFIX)
    ? answerDetail(answer)
    : "";

/** Skip and Not sure are decisions, not blanks: Sure and Other need their content. */
export const isAnswerComplete = (answer) => {
  const choice = answerChoice(answer);
  if (!choice) return false;
  if (choice === "Sure" || choice === "Other") {
    return answerDetail(answer).trim().length > 0;
  }
  return true;
};

/** How the answer reads in the register and the review screen. */
export const answerLabel = (answer) => {
  const choice = answerChoice(answer);
  if (choice === "Sure") return `Sure — ${selectedAnswers(answer).join(", ")}`;
  if (attachedDocument(answer)) return `Document — ${attachedDocument(answer)}`;
  if (choice === "Other") return `Other — ${otherNote(answer).trim()}`;
  return choice ?? String(answer ?? "");
};
