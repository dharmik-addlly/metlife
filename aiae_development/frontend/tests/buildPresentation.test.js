import test from "node:test";
import assert from "node:assert/strict";
import { buildActivity, buildRunStatus, buildTaskPercent, buildTaskProgress, logSeverity, reviewForCheck, taskPresentation } from "../src/Components/System/Build/buildPresentation.js";

test("the check drawer shows the last review for the displayed source and native attempt", () => {
  const check = { project_sha256: "source-two", attempt: 1 };
  const open = { ...check, assessment: { verdict: "needs_attention" } };
  const reviews = [
    { ...check, assessment: { verdict: "ready" } }, open,
    { ...check, attempt: 2 }, { ...check, project_sha256: "source-one" },
  ];
  assert.equal(reviewForCheck(reviews, check), open);
  assert.equal(reviewForCheck(reviews, { project_sha256: "unreviewed", attempt: 3 }), null);
  assert.equal(reviewForCheck(reviews, null), null);
});

test("task progress counts completed work, not running, waiting or blocked work", () => {
  const tasks = ["completed", "in_progress", "not_started", "needs_attention"].map((status) => ({ status }));
  assert.equal(buildTaskPercent(tasks), 25);
  assert.equal(buildTaskPercent([]), 0);
});

test("reopened tasks keep implementation credit and require current revision evidence", () => {
  const selected = { status: "pending", last_merged_artifact_id: "original", revision_selected: true };
  const jobs = [selected, { ...selected, status: "completed" },
    { status: "completed", revision_selected: false, implementation_completed: true }];
  assert.deepEqual(buildTaskProgress(jobs), {
    implemented: 3, completed: 1, total: 2, revision: true, percent: 50,
  });
  assert.equal(buildTaskPercent(jobs), 50);
  assert.equal(taskPresentation({ ...selected, logs: [] }).checks.label, "Not run");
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

test("a GitHub timeout shows delivery pending and preserves passed checks", () => {
  const task = { status: "needs_attention", logs: [
    { message: "TASK-006 passed checks but its PR did not merge. Delivery pending." },
  ] };
  const result = taskPresentation(task);
  assert.equal(result.checks.label, "Passed");
  assert.equal(result.delivery.label, "Pending");
  assert.equal(buildRunStatus({ status: "failed" }, null, task, result.deliveryBlocked, false, result.deliveryPending).label, "Delivery pending");
});

test("automatic repair keeps a prior check visible while the new source is being prepared", () => {
  const task = { status: "in_progress", logs: [
    { step: "checks", message: "Running application and acceptance tests in an isolated container" },
    { step: "diagnosis", message: "Identifying the source, test or environment failure" },
    { step: "repair", message: "Repairing application: attempt 1" },
  ] };
  assert.equal(taskPresentation(task).checks.label, "Repairing");
  task.logs.push({ step: "checks", message: "Running application and acceptance tests in an isolated container" });
  assert.equal(taskPresentation(task).checks.label, "Running");
  task.logs.push({ step: "review", message: "Reviewing application behaviour and code" });
  assert.equal(taskPresentation(task).checks.label, "Passed");
  task.logs.push({ step: "repair", message: "Repairing application: attempt 2" });
  assert.equal(taskPresentation(task).checks.label, "Repairing");
});

test("a queued retry, a blocked build and a failed check have distinct statuses", () => {
  assert.equal(buildRunStatus({ status: "queued" }).label, "Build queued");
  assert.equal(buildRunStatus({ status: "queued", current_step: "build_retry_scheduled" }).label, "Retry scheduled");
  assert.equal(buildRunStatus({ status: "running", current_step: "build_retry_scheduled" }).label, "Build in progress");
  assert.equal(buildRunStatus({ status: "failed" }).label, "Build stopped");
  assert.equal(buildRunStatus(null, { status: "checks_failed" }).label, "Build checks failed");
  assert.equal(buildRunStatus(null, null, true, true).label, "Delivery blocked");
  assert.equal(buildRunStatus({ status: "waiting_human", error_code: "build_decision_required" }).label, "Waiting for an answer");
});


test("earlier attempts retain audit events without an active error or passing the new checks", () => {
  const old = { at: "2026-12-13T08:20:00Z", sequence: 1, message: "The AI output could not be validated.", run_id: "previous", earlier_attempt: true };
  const current = { ...old, run_id: "current", earlier_attempt: false };
  const task = { task_id: "TASK-001", status: "in_progress", logs: [old, { ...old, message: "Build checks passed" }] };
  assert.equal(logSeverity(old.message, { earlierAttempt: old.earlier_attempt }), "neutral");
  assert.equal(logSeverity(current.message, { earlierAttempt: current.earlier_attempt }), "error");
  assert.equal(taskPresentation(task).checks.label, "Not run");
  assert.equal(buildActivity([task], [current]).length, 3);
});

test("rechecking a task keeps its earlier delivery distinct from its new checks", () => {
  const task = { status: "in_progress", artifact_id: "new", last_merged_artifact_id: "earlier", logs: [] };
  assert.equal(taskPresentation(task).checks.label, "Not run");
  assert.equal(taskPresentation(task).delivery.label, "Previously merged");
  assert.equal(taskPresentation({ ...task, status: "completed", artifact_id: "earlier" }).delivery.label, "Merged");
});
