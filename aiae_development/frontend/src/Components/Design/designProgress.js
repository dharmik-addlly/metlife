import { createSessionStore } from "../../util/sessionStore";

/**
 * The Design stage's two sign-offs.
 *
 * The architecture is approved before there is a prototype to look at, so they
 * are kept apart. Both live outside the views so moving between them, or
 * leaving the system and coming back, does not lose the sign-off. Nothing is
 * written to storage.
 */
export const designProgress = createSessionStore(() => ({ approved: false }));

export const prototypeProgress = createSessionStore(() => ({ approved: false }));
