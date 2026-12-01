import { createSessionStore } from "../../../util/sessionStore";
import { buildService } from "./buildService";

export const buildProgress = createSessionStore(() => ({ tasks: {}, running: false }));
const runs = new Map();

export const taskCompleted = (result) =>
  Boolean(result?.checks?.length) && result.checks.every((check) => check.status === "passed");

export const buildPercent = (tasks, results) =>
  tasks.length ? Math.round(tasks.filter((task) => taskCompleted(results[task.id])).length / tasks.length * 100) : 0;

export function stopBuild(systemId) {
  runs.get(systemId)?.abort();
}

export async function runBuild(systemId, tasks, taskId) {
  if (runs.has(systemId)) return;
  const controller = new AbortController();
  const { signal } = controller;
  const targets = taskId ? tasks.filter((task) => task.id === taskId) : tasks;
  const dependenciesMet = (task) => (task.deps ?? []).every((id) => taskCompleted(buildProgress.read(systemId).tasks[id]));
  if (!targets.length || (taskId && !dependenciesMet(targets[0]))) return;
  runs.set(systemId, controller);
  buildProgress.write(systemId, (state) => ({ ...state, running: true }));
  const updateTask = (id, result) => buildProgress.write(systemId, (state) => ({ ...state, tasks: { ...state.tasks, [id]: result } }));
  const attempted = new Set();
  try {
    while (!signal.aborted) {
      const ready = targets.filter((task) => !attempted.has(task.id) && !taskCompleted(buildProgress.read(systemId).tasks[task.id]) && dependenciesMet(task));
      if (!ready.length) break;
      await Promise.all(ready.map(async (task) => {
        attempted.add(task.id);
        updateTask(task.id, { status: "in-progress", checks: [] });
        try {
          const result = await buildService.runTask(task, { signal });
          if (!signal.aborted) updateTask(task.id, result);
        } catch (error) {
          updateTask(task.id, { status: "in-progress", checks: [], error: signal.aborted ? "Simulation stopped. Retry when ready." : error.message || "Build could not complete. Retry when ready." });
        }
      }));
    }
  } finally {
    runs.delete(systemId);
    buildProgress.write(systemId, (state) => ({ ...state, running: false }));
  }
}
