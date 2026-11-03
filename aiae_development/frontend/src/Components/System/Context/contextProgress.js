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
  visited: [],
  approved: false,
  answers: {},
  /** Package version; a material source change makes the next one. */
  version: 1,
  /** Who has signed the gate: "data", "business". */
  signoffs: [],
  /** One entry per version after the first: what changed, and why. */
  changes: [],
}));
