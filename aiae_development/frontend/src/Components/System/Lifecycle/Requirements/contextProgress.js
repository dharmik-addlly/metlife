import { createSessionStore } from "../../../../util/sessionStore.js";

export const CONTEXT_VIEWS = ["clarification", "understanding", "package"];
export const contextProgress = createSessionStore(() => ({ finished: [] }));

export function finishContextView(systemId, viewId) {
  contextProgress.write(systemId, (current) => current.finished.includes(viewId)
    ? current
    : { finished: [...current.finished, viewId] });
}

export function reopenClarification(systemId) {
  contextProgress.write(systemId, ({ finished }) => ({
    finished: finished.filter((id) => !CONTEXT_VIEWS.includes(id)),
  }));
}
