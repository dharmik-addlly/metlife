import { useMemo } from "react";
import useRequirementState from "../System/Requirement/useRequirementState";
import { contextProgress } from "../System/Context/contextProgress";
import { dataStagePercent } from "../System/Data/dataProgress";
import { designProgress, prototypeProgress } from "../Design/designProgress";
import { planStagePercent } from "../System/Plan/BuildPlan";
import { codingRunProgress } from "../System/Build/Coding";
import { codeReviewProgress } from "../System/Build/ReviewAndApprove";
import { sandboxRunProgress } from "../System/Build/BuildSandbox";
import { sampleDataProgress } from "../System/Build/SampleDataGenerator";
import { testStagePercent } from "../System/Test/Testing";
import { uatStagePercent } from "../System/UT/UserTesting";
import { handoverStagePercent } from "../System/Handover/Handover";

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
  const sandbox = sandboxRunProgress.use(systemId);
  const sampleData = sampleDataProgress.use(systemId);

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
      build: sampleData.done
        ? 100
        : sandbox.done
          ? 75
          : codeReview.approved
            ? 50
            : coding.done
              ? 25
              : 0,
      test: testStagePercent(systemId),
      uat: uatStagePercent(systemId),
      handover: handoverStagePercent(systemId),
    }),
    [
      systemId,
      context,
      design,
      prototype,
      coding,
      codeReview,
      sandbox,
      sampleData,
      requirements.percent,
    ],
  );
}
