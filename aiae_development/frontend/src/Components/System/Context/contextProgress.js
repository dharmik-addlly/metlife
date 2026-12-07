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
