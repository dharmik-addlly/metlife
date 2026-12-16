import { useMemo } from "react";
import useRequirementState from "../System/Requirement/useRequirementState";
import { contextProgress } from "../System/Context/contextProgress";
import { dataStagePercent } from "../System/Data/dataProgress";
import { designProgress, prototypeProgress } from "../Design/designProgress";
import { planStagePercent } from "../System/Plan/planProgress";
import { buildProgress, buildPercent } from "../System/Build/buildProgress";
import { buildPlan } from "../../data/mockData";
import { testingState } from "../System/Test/testingState";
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
  const build = buildProgress.use(systemId);
  const testing = testingState.use(systemId);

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
      build: buildPercent(buildPlan.tasks, build.tasks),
      test: testStagePercentFrom(testing, build),
    }),
    [
      systemId,
      context,
      design,
      prototype,
      build,
      testing,
      requirements.percent,
    ],
  );
}
