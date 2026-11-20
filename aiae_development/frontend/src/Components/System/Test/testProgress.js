import { evidenceProgress } from "./EvidenceReport";
import { finalTestingProgress } from "./FinalSystemTesting";
import { issueFixed, testingProgress } from "./Testing";

/**
 * The Test stage's place in the lifecycle.
 *
 * G9 is the last human approval gate and lives at Build Review. Test records
 * results: task tests with a decision, final validation, and the evidence
 * report. There is no extra sign-off gate here, so a recorded report finishes
 * the stage.
 */
export const testStagePercentFrom = (run, final, evidence) => {
  if (!run.done) return 0;
  if (!issueFixed(run)) return 33;
  if (!final.done) return 66;
  return evidence.createdAt ? 100 : 85;
};

export const testStagePercent = (systemId) =>
  testStagePercentFrom(
    testingProgress.read(systemId),
    finalTestingProgress.read(systemId),
    evidenceProgress.read(systemId),
  );
