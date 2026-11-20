import { useMemo } from "react";
import useRequirementState from "../System/Requirement/useRequirementState";
import { contextProgress } from "../System/Context/contextProgress";
import { dataStagePercent } from "../System/Data/dataProgress";
import { designProgress, prototypeProgress } from "../Design/designProgress";
import { planStagePercent } from "../System/Plan/BuildPlan";
import { codingRunProgress } from "../System/Build/Coding";
import { codeReviewProgress } from "../System/Build/ReviewAndApprove";
import { sandboxProgress } from "../System/Build/BuildSandbox";
import { evidenceProgress } from "../System/Test/EvidenceReport";
import { finalTestingProgress } from "../System/Test/FinalSystemTesting";
import { testingProgress } from "../System/Test/Testing";
import { testStagePercentFrom } from "../System/Test/testProgress";

/** The Context stage's three views, each worth a third of the stage. */
const CONTEXT_VIEWS = ["clarification", "understanding", "package"];

/**
 * A system's stage progress, as the board should read it.
 *
 * The layout computes the same picture while a system is open; the workspace
 * boards hub needs it without the system open, so every stage reads its own
 * session store directly. The reactive `use` accessors mean the hub re-renders
 * when a stage moves, exactly like an open system would.
 */
export default function useBoardProgress(systemId) {
  const requirements = useRequirementState(systemId);
  const context = contextProgress.use(systemId);
  const design = designProgress.use(systemId);
  const prototype = prototypeProgress.use(systemId);
  const coding = codingRunProgress.use(systemId);
  const codeReview = codeReviewProgress.use(systemId);
  const sandbox = sandboxProgress.use(systemId);
  const taskTests = testingProgress.use(systemId);
  const finalTests = finalTestingProgress.use(systemId);
  const evidence = evidenceProgress.use(systemId);

  return useMemo(
    () => ({
      context: Math.round(
        (CONTEXT_VIEWS.filter((viewId) => context.finished.includes(viewId))
          .length /
          CONTEXT_VIEWS.length) *
          100,
      ),
      requirements: requirements.percent,
      data: dataStagePercent(systemId),
      design:
        design.approved && prototype.approved ? 100 : design.approved ? 50 : 0,
      plan: planStagePercent(systemId),
      build: sandbox.reviewed
        ? 100
        : codeReview.approved
          ? 50
          : coding.done
            ? 25
            : 0,
      test: testStagePercentFrom(taskTests, finalTests, evidence),
    }),
    [
      systemId,
      context,
      design,
      prototype,
      coding,
      codeReview,
      sandbox,
      taskTests,
      finalTests,
      evidence,
      requirements.percent,
    ],
  );
}
