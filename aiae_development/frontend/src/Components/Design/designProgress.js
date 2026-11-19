import { createSessionStore } from "../../util/sessionStore";

/**
 * The Design stage's review records.
 *
 * Architecture is a review confirmation before there is a prototype to look
 * at; the prototype carries the G8 sign-off. They are kept apart and live
 * outside the views so moving between them, or leaving the system and coming
 * back, does not lose the record. Nothing is written to storage.
 */
export const designProgress = createSessionStore(() => ({ approved: false, signoffs: {} }));

export const prototypeProgress = createSessionStore(() => ({ approved: false, signoffs: {} }));
