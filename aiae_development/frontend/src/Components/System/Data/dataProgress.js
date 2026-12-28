import { dataSources } from "../../../data/mockData.js";
import { lifecycleModules } from "../../../util/Common.js";

// Only the sample Boards hub uses fixture readiness. Live projects use lifecycleProgress.
export function dataStagePercent() {
  const { sources } = dataSources;
  const views = lifecycleModules.find((item) => item.id === "data")?.views;
  if (!sources.length || !views?.some((view) => view.id === "sources")) return 0;

  const ready = sources.filter((source) =>
    source.owner && (source.access ?? "unconfirmed") !== "unconfirmed" &&
    (source.direction === "out" || source.fields?.length || source.sheetPending)
  );
  // Sample sources are never signed off. The other steps have no saved approvals.
  const sourcePercent = Math.min(Math.round(100 * ready.length / sources.length), 99);
  return Math.round(sourcePercent / views.length);
}
