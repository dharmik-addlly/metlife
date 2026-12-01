import { buildCandidateWorkspace } from "../../../data/mockData";
import { createSessionStore } from "../../../util/sessionStore";

// Compatibility state for the retained, hidden What Changed component.
export const buildCandidateProgress = createSessionStore(() => ({
  version: buildCandidateWorkspace.version,
  signoffs: {},
  approved: false,
}));
