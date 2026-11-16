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
  answers: {},
  /** Package version; a material source change makes the next one. */
  version: 1,
  /** Who has signed the gate: "data", "business". */
  signoffs: [],
  /** One entry per version after the first: what changed, and why. */
  changes: [],
}));

/** Stored answer when the owner wants to describe their own point of view. */
export const OTHER_PREFIX = "Other: ";
export const SKIP_ANSWER = "Skip";
export const NOT_SURE = "Not sure";

/** The chip an answer belongs to ("Other: …" → "Other"). */
export const answerChoice = (answer) => {
  if (typeof answer !== "string" || answer.length === 0) return null;
  return answer.startsWith(OTHER_PREFIX) || answer === "Other" ? "Other" : answer;
};

/** The description typed for "Other", or "" when there is none. */
export const otherNote = (answer) =>
  typeof answer === "string" && answer.startsWith(OTHER_PREFIX)
    ? answer.slice(OTHER_PREFIX.length)
    : "";

/** Skip is a decision, not a blank: only Other needs a description. */
export const isAnswerComplete = (answer) => {
  const choice = answerChoice(answer);
  if (!choice) return false;
  if (choice === "Other") return otherNote(answer).trim().length > 0;
  return true;
};

/** How the answer reads in the register and the review screen. */
export const answerLabel = (answer) => {
  const choice = answerChoice(answer);
  if (choice === "Other") return `Other — ${otherNote(answer).trim()}`;
  return choice ?? String(answer ?? "");
};
