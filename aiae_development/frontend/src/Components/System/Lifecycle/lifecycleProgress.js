import { countedLifecycleModules, lifecycleModules } from "../../../util/Common.js";
import { buildTaskPercent } from "../Build/buildPresentation.js";
import { backendStages, isApproved, lifecycleViews, moduleBackendStages } from "./stages.js";

function viewComplete(state, moduleId, viewId, progress) {
  if (viewId === "inputs") return progress.inputsComplete;
  if (viewId === "clarification") {
    const batch = state.clarification;
    return progress.contextDraft || (batch?.required > 0 && batch.answered === batch.required);
  }
  const view = lifecycleViews[moduleId + "/" + viewId];
  const artifact = state.artifacts[view?.kind];
  if (viewId === "sources") return artifact || progress.startingDesign;
  return isApproved(artifact);
}

export function lifecycleProgress(state, progress) {
  const doneViewsByModule = {};
  const moduleProgressById = {};
  if (!state) return { doneViewsByModule, moduleProgressById };

  const current = Math.max(backendStages.indexOf(state.current_stage), 1);
  for (const { id, views } of lifecycleModules) {
    const target = backendStages.indexOf(moduleBackendStages[id]);
    if (target < 0) continue;
    const done = views.filter((view) => viewComplete(state, id, view.id, progress));
    doneViewsByModule[id] = done.map((view) => view.id);
    const handoverReady = id === "test" && isApproved(state.artifacts.final_test_report);
    if (target < current || handoverReady) moduleProgressById[id] = 100;
    else if (target === current) moduleProgressById[id] = Math.min(99, Math.round(done.length / views.length * 100));
    else moduleProgressById[id] = 0;
  }
  if (progress.buildTasks) {
    moduleProgressById.build = Math.max(moduleProgressById.build, buildTaskPercent(progress.buildTasks));
  }
  return { doneViewsByModule, moduleProgressById };
}

// Boards show progress only through the first unfinished stage.
export function reachedProgress(percentages) {
  const reached = new Set();
  for (const { id } of countedLifecycleModules) {
    reached.add(id);
    if ((percentages[id] ?? 0) < 100) break;
  }
  return Object.fromEntries(Object.entries(percentages).map(([id, percent]) => [
    id, reached.has(id) ? percent : 0,
  ]));
}
