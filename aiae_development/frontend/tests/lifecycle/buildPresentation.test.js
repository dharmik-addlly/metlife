import test from "node:test";
import assert from "node:assert/strict";
import { acceptanceRepairHistory, buildActivity, buildPauseDetail, buildPauseEvidence, buildRunStatus, buildTaskPercent, buildTaskProgress, buildTaskTimings, liveBuildOutput, logSeverity, pausedBuildTasks, pausedTaskStage, reviewForCheck, taskPresentation, taskStageDurations, technicalBuildReason } from "../../src/Components/System/Lifecycle/Build/buildPresentation.js";

test("only this run's current attempt identifies the paused stage, with a public reason", () => {
  const run = { id: "new", message: "private repair details", error_code: "provider_unavailable" };
  const task = { logs: [
    { step: "coding", run_id: "old" },
    { step: "repair", run_id: "new", earlier_attempt: true },
    { step: "task_needs_repair", run_id: "new" },
  ] };
  assert.equal(pausedTaskStage(run, task), undefined);
  assert.match(technicalBuildReason(run), /could not reach/);
  assert.doesNotMatch(technicalBuildReason({ ...run, error_code: "other" }), /private/);
});

test("measure each repair separately and exclude interrupted waiting time", () => {
  const logs = ["repair", "ProjectRepair", "checks", "repair", "checks", "review"]
    .map((step, i) => ({ step, at: new Date(i * 1000).toISOString(), run_id: "run" }));
  logs[5].earlier_attempt = true;
  const elapsed = taskStageDurations(logs);
  assert.equal(elapsed.get(logs[0]), 2000);
  assert.equal(elapsed.get(logs[3]), 1000);
  assert.equal(elapsed.has(logs[4]), false);
});

test("the pause selects only current evidence and includes interrupted tasks", () => {
  const run = { id: "new" };
  const tasks = [
    { task_id: "TASK-001", status: "stopped", logs: [{ run_id: "old", artifact_id: "stale" }] },
    { task_id: "TASK-002", status: "needs_attention", logs: [
      { run_id: run.id, sequence: 3, artifact_id: "first" },
      { run_id: run.id, sequence: 8, earlier_attempt: true, artifact_id: "prior" },
    ] },
    { task_id: "TASK-003", status: "stopped", logs: [{ run_id: run.id, sequence: 7, artifact_id: "latest" }] },
  ];
  const blocked = pausedBuildTasks(run, tasks);
  assert.deepEqual(blocked.map(({ task_id }) => task_id), ["TASK-002", "TASK-003"]);
  assert.deepEqual(buildPauseEvidence(run, blocked), { taskId: "TASK-003", artifactId: "latest", sequence: 7 });
});

test("build pause details use the current developer check and matching code review", () => {
  const check = { project_sha256: "source", attempt: 1, purpose: "baseline",
    runtime_id: "server", tests_run: 4, exit_code: 0, failures: 0, errors: 0,
    skipped: 0, timed_out: false };
  const value = { status: "checks_failed", task_execution: { task_id: "TASK-001" },
    checks: [check], reviews: [{ ...check, assessment: { verdict: "needs_attention", summary: "Missing record isolation." } }] };
  assert.match(buildPauseDetail(value, "TASK-001"), /Developer checks passed.*Missing record isolation/);
  assert.equal(buildPauseDetail(value, "TASK-002"), null);
  assert.equal(buildPauseDetail({ ...value, status: "checks_passed" }), null);
  const failed = { ...check, attempt: 2, failures: 1, failed_test_names: ["test_isolation"] };
  const diagnosis = { explanation: "A second user can edit the original record." };
  const detail = buildPauseDetail({ ...value, checks: [check, failed, { ...check, purpose: "negative_control" }], diagnoses: [diagnosis] });
  assert.match(detail, /test_isolation.*second user/);
  assert.doesNotMatch(detail, /Missing record isolation/);
});

test("task timings retain measured work and pair delivery with its own run", () => {
  const evidence = { stage_timings_ms: { coding: 1500, coding_tools: 2000, checks: 12000, review: 3000 } };
  const logs = [
    { run_id: "first", sequence: 1, step: "task_delivery", at: "2026-12-25T10:00:00Z" },
    { run_id: "next", sequence: 2, step: "task_completed", at: "2026-12-25T10:05:00Z" },
  ];
  const stages = [["Code generation", 3500], ["Checks", 12000], ["Review", 3000]];
  assert.deepEqual(buildTaskTimings(evidence, logs), stages);
  logs[0].run_id = "next";
  assert.deepEqual(buildTaskTimings(evidence, logs), [...stages, ["Delivery", 300000]]);
});

test("elapsed time includes recovery and setup without adding overlapping timers", () => {
  const evidence = { stage_timings_ms: {
    readiness: 56, image: 211, verification: 1230, coding: 10797, coding_tools: 13169,
    recovery: 60505, checks: 348613, diagnosis: 34942, verification_revision: 101876, review: 188396,
  } };
  const logs = [
    ["task_implementation", "19:48:25.736"],
    ["task_delivery", "20:01:06.187"],
    ["task_completed", "20:01:21.869"],
  ].map(([step, time], sequence) => ({
    step, sequence, run_id: "run", at: `2026-12-25T${time}+05:30`,
  }));
  const rows = new Map(buildTaskTimings(evidence, logs));
  assert.equal(rows.get("Elapsed"), 776133);
  assert.equal(rows.get("Setup"), 1497);
  assert.equal(rows.get("Recovery"), 60505);
  assert.equal(rows.get("Delivery"), 15682);
  logs[0].earlier_attempt = true;
  assert.equal(new Map(buildTaskTimings(evidence, logs)).has("Elapsed"), false);
});

test("task timings include an automatic retry and stop at the previous completion", () => {
  const logs = [
    ["task_implementation", 0], ["task_completed", 1000],
    ["task_implementation", 2000], ["coding", 2200], ["checks", 67200],
    ["diagnosis", 81200], ["completed", 97200], ["task_retry", 98000],
    ["task_implementation", 98000], ["repair", 98200], ["checks", 106200],
    ["review", 140200], ["sensitivity", 183200], ["completed", 208200],
    ["task_delivery", 208200], ["task_completed", 224200],
  ].map(([step, at], sequence) => ({
    step, sequence, run_id: "run", at: new Date(at).toISOString(),
  }));
  const evidence = { stage_timings_ms: { checks: 34000, repair: 8000, review: 43000, sensitivity: 25000 } };
  const rows = new Map(buildTaskTimings(evidence, logs));
  assert.equal(rows.get("Elapsed"), 222200);
  assert.equal(rows.get("Code generation"), 65000);
  assert.equal(rows.get("Checks"), 48000);
  assert.equal(rows.get("Diagnosis"), 16000);
  assert.equal(rows.get("Review"), 68000);
  assert.equal(rows.get("Delivery"), 16000);
});

test("fixture repair history connects each correction to its matching native rerun", () => {
  const value = {
    task_execution: { task_id: "TASK-007" },
    verification_revisions: [
      { task_id: "TASK-006", revised_sha256: "older", explanation: "Previous task" },
      { task_id: "TASK-007", revised_sha256: "corrected", explanation: "Correct consent fixture" },
      { task_id: "TASK-007", revised_sha256: "waiting", explanation: "Track the same outbox record" },
    ],
    checks: [
      { purpose: "baseline", verification_sha256: "old", attempt: 1 },
      { purpose: "baseline", verification_sha256: "corrected", attempt: 2, exit_code: 1, timed_out: false, runtime_id: "react-fastapi", acceptance_boundary: "isolated_http", tests_run: 1, failures: 1, errors: 0, skipped: 0, failed_test_names: ["test_quiet_hours_0800_release"] },
      { purpose: "negative_control", verification_sha256: "waiting", attempt: 3 },
    ],
  };
  const [checked, waiting] = acceptanceRepairHistory(value);
  assert.equal(checked.revision.explanation, "Correct consent fixture");
  assert.equal(checked.check.attempt, 2);
  assert.equal(checked.outcome, "Failed");
  assert.deepEqual(checked.check.failed_test_names, ["test_quiet_hours_0800_release"]);
  assert.equal(waiting.outcome, "No rerun recorded");
});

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

test("a passing native check and a blocked code review stay visible together", () => {
  const task = { status: "in_progress", logs: [
    { step: "checks", message: "Running application and acceptance tests in an isolated container" },
    { step: "review", message: "Reviewing application behaviour and code" },
  ] };
  assert.equal(taskPresentation(task).checks.label, "Passed");
  assert.equal(taskPresentation(task).review.label, "Code review in progress");
  task.logs.push({ step: "code_review_changes", message: "Tests passed. Code review requested changes." });
  assert.equal(taskPresentation(task).checks.label, "Passed");
  assert.equal(taskPresentation(task).review.label, "Code review requested changes");
  assert.equal(taskPresentation({ ...task, status: "needs_attention" }).checks.label, "Passed");
  task.logs.push({ step: "repair", message: "Repairing application: attempt 1" });
  assert.equal(taskPresentation(task).checks.label, "Repairing");
  assert.equal(taskPresentation(task).review.label, "Code review requested changes");
  task.logs.push({ step: "checks", message: "Running application and acceptance tests in an isolated container" });
  task.logs.push({ step: "review", message: "Reviewing application behaviour and code" });
  assert.equal(taskPresentation(task).review.label, "Code review in progress");
  task.logs.push({ step: "code_review_passed", message: "Code review passed" });
  assert.equal(taskPresentation(task).review.label, "Code review passed");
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

test("an unassigned revision stays open without hiding existing blockers", () => {
  const run = { status: "completed", current_step: "no_applicable_revision" };
  assert.equal(buildRunStatus(run, { status: "checks_passed" }, null, false, true).label, "Revision needs clarification");
  assert.equal(buildRunStatus(run, { status: "checks_failed" }, null, false, true).label, "Build checks failed");
  assert.equal(buildRunStatus(run, null, null, true, true).label, "Delivery blocked");
  assert.equal(buildRunStatus({ status: "completed" }, null, null, false, true).label, "Build complete");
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

test("live model output belongs to code generation", () => {
  const logs = [{ run_id: "current", step: "coding_output" }];
  assert.equal(pausedTaskStage({ id: "current" }, { logs }), "Code generation");
});

test("only current streamed coding output newer than the snapshot is shown", () => {
  const run = { status: "running", event_sequence: 5 };
  const output = { sequence: 6, stage: "build", step: "coding_output", status: "current",
    taskId: "TASK-001", message: "Writing frontend changes · 120 characters received" };
  assert.equal(liveBuildOutput(run, [output]), "TASK-001 · " + output.message);
  assert.equal(liveBuildOutput(run, [{ ...output, sequence: 4 }]), null);
  assert.equal(liveBuildOutput(run, [output, { step: "checks", sequence: 7 }]), null);
  assert.equal(liveBuildOutput({ ...run, status: "cancelled" }, [output]), null);
});
