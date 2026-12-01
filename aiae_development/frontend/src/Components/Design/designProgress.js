import { createSessionStore } from "../../util/sessionStore";

/**
 * The Solution Design approval outlives the page for this session.
 * The retained prototype component uses its own separate approval store.
 */
export const designProgress = createSessionStore(() => ({ approved: false, signoffs: {} }));

export const prototypeProgress = createSessionStore(() => ({ approved: false, signoffs: {} }));
