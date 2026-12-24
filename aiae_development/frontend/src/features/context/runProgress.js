const terminalRunEvents = Object.freeze({
  agent_run_completed: "completed",
  agent_run_waiting: "waiting",
  agent_run_cancelled: "cancelled",
  build_decision_required: "waiting",
  workflow_failed: "failed",
});

export const runProgressEvents = [
  "agent_run_queued",
  "agent_run_started",
  "agent_run_recovered",
  "agent_run_cancellation_requested",
  "workflow_progress",
  "build_resumed",
  "build_retry_scheduled",
  "stage_retry_scheduled",
  "conversation_retry_scheduled",
  ...Object.keys(terminalRunEvents),
];

export function runTerminalStatus(eventType) {
  return Object.hasOwn(terminalRunEvents, eventType) ? terminalRunEvents[eventType] : null;
}

function stepProgress(payload) {
  for (const unit of ["chunks", "documents"]) {
    const completed = payload[unit + "_completed"];
    const total = payload[unit + "_total"];
    if (Number.isSafeInteger(total) && Number.isSafeInteger(completed) &&
        total > 0 && completed >= 0 && completed <= total) {
      return { completed, total };
    }
  }
  return null;
}

/** Retain the backend's progress history and update consecutive reports of one step. */
export function updateRunProgress(steps, sequence, payload, eventType = "workflow_progress") {
  const terminal = runTerminalStatus(eventType);
  const failed = terminal === "failed" || terminal === "cancelled";
  const previous = steps.map((item) => item.status === "current" ? { ...item, status: failed ? "failed" : "done" } : item);
  if (terminal) return previous;
  if (typeof payload?.message !== "string" || !payload.message.trim()) return steps;
  const activityKey = JSON.stringify([payload.stage, payload.step ?? payload.message, payload.task_id]);
  const entry = { id: String(sequence), message: payload.message.trim(), stage: payload.stage,
    step: payload.step, activityKey, status: payload.status === "failed" ? "failed" : payload.status === "completed" ? "done" : "current" };
  const progress = stepProgress(payload);
  if (progress) entry.progress = progress;
  return previous.at(-1)?.activityKey === activityKey
    ? [...previous.slice(0, -1), { ...entry, id: previous.at(-1).id }]
    : [...previous, entry];
}
