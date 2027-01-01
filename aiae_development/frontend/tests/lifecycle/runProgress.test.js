import assert from "node:assert/strict";
import test from "node:test";

import { currentRunSteps, sourceEvidenceFailure, updateRunProgress } from "../../src/Components/System/Lifecycle/Shared/state/runProgress.js";

test("old events cannot replace a newer mapping status during replay", () => {
  const run = { event_sequence: 158, message: "Checking field mapping" };
  const draft = { stage: "data_mapping", step: "drafting", message: "Creating data sources" };
  const replay = updateRunProgress([], 126, draft);
  assert.equal(currentRunSteps(run, replay).at(-1).status, "done");
  const live = updateRunProgress(replay, 160, { ...draft, message: "Repairing mappings" });
  assert.equal(currentRunSteps(run, live).at(-1).status, "current");
  assert.equal(live.at(-1).id, "126");
  assert.equal(replay.at(-1).status, "current");
});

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

test("parallel tasks survive replay, completion of a sibling and cancellation notices", () => {
  const report = (steps, sequence, task_id, status, attempt = 1) => updateRunProgress(steps, sequence, {
    stage: "build", step: "checking", message: task_id, task_id, status, attempt,
  });
  let steps = report([], 1, "A", "running");
  steps = report(steps, 2, "B", "running");
  assert.deepEqual(steps.map(s => s.status), ["current", "current"]);
  assert.equal(currentRunSteps({ event_sequence: 8, message: "Working" }, steps)[1].status, "current");
  steps = report(steps, 3, "A", "completed");
  assert.deepEqual(steps.map(s => [s.id, s.status]), [["2", "current"], ["1", "done"]]);
  steps = report(steps, 4, "A", "running", 2);
  steps = report(steps, 5, "A", "failed", 1);
  assert.equal(steps.filter(s => s.status === "current").length, 2);
  steps = updateRunProgress(steps, 6, { message: "Stopping" }, "agent_run_cancellation_requested");
  assert.equal(steps.find(s => s.id === "2").status, "current");
  assert.equal(updateRunProgress(steps, 7, {}, "agent_run_cancelled").filter(s => s.status === "failed").length, 3);
});

test("section indexing shows document position and verified groups in a single timeline entry", () => {
  let steps = updateRunProgress([], 45, {
    stage: "context_package", step: "indexing_source_sections", message: "Indexed 3 of 10 sections in Rules.pdf",
    documents_completed: 36, documents_total: 100, chunks_completed: 3, chunks_total: 10,
  });
  assert.deepEqual(steps[0].progress, { completed: 3, total: 10, label: "Document 37 of 100", unit: "Source sections indexed" });
  steps = updateRunProgress(steps, 46, { stage: "context_package", step: "indexing_source_documents", message: "Indexed 100 pages in Rules.pdf", documents_completed: 37, documents_total: 100 });
  assert.equal(steps.length, 1);
  assert.equal(steps[0].progress.label, "37 of 100 documents indexed");
  assert.equal(steps[0].progress.total, 100);
  steps = updateRunProgress(steps, 47, { stage: "context_package", step: "indexing_source_sections", message: "Indexed 1 of 4 sections in Decisions.pdf", documents_completed: 37, documents_total: 100, chunks_completed: 1, chunks_total: 4 });
  assert.equal(steps.length, 1);
  assert.equal(steps[0].progress.label, "Document 38 of 100");
  assert.equal(steps[0].progress.total, 4);
});

test("source verification failures retain an actionable cause in current and historical event formats", () => {
  assert.match(sourceEvidenceFailure({error_code: "source_evidence_invalid_quote", current_message: "AI provider is temporarily unavailable."}), /quoted passage.*Retry verification/);
  const incomplete = sourceEvidenceFailure({error_code: "source_evidence_incomplete", message: "2 selected sources are unavailable."});
  assert.match(incomplete, /2 selected sources are unavailable.*Inputs.*retry/);
  const detail = "All documents are indexed. Resume with a larger review budget.";
  assert.equal(sourceEvidenceFailure({error_code: "source_evidence_too_dense", message: detail}), detail);
  assert.match(sourceEvidenceFailure({error_code: "source_evidence_too_dense"}), /increase the limit/);
  assert.equal(sourceEvidenceFailure({error_code: "provider_timeout"}), null);
});
