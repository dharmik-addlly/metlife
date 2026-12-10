import assert from "node:assert/strict";
import test from "node:test";
import { describeCurrentWork, runMilestones, runProgressStep, updateRunProgress } from "../src/features/context/runProgress.js";

test("keeps one entry per milestone and puts the current step last", () => {
  const event = (steps, n, step, message) => updateRunProgress(steps, n, { step, stage: "requirements", message });
  const reading = event([], 1, "reading", "Read 1 of 10 documents");
  const reviewed = event(reading, 2, "review", "Checking the requirements");
  const updated = event(reviewed, 3, "reading", "Read 10 of 10 documents");
  assert.deepEqual(updated.map(({ message }) => message), ["Checking the requirements", "Read 10 of 10 documents"]);
  assert.deepEqual(event(updated, 4, "review", "Checking the requirements").map(({ id }) => id), ["3", "4"]);
});

test("deduplicates repeated wording within a stage without losing a different stage's milestone", () => {
  const event = (steps, n, stage, step) => updateRunProgress(steps, n, { stage, step, message: "  Checking sources  " });
  const original = event(event([], 1, "data_mapping", "reading"), 2, "data_flow", "reading");
  assert.deepEqual(event(original, 3, "data_mapping", "checking").map(({ id }) => id), ["2", "3"]);
});

test("shows one source-document summary across reading and review", () => {
  const documentEvent = (steps, n, step, count) => updateRunProgress(steps, n, {
    stage: "data_mapping", step, message: "Source event", documents_completed: count, documents_total: 4,
  });
  let steps = documentEvent([], 1, "reading_documents", 4);
  steps = documentEvent(steps, 2, "reviewing_documents", 2);
  assert.deepEqual(steps.map(({ message }) => message), ["Reviewing source documents · 2 of 4"]);
  steps = documentEvent(steps, 3, "reviewing_documents", 4);
  assert.deepEqual(steps.map(({ message }) => message), ["4 source documents reviewed"]);
});

test("describes the reported phase in plain language without showing raw logs", () => {
  const updates = updateRunProgress([], 1, { stage: "data_mapping", step: "drafting", message: "Creating field mapping and feasibility" });
  assert.equal(describeCurrentWork("data_mapping_feasibility", updates[0]), "Working out where each source field goes in the app.");
  assert.equal(describeCurrentWork("requirement_baseline", undefined, "checking"), "Checking the result against the project inputs.");
  assert.equal(describeCurrentWork("html_prototype", undefined, "queued"), "Waiting for AIAE to start.");
});

test("reports real run phases without counting document logs as separate steps", () => {
  const states = (step) => runMilestones("architecture_design", undefined, step).map(({ status }) => status);
  assert.deepEqual(states("queued"), ["pending", "pending", "pending", "pending"]);
  assert.deepEqual(states(undefined), states("queued"));
  assert.deepEqual(states("inputs"), ["current", "pending", "pending", "pending"]);
  assert.deepEqual(states("reviewing_documents"), states("inputs"));
  assert.deepEqual(states("generating"), ["done", "current", "pending", "pending"]);
  assert.deepEqual(states("validating"), ["done", "done", "current", "pending"]);
  assert.deepEqual(states("saving"), ["done", "done", "done", "current"]);
  assert.deepEqual(states("completed"), ["done", "done", "done", "done"]);
});

test("automatic recovery supersedes stale progress and resumes with the next attempt", () => {
  const kind = "synthetic_dataset";
  const recovery = { stage: "synthetic_data", step: "stage_retry_scheduled", message: "Recovering" };
  const steps = updateRunProgress([], 1, { stage: "synthetic_data", step: "completed", message: "Saved" });
  const queuedStep = runProgressStep({ status: "queued", current_step: recovery.step });
  assert.equal(describeCurrentWork(kind, steps[0], queuedStep), "AIAE is retrying this stage automatically.");
  assert.deepEqual(runMilestones(kind, steps[0], queuedStep).map((step) => step.status), Array(4).fill("pending"));
  const requeued = updateRunProgress(steps, 2, recovery);
  assert.equal(describeCurrentWork(kind, requeued.at(-1), "completed"), "AIAE is retrying this stage automatically.");
  const resumed = updateRunProgress(requeued, 3, { stage: "synthetic_data", step: "generating", message: "Creating data" });
  assert.equal(describeCurrentWork(kind, resumed.at(-1), "generating"), "Making sample records to exercise the test scenarios.");
  assert.equal(runProgressStep({ status: "queued" }), "queued");
});
