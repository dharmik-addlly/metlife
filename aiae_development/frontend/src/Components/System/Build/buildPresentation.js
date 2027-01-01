export const isTechnicalBuildPause = (run) => run?.status === "failed" && (
  run.technical_pause ?? (run.error_code === "build_checks_failed")
);

// Only show public reasons. Older run messages may contain private repair instructions.
export function technicalBuildReason(run) {
  switch (run.error_code) {
    case "build_checks_failed": return "The build checks or code review did not pass.";
    case "provider_invalid_response": return "The generated output failed validation.";
    case "provider_output_truncated": return "The AI service returned an incomplete response.";
    case "provider_invalid_request": return "The AI service rejected the build request.";
    case "provider_timeout": return "The AI service did not respond in time.";
    case "provider_unavailable": return "The build could not reach the AI service.";
    case "provider_rate_limit": return "The AI service reached its request limit.";
    case "provider_quota": return "The AI service quota was exhausted.";
    case "provider_authentication":
    case "provider_disabled":
    case "provider_not_configured": return "The workspace needs access to the AI service.";
    default: return "A technical issue paused the build.";
  }
}

export function duration(milliseconds) {
  if (!Number.isFinite(milliseconds)) return "Not recorded";
  const seconds = Math.round(milliseconds / 1000);
  return seconds < 60 ? `${seconds}s` : `${Math.floor(seconds / 60)}m ${seconds % 60}s`;
}

const stages = [
  ["Setup", ["readiness", "environment", "image", "verification"]],
  ["Code generation", ["coding", "coding_tools", "coding_output", "generating"]],
  ["Recovery", ["recovery"]],
  ["Checks", ["checks"]],
  ["Diagnosis", ["diagnosis"]],
  ["Repairs", ["repair", "verification_revision", "verification_repair"]],
  ["Review", ["review", "sensitivity", "verification_review"]],
];

const stageLabels = new Map(stages.flatMap(([label, keys]) => keys.map((key) => [key, label])));

export function pausedTaskStage(run, task) {
  const latest = task.logs.findLast((event) => event.run_id === run.id && !event.earlier_attempt &&
    stageLabels.has(event.step));
  return stageLabels.get(latest?.step);
}

export function pausedBuildTasks(run, tasks) {
  return tasks.filter((task) => ["needs_attention", "stopped"].includes(task.status) &&
    task.logs.some((event) => event.run_id === run.id && !event.earlier_attempt));
}

export function buildPauseEvidence(run, tasks) {
  const saved = tasks.flatMap((task) => task.logs
    .filter((event) => event.run_id === run.id && !event.earlier_attempt && event.artifact_id)
    .map((event) => ({ taskId: task.task_id, artifactId: event.artifact_id, sequence: event.sequence })));
  return saved.sort((a, b) => b.sequence - a.sequence)[0];
}

export function buildPauseDetail(value, taskId) {
  if (value?.status !== "checks_failed" ||
    (taskId && value.task_execution?.task_id && value.task_execution.task_id !== taskId)) return null;
  const check = latestBaseline(value.checks ?? []);
  const review = reviewForCheck(value.reviews, check)?.assessment;
  const diagnosis = value.diagnoses?.at(-1);
  if (review?.verdict === "needs_attention" && checkOutcome(check).status === "passed") {
    return `Developer checks passed. Code review requested changes. ${review.summary ?? ""}`.trim();
  }
  const failed = check?.failed_test_names ?? [];
  const result = check?.timed_out ? "Developer checks timed out." :
    failed.length ? `Failed tests · ${failed.slice(0, 3).join(", ")}${failed.length > 3 ? ` and ${failed.length - 3} more` : ""}.` :
    check?.errors > 0 ? `Developer checks reported ${check.errors} ${check.errors === 1 ? "error" : "errors"}.` :
    check?.failures > 0 ? `Developer checks reported ${check.failures} ${check.failures === 1 ? "failure" : "failures"}.` : "";
  return [result, diagnosis?.explanation].filter(Boolean).join(" ") || null;
}

export function buildTaskTimings({ stage_timings_ms: timings = {} }, logs = []) {
  let elapsed, deliveryTime;
  const completed = logs.findLast(event => event.step === "task_completed");
  if (completed) {
    const run = logs.filter(event => event.run_id === completed.run_id &&
      event.earlier_attempt === completed.earlier_attempt && event.sequence <= completed.sequence);
    const activity = run.slice(run.findLastIndex(event =>
      event.step === "task_completed" && event.sequence < completed.sequence) + 1);
    const start = activity.find(event => event.step === "task_implementation");
    const delivery = activity.findLast(event => event.step === "task_delivery");
    const endTime = Date.parse(completed.at);
    if (delivery) deliveryTime = endTime - Date.parse(delivery.at);
    if (start) elapsed = endTime - Date.parse(start.at);
    // A retry saves a new artifact. Its timers cover only the latest attempt.
    // Use the same activity intervals shown in the timeline for the full task.
    if (start && activity.some(event => event.step === "task_retry")) {
      const measured = {};
      for (const [event, ms] of taskStageDurations(activity.slice(activity.indexOf(start)))) {
        measured[event.step] = (measured[event.step] ?? 0) + ms;
      }
      if (Object.keys(measured).length) timings = measured;
    }
  }
  const totals = stages.map(([label, keys]) => [
    label, keys.reduce((total, key) => total + (timings[key] ?? 0), 0),
  ]);
  return [["Elapsed", elapsed], ...totals, ["Delivery", deliveryTime]]
    .filter(([, ms]) => ms > 0);
}

const measuredSteps = new Set([
  ...stageLabels.keys(), "task_delivery", "completed", "task_completed",
]);

export function taskStageDurations(logs) {
  const durations = new Map();
  let start;
  for (const event of logs) {
    if (!measuredSteps.has(event.step)) continue;
    if (start && start.run_id === event.run_id && start.earlier_attempt === event.earlier_attempt) {
      if (start.step === event.step && event.step !== "repair") continue;
      const elapsed = Date.parse(event.at) - Date.parse(start.at);
      if (elapsed > 0) durations.set(start, elapsed);
    }
    start = event.step === "completed" || event.step === "task_completed" ? undefined : event;
  }
  return durations;
}

/** Reuse the layout stream while the task activity snapshot catches up. */
export function liveBuildOutput(run, steps) {
  const latest = steps.at(-1);
  if (run?.status !== "running" || run.cancel_requested_at ||
      latest?.stage !== "build" || latest.step !== "coding_output" ||
      latest.status !== "current" || latest.sequence < (run.event_sequence ?? 0)) return null;
  return latest.taskId ? `${latest.taskId} · ${latest.message}` : latest.message;
}

export function buildTaskProgress(tasks) {
  const selected = tasks.filter((task) => task.revision_selected === true);
  const measured = selected.length ? selected : tasks;
  const completed = measured.filter((task) => task.status === "completed").length;
  const implemented = tasks.filter((task) => task.implementation_completed || task.last_merged_artifact_id || task.status === "completed").length;
  return { implemented, completed, total: measured.length, revision: selected.length > 0,
    percent: measured.length ? Math.round(completed / measured.length * 100) : 0 };
}

export function buildTaskPercent(tasks) {
  return tasks ? buildTaskProgress(tasks).percent : null;
}

export function buildRunStatus(run, candidate, blockedTask, deliveryBlocked, allComplete, deliveryPending = false) {
  if (run?.status === "running" && run.cancel_requested_at) return { label: "Stopping build…", status: "running" };
  if (run?.status === "queued") {
    return { label: run.current_step === "build_retry_scheduled" ? "Retry scheduled" : "Build queued", status: "running" };
  }
  if (run?.status === "running") return { label: "Build in progress", status: "running" };
  if (run?.status === "waiting_human" && run.error_code === "build_decision_required") {
    return { label: "Waiting for an answer", status: "blocked" };
  }
  if (isTechnicalBuildPause(run)) return { label: "Build paused", status: "blocked", tone: "warning" };
  if (run?.status === "cancelled") return { label: "Build stopped", status: "blocked" };
  if (deliveryPending) return { label: "Delivery pending", status: "blocked", tone: "warning" };
  if (deliveryBlocked) return { label: "Delivery blocked", status: "blocked", tone: "warning" };
  if (candidate?.status === "checks_failed") return { label: "Build checks failed", status: "failed" };
  if (blockedTask || run?.status === "failed") return { label: "Build stopped", status: "blocked", tone: "warning" };
  if (run?.status === "completed" && run.current_step === "no_applicable_revision") {
    return { label: "Revision needs clarification", status: "blocked", tone: "warning" };
  }
  return allComplete ? { label: "Build complete", status: "completed" } : { label: "Build not started", status: "not-started" };
}

export function taskPresentation(task, result) {
  const logs = task.logs.filter((log) => task.status === "completed" || !log.earlier_attempt);
  const messages = logs.map((log) => log.message);
  const last = messages.at(-1) ?? "";
  const deliveryBlocked = task.status === "needs_attention" && /passed checks but its PR did not merge/.test(last);
  const deliveryPending = deliveryBlocked && last.includes("Delivery pending.");
  const merged = task.status === "completed" && (result?.status === "merged" || Boolean(task.last_merged_artifact_id && task.last_merged_artifact_id === task.artifact_id) || messages.some((message) => /tested and merged into development/.test(message)));
  const gitFree = task.status === "completed" && (result?.status === "not_requested" || messages.some((message) => /Git delivery not requested/.test(message)));
  const lastPass = logs.findLastIndex(({ step, message }) =>
    ["review", "code_review_changes", "code_review_passed", "sensitivity"].includes(step) ||
    /Build checks passed|passed checks but its PR did not merge|^Reviewing application behaviour and code/.test(message));
  const reviewIndex = logs.findLastIndex(({ step, message }) =>
    ["review", "code_review_changes", "code_review_passed"].includes(step) ||
    /^Updating the application to address code review findings$/.test(message));
  const reviewActivity = logs[reviewIndex];
  const lastCheck = messages.findLastIndex((message) => /Running application and acceptance tests/i.test(message));
  const lastRepair = logs.findLastIndex(({ step, message }) =>
    ["diagnosis", "repair", "verification_revision", "task_retry"].includes(step) ||
    /^(?:Identifying the source, test or environment failure|Repairing application|Applying a targeted repair|Updating the application to address code review findings|Applying the saved failure diagnosis)/i.test(message));
  const lastInvalidating = Math.max(lastRepair, messages.findLastIndex((message) => /^TASK-\d+:|Generating application files|Updating application files|Running application and acceptance tests|checks failed|Build stopped/i.test(message)));
  const reviewChanges = reviewActivity?.step === "code_review_changes" || reviewActivity?.step === "recovery";
  const review = task.status === "completed" || !reviewActivity ? null
    : reviewChanges ? { label: "Code review requested changes", status: "needs-attention", tone: "warning" }
      : reviewIndex < lastInvalidating ? null
        : reviewActivity.step === "code_review_passed" ? { label: "Code review passed", status: "passed" }
          : { label: "Code review in progress", status: "running" };
  const passed = task.status === "completed" || deliveryBlocked ||
    (task.status === "in_progress" || task.status === "needs_attention" && reviewChanges) &&
    lastPass >= 0 && lastPass > lastInvalidating;
  const checking = task.status === "in_progress" && /Running application and acceptance tests/i.test(messages[lastInvalidating] ?? "");
  const repairing = task.status === "in_progress" && lastRepair >= 0 && lastRepair === lastInvalidating &&
    (lastCheck >= 0 || logs.some(({ step }) => step === "task_retry"));
  const delivering = task.status === "in_progress" &&
    messages.findLastIndex((message) => /Checking delivery to the development repository/.test(message)) > lastInvalidating;
  const outsideRevision = task.revision_selected === false && task.status === "completed";
  const checks = outsideRevision ? { label: "Previously passed", status: "passed", tone: "neutral" }
    : passed ? { label: "Passed", status: "passed" }
    : checking ? { label: "Running", status: "running" }
    : repairing ? { label: "Repairing", status: "running" }
    : ["not_started", "pending", "in_progress", "waiting_for_answer"].includes(task.status) ? { label: "Not run", status: "not-started", tone: "neutral" }
        : { label: "Needs review", status: "needs-attention", tone: "warning" };
  const delivery = outsideRevision && task.last_merged_artifact_id ? { label: "Previously merged", status: "completed", tone: "neutral" }
    : merged ? { label: "Merged", status: "completed" }
    : gitFree ? { label: "Not required", status: "not-started", tone: "neutral" }
      : deliveryBlocked ? { label: deliveryPending ? "Pending" : "Blocked", status: "blocked", tone: "warning" }
        : delivering ? { label: "In progress", status: "running", tone: "info" }
          : task.status !== "completed" && task.last_merged_artifact_id ? { label: "Previously merged", status: "completed", tone: "neutral" }
            : { label: task.status === "completed" ? "Not recorded" : "Waiting", status: "not-started", tone: "neutral" };
  return { checks, review, delivery, deliveryBlocked, deliveryPending };
}

export function buildActivity(tasks, logs) {
  const entries = [
    ...logs.map((log) => ({ ...log, taskId: null })),
    ...tasks.flatMap((task) => task.logs.map((log) => ({ ...log, taskId: task.task_id }))),
  ];
  const unique = new Map();
  for (const entry of entries) {
    const key = `${entry.run_id ?? entry.at}:${entry.sequence}:${entry.message}`;
    const previous = unique.get(key);
    if (!previous || entry.taskId) unique.set(key, entry);
  }
  return [...unique.values()].sort((left, right) => new Date(left.at) - new Date(right.at) || left.sequence - right.sequence);
}

/** Severity is presentation only; never infer a check verdict from log wording. */
export function logSeverity(message, { expectedFailure = false, earlierAttempt = false, severity = null } = {}) {
  if (earlierAttempt) return "neutral";
  if (severity && ["error", "warning", "success", "neutral", "info"].includes(severity)) {
    return severity === "info" ? "neutral" : severity;
  }
  const text = String(message ?? "").replace(new RegExp(`${String.fromCharCode(27)}\\[[0-9;]*m`, "g"), "").trim();
  if (/^Identifying the source, test or environment failure\b|^Checking that acceptance tests detect\b|^Retrying the saved application after a failed check\b|^Applying a targeted repair from failed checks\b|^Applying the saved failure diagnosis(?: before checking again)?$|^Previously failed cases run first\b|^Rechecking whether the failed test\b|^Retaining the failure evidence\b|^Keeping the original test and rechecking the failure\b/i.test(text) || /^AIAE_NATIVE_REPORT=/.test(text)) return "neutral";
  if (/hit a temporary error\. Rerunning checks\b/i.test(text)) return "warning";
  if (expectedFailure && /\b(?:failed|failures?|AssertionError)\b/i.test(text) && !/\b(?:TimeoutError|ConnectionError|ImportError|ModuleNotFoundError|RuntimeError)\b/.test(text)) return "neutral";
  const meaningful = text.replace(/\b(?:0|no)\s+(?:errors?|failures?|failed|warnings?)\b/gi, "");
  if (/\b(?:unavailable|failed|failure|errors?|exceptions?|traceback|[A-Za-z]+Error|[A-Za-z]+Exception)\b|could not|unable to/i.test(meaningful)) return "error";
  if (/\b(?:blocked|warnings?|needs attention|changes requested|stopped|cancelled|canceled)\b|did not merge/i.test(meaningful)) return "warning";
  if (/\b(?:passed|succeeded|success|successful|completed|merged|resumed from the saved merge|Git delivery not requested)\b/i.test(meaningful)) return "success";
  return "neutral";
}

export function buildPageHref(search) {
  const query = new URLSearchParams(search);
  query.delete("buildTab");
  return query.size ? `build/tasks?${query}` : "build/tasks";
}

export function checkOutcome(check) {
  if (check.purpose === "negative_control") return { label: "Negative control", status: "not-started", tone: "neutral" };
  if (check.purpose !== "baseline") return { label: "Not recorded", status: "not-started", tone: "neutral" };
  if (!Number.isInteger(check.exit_code) || typeof check.timed_out !== "boolean" || typeof check.runtime_id !== "string" || [check.tests_run, check.failures, check.errors, check.skipped].some((value) => !Number.isInteger(value) || value < 0)) return { label: "Needs review", status: "blocked", tone: "warning" };
  if (check.timed_out) return { label: "Timed out", status: "failed", tone: "danger" };
  if (check.exit_code !== 0 || check.failures > 0 || check.errors > 0) return { label: "Failed", status: "failed", tone: "danger" };
  if (check.skipped > 0) return { label: "Incomplete", status: "blocked", tone: "warning" };
  if (check.tests_run === 0) return { label: "Not executed", status: "not-started", tone: "neutral" };
  if (!(check.tests_run > 0) || check.failures !== 0 || check.errors !== 0 || check.skipped !== 0 || ["python-browser", "react-fastapi"].includes(check.runtime_id) && check.acceptance_boundary !== "isolated_http") return { label: "Needs review", status: "blocked", tone: "warning" };
  return { label: "Passed", status: "passed", tone: "success" };
}

export function latestBaseline(checks) {
  return checks.findLast((check) => check.purpose === "baseline") ?? null;
}

export function acceptanceRepairHistory(value) {
  const taskId = value?.task_execution?.task_id;
  return (value?.verification_revisions ?? [])
    .filter((revision) => !taskId || revision.task_id === taskId)
    .map((revision) => {
      const check = (value.checks ?? []).findLast((item) =>
        item.purpose === "baseline" && item.verification_sha256 === revision.revised_sha256);
      return { revision, check, outcome: check ? checkOutcome(check).label : "No rerun recorded" };
    });
}

export function reviewForCheck(reviews, check) {
  if (!check?.project_sha256 || !Number.isInteger(check.attempt)) return null;
  return reviews?.findLast((review) =>
    review.project_sha256 === check.project_sha256 && review.attempt === check.attempt
  ) ?? null;
}
