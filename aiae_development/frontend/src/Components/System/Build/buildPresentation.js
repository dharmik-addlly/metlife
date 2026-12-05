/** Present saved build evidence without treating an artifact as a passing check. */
export function buildTaskPercent(tasks) {
  if (!tasks) return null;
  return tasks.length ? Math.round(tasks.filter((task) => task.status === "completed").length / tasks.length * 100) : 0;
}

export function taskPresentation(task, result) {
  const messages = task.logs.map((log) => log.message);
  const last = messages.at(-1) ?? "";
  const deliveryBlocked = task.status === "needs_attention" && /passed checks but its PR did not merge/.test(last);
  const merged = task.status === "completed" && (result?.status === "merged" || messages.some((message) => /tested and merged into development/.test(message)));
  const gitFree = task.status === "completed" && (result?.status === "not_requested" || messages.some((message) => /Git delivery not requested/.test(message)));
  const lastPass = messages.findLastIndex((message) => /Build checks passed|passed checks but its PR did not merge/.test(message));
  const lastInvalidating = messages.findLastIndex((message) => /Generating application files|Updating application files|Repairing application|Running application and acceptance tests|checks failed|Build stopped/i.test(message));
  const passed = task.status === "completed" || deliveryBlocked || task.status === "in_progress" && lastPass >= 0 && lastPass > lastInvalidating;
  const checks = passed ? { label: "Passed", status: "passed" }
    : task.status === "not_started" ? { label: "Not run", status: "not-started", tone: "neutral" }
      : task.status === "in_progress" ? { label: "In progress", status: "running", tone: "info" }
        : { label: "Needs review", status: "needs-attention", tone: "warning" };
  const delivery = merged ? { label: "Merged", status: "completed" }
    : gitFree ? { label: "Not required", status: "not-started", tone: "neutral" }
      : deliveryBlocked ? { label: "Blocked", status: "blocked", tone: "warning" }
        : task.status === "in_progress" && passed ? { label: "In progress", status: "running", tone: "info" }
          : { label: task.status === "completed" ? "Not recorded" : "Waiting", status: "not-started", tone: "neutral" };
  const causeMarker = "; later tasks remain pending. ";
  const causeIndex = last.indexOf(causeMarker);
  const cause = deliveryBlocked && causeIndex >= 0 ? last.slice(causeIndex + causeMarker.length).trim() || last : last;
  return { checks, delivery, deliveryBlocked, message: last, cause };
}

export function buildActivity(tasks, logs) {
  const entries = [
    ...logs.map((log) => ({ ...log, taskId: null })),
    ...tasks.flatMap((task) => task.logs.map((log) => ({ ...log, taskId: task.task_id }))),
  ];
  const unique = new Map();
  for (const entry of entries) {
    const key = `${entry.at}:${entry.sequence}:${entry.message}`;
    const previous = unique.get(key);
    if (!previous || entry.taskId) unique.set(key, entry);
  }
  return [...unique.values()].sort((left, right) => new Date(left.at) - new Date(right.at) || left.sequence - right.sequence);
}

/** Severity is presentation only; never infer a check verdict from log wording. */
export function logSeverity(message, { expectedFailure = false } = {}) {
  const text = String(message ?? "").replace(new RegExp(`${String.fromCharCode(27)}\\[[0-9;]*m`, "g"), "").trim();
  if (/^Identifying the source, test or environment failure\b|^Checking that acceptance tests detect\b|^Retrying the saved application after a failed check\b|^Applying a targeted repair from failed checks\b/i.test(text) || /^AIAE_NATIVE_REPORT=/.test(text)) return "neutral";
  if (expectedFailure && /\b(?:failed|failures?|AssertionError)\b/i.test(text) && !/\b(?:TimeoutError|ConnectionError|ImportError|ModuleNotFoundError|RuntimeError)\b/.test(text)) return "neutral";
  const meaningful = text.replace(/\b(?:0|no)\s+(?:errors?|failures?|failed|warnings?)\b/gi, "");
  if (/\b(?:unavailable|failed|failure|errors?|exceptions?|traceback|[A-Za-z]+Error|[A-Za-z]+Exception)\b|could not|unable to/i.test(meaningful)) return "error";
  if (/\b(?:blocked|warnings?|needs attention|changes requested|stopped|cancelled|canceled)\b|did not merge/i.test(meaningful)) return "warning";
  if (/\b(?:passed|succeeded|success|successful|completed|merged)\b/i.test(meaningful)) return "success";
  return "neutral";
}

export const BUILD_TABS = [
  { id: "tasks", label: "Tasks" },
  { id: "activity", label: "Build activity" },
  { id: "checks", label: "Build checks" },
];

export function buildTabFrom(search) {
  const selected = new URLSearchParams(search).get("buildTab");
  return BUILD_TABS.some((tab) => tab.id === selected) ? selected : "tasks";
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
