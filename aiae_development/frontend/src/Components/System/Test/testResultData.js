import { caseCatalogue } from "../Requirement/testCaseCatalogue";
import { currentRun } from "./testingState";
import { buildTasksFor } from "../Build/buildService";

export function resultRows(system, build, state, requirements, suite) {
  if (suite === "cases") return caseCatalogue(system, requirements).allCases.map((item) => ({ ...item, name: `${item.scenarioTitle} · ${item.title}`, reqs: [item.req], status: "not-run", businessCase: true }));
  if (suite === "tasks") return buildTasksFor(system).flatMap((task) => (build.tasks[task.id]?.checks ?? []).map((check, index) => ({ ...check, id: `${task.id}-${index + 1}`, taskId: task.id, taskTitle: task.title, name: check.name, reqs: task.reqs ?? [] })));
  const run = currentRun(state, build);
  return [...(run?.results ?? []), ...(run?.error ? [{ id: "REG-ERROR", name: "Final regression execution", status: "failed", message: run.error, reqs: [] }] : [])];
}

export function resultStats(system, build, state, requirements) {
  const results = resultRows(system, build, state, requirements, "final");
  return [{ label: "Passed checks", value: results.filter((row) => row.status === "passed").length }, { label: "Failed checks", value: results.filter((row) => row.status === "failed").length }, { label: "Business cases not run", value: caseCatalogue(system, requirements).allCases.length }];
}

