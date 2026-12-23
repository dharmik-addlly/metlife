import assert from "node:assert/strict";
import test from "node:test";

import { updateRunProgress } from "../src/features/context/runProgress.js";

test("consecutive updates replace a single step and preserve its first sequence", () => {
  const read = (steps, sequence, message) => updateRunProgress(steps, sequence, {
    stage: "data_mapping", step: "reading_documents", message,
  });
  const steps = read(read([], 1, "Reading document"), 2, "Read document");
  assert.deepEqual(steps.map(({ id, message, status }) => [id, message, status]), [
    ["1", "Read document", "current"],
  ]);
});

test("a new task or stage starts a separate progress entry even when wording matches", () => {
  const check = (steps, sequence, stage, taskId) => updateRunProgress(steps, sequence, {
    stage, step: "checking", task_id: taskId, message: "Checking tests",
  });
  let steps = check([], 1, "build", "TASK-001");
  steps = check(steps, 2, "build", "TASK-002");
  steps = check(steps, 3, "final_tests");
  assert.deepEqual(steps.map(({ id, status }) => [id, status]), [
    ["1", "done"], ["2", "done"], ["3", "current"],
  ]);
});

test("returning to an earlier step preserves the intermediate work in order", () => {
  let steps = updateRunProgress([], 1, { step: "generating", message: "Drafting" });
  steps = updateRunProgress(steps, 2, { step: "validating", message: "Checking" });
  steps = updateRunProgress(steps, 3, { step: "generating", message: "Refining" });
  assert.deepEqual(steps.map(({ message, status }) => [message, status]), [
    ["Drafting", "done"], ["Checking", "done"], ["Refining", "current"],
  ]);
});

test("step progress uses reported counts and resets when units are unknown", () => {
  const report = (steps, details) => updateRunProgress(steps, 1, {
    message: "Reviewing", step: "review", ...details,
  });
  let steps = report([], { documents_completed: 1, documents_total: 2 });
  assert.deepEqual(steps[0].progress, { completed: 1, total: 2 });
  steps = report(steps, { chunks_completed: 0, chunks_total: 12 });
  assert.deepEqual(steps[0].progress, { completed: 0, total: 12 });
  for (const total of [0, 2, undefined]) {
    steps = report(steps, { chunks_completed: 3, chunks_total: total });
    assert.equal(steps[0].progress, undefined);
  }
});
