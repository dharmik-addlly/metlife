import { createSessionStore } from "../../../util/sessionStore";
import {
  caseDependencies,
  scenarioCases,
  testCasesScreen,
} from "../../../data/mockData";

const { caseTypes, evidence } = testCasesScreen;

/**
 * The test and UAT cases for a system.
 *
 * AIAE drafts them the first time the screen opens, and the QA Lead's approval
 * locks them — that lock is what lets Data design open. Kept outside the view
 * so leaving the screen, or the system, does not lose the draft or the sign-off.
 * Nothing is written to storage.
 */
export const testCasesProgress = createSessionStore(() => ({
  draftStep: 0,
  drafted: false,
  locked: false,
  lockedAt: null,
  /** Who has approved, by gate role. The cases lock once every owner has. */
  signoffs: {},
}));

export const DRAFT_STEPS = testCasesScreen.draftSteps.length;

export const lockTestCases = (systemId) =>
  testCasesProgress.write(systemId, (current) => ({
    ...current,
    drafted: true,
    locked: true,
    lockedAt: Date.now(),
  }));

export const CASE_TONE = Object.fromEntries(
  caseTypes.map((type) => [type.id, type.tone]),
);

/**
 * The locked POC Test Specification: every scenario gets one case of each type
 * in `testCasesScreen.caseTypes`. The positive case comes straight from the
 * scenario. The other six are written for that scenario in `scenarioCases`; a
 * scenario without them falls back to the type's general wording.
 */
export const casesFor = (scenario) =>
  caseTypes.map((type) => {
    const written = scenarioCases[scenario.id]?.[type.id];
    const id = `TC-${scenario.id}-${type.suffix}`;

    return {
      id,
      type: type.id,
      label: type.label,
      title: written?.[0] ?? type.title,
      steps:
        type.id === "positive"
          ? [scenario.given, scenario.when]
          : [written?.[1] ?? type.setup, scenario.when],
      expected:
        type.id === "positive" ? scenario.then : (written?.[2] ?? type.expected),
      evidence: evidence[type.id],
      dependsOn: caseDependencies[id] ?? [],
    };
  });
