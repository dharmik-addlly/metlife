import test from "node:test";
import assert from "node:assert/strict";
import { buildTaskPercent, taskPresentation } from "../src/Components/System/Build/buildPresentation.js";

test("task progress counts completed work, not running, waiting or blocked work", () => {
  const tasks = ["completed", "in_progress", "not_started", "needs_attention"].map((status) => ({ status }));
  assert.equal(buildTaskPercent(tasks), 25);
  assert.equal(buildTaskPercent([]), 0);
});

test("a retried task shows checks running only after it starts testing", () => {
  const task = { status: "in_progress", logs: [
    { message: "Build checks passed" },
    { message: "TASK-001: Rebuild the intake" },
    { message: "Preparing independent acceptance tests" },
  ] };
  assert.equal(taskPresentation(task).checks.label, "Not run");
  task.logs.push({ message: "Running application and acceptance tests in an isolated container" });
  assert.equal(taskPresentation(task).checks.label, "Running");
  task.logs.push({ message: "Build checks passed" });
  assert.equal(taskPresentation(task).checks.label, "Passed");
  assert.equal(taskPresentation(task).delivery.label, "Waiting");
  task.logs.push({ message: "Checking delivery to the development repository" });
  assert.equal(taskPresentation(task).delivery.label, "In progress");
  assert.equal(taskPresentation({ ...task, status: "completed" }, { status: "merged" }).delivery.label, "Merged");
});

test("a delivery failure does not turn passed checks into failed checks", () => {
  const task = { status: "needs_attention", logs: [
    { message: "TASK-001 passed checks but its PR did not merge" },
  ] };
  const result = taskPresentation(task);
  assert.equal(result.checks.label, "Passed");
  assert.equal(result.delivery.label, "Blocked");
});
