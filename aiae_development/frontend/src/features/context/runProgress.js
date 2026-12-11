/** Retain the backend's progress history and update consecutive reports of one step. */
export function updateRunProgress(steps, sequence, payload, eventType = "workflow_progress") {
  if (typeof payload?.message !== "string" || !payload.message.trim()) return steps;
  const terminal = ["agent_run_completed", "workflow_completed"].includes(eventType);
  const failed = ["workflow_failed", "agent_run_cancelled"].includes(eventType);
  const activityKey = JSON.stringify([payload.stage, payload.step ?? payload.message, payload.task_id]);
  const entry = { id: String(sequence), message: payload.message.trim(), stage: payload.stage,
    step: payload.step, activityKey, status: failed || payload.status === "failed" ? "failed" : terminal || payload.status === "completed" ? "done" : "current" };
  const previous = steps.map((item) => item.status === "current" ? { ...item, status: failed ? "failed" : "done" } : item);
  return previous.at(-1)?.activityKey === activityKey
    ? [...previous.slice(0, -1), { ...entry, id: previous.at(-1).id }]
    : [...previous, entry];
}
