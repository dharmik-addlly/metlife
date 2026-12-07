import { createSessionStore } from "../../../util/sessionStore";
import { createUuid } from "../../../util/createUuid";
import { buildProgress, buildPercent } from "../Build/buildProgress";
import { buildPlan } from "../../../data/mockData";
import { testingService } from "./testingService";
import { buildTasksFor } from "../Build/buildService";

export const testingState = createSessionStore(() => ({ run: null, evidenceApproval: null, handoverApproval: null, requests: [] }));
const active = new Map();
export const buildSignature = (build) => JSON.stringify(build.tasks);
export const buildReady = (build) => !build.running && buildPercent(buildPlan.tasks, build.tasks) === 100;
export const currentRun = (state, build) => state.run?.buildSignature === buildSignature(build) && buildReady(build) ? state.run : null;
export const finalPassed = (run) => Boolean(run?.results?.length) && run.status === "passed" && run.results.every((result) => result.status === "passed");
export const currentApproval = (approval, run) => approval?.runId === run?.id ? approval : null;
export const testingPercent = (state, build) => {
  const run = currentRun(state, build);
  if (!finalPassed(run)) return 0;
  if (!currentApproval(state.evidenceApproval, run)) return 33;
  return currentApproval(state.handoverApproval, run) ? 100 : 67;
};

export async function runFinalTests(system) {
  const systemId = system.id;
  const build = buildProgress.read(systemId);
  if (!buildReady(build) || active.has(systemId)) return;
  const controller = new AbortController();
  active.set(systemId, controller);
  const signature = buildSignature(build);
  const id = createUuid();
  const startedAt = new Date().toISOString();
  testingState.write(systemId, (state) => ({ ...state, run: { id, status: "running", buildSignature: signature, startedAt, scope: "Simulation", results: [] }, evidenceApproval: null, handoverApproval: null }));
  try {
    const results = await testingService.run(buildTasksFor(system), { signal: controller.signal });
    const liveBuild = buildProgress.read(systemId);
    if (signature !== buildSignature(liveBuild) || !buildReady(liveBuild)) {
      testingState.write(systemId, (state) => ({ ...state, run: null }));
      return;
    }
    testingState.write(systemId, (state) => ({ ...state, run: { ...state.run, status: results.every((row) => row.status === "passed") ? "passed" : "failed", results, finishedAt: new Date().toISOString() } }));
  } catch (error) {
    testingState.write(systemId, (state) => ({ ...state, run: { ...state.run, status: "failed", error: error.message || "Final regression could not complete.", finishedAt: new Date().toISOString() } }));
  } finally { active.delete(systemId); }
}

export function approveTesting(systemId, kind, by) {
  const state = testingState.read(systemId);
  const run = currentRun(state, buildProgress.read(systemId));
  if (!finalPassed(run) || (kind === "handoverApproval" && !currentApproval(state.evidenceApproval, run))) return;
  testingState.write(systemId, (value) => ({ ...value, [kind]: { by, at: new Date().toISOString(), version: buildPlan.version, runId: run.id } }));
}

export function requestTestingChanges(systemId, kind, message, by) {
  testingState.write(systemId, (state) => ({ ...state, evidenceApproval: kind === "evidenceApproval" ? null : state.evidenceApproval, handoverApproval: null, requests: [...state.requests, { kind, message, by, at: new Date().toISOString() }] }));
}
