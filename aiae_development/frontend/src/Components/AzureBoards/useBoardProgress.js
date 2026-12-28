import { useMemo } from "react";
import { requirementDetails } from "../../data/mockData";
import { CONTEXT_VIEWS, contextProgress } from "../System/Context/contextProgress";
import { dataStagePercent } from "../System/Data/dataProgress";

// The sample boards hub reads its fixtures. Project boards receive live progress from SystemLayout.
export default function useBoardProgress(systemId) {
  const context = contextProgress.use(systemId);

  return useMemo(() => {
    const { items } = requirementDetails;
    const reviewed = items.filter((item) => item.status === "reviewed" || item.status === "changed");
    const finished = CONTEXT_VIEWS.filter((id) => context.finished.includes(id));
    return {
      context: Math.round((finished.length / CONTEXT_VIEWS.length) * 100),
      requirements: items.length ? Math.round((reviewed.length / items.length) * 100) : 0,
      data: dataStagePercent(),
    };
  }, [context]);
}
