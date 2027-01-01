import assert from "node:assert/strict";
import test from "node:test";
import { runProgressEvents, runTerminalStatus, updateRunProgress } from "../../src/Components/System/Lifecycle/Shared/state/runProgress.js";

test("a terminal failure stops the active step without duplicating the error in history", () => {
  const queued = updateRunProgress([], 1, { message: "Queued" }, "agent_run_queued");
  const working = updateRunProgress(queued, 2, { message: "Checking fixture counts" });
  const stopped = updateRunProgress(working, 3, { message: "The AI response could not be validated." }, "workflow_failed");
  assert.equal(runTerminalStatus("workflow_failed"), "failed");
  assert.deepEqual(stopped.map(({ message, status }) => [message, status]), [
    ["Queued", "done"], ["Checking fixture counts", "failed"],
  ]);
});

test("the live view subscribes to recovery, Stop and business decision events", () => {
  for (const event of ["agent_run_recovered", "build_resumed", "build_retry_scheduled", "agent_run_cancellation_requested"]) {
    assert.ok(runProgressEvents.includes(event));
    assert.equal(runTerminalStatus(event), null);
  }
  assert.ok(runProgressEvents.includes("build_decision_required"));
  assert.equal(runTerminalStatus("build_decision_required"), "waiting");
});

test("a scheduled retry keeps running, but worker outcomes end progress even without a message", () => {
  const steps = updateRunProgress([], 1, { message: "Restoring the run" }, "stage_retry_scheduled");
  assert.equal(runTerminalStatus("stage_retry_scheduled"), null);
  assert.equal(steps[0].status, "current");
  for (const [event, outcome, status] of [
    ["agent_run_waiting", "waiting", "done"],
    ["agent_run_completed", "completed", "done"],
    ["agent_run_cancelled", "cancelled", "failed"],
    ["workflow_failed", "failed", "failed"],
  ]) {
    assert.equal(runTerminalStatus(event), outcome);
    assert.equal(updateRunProgress(steps, 2, {}, event)[0].status, status);
  }
});
