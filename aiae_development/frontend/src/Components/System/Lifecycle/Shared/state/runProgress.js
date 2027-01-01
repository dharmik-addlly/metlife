const terminalRunEvents = Object.freeze({
  agent_run_completed: "completed",
  agent_run_waiting: "waiting",
  agent_run_cancelled: "cancelled",
  build_decision_required: "waiting",
  workflow_failed: "failed",
});

// The durable log also carries message-free milestones between steps of one run.
export const lifecycleEvents = new Set([
  "agent_run_started",
  "agent_run_recovered",
  "agent_run_cancellation_requested",
  "build_resumed",
  "build_retry_scheduled",
  "stage_retry_scheduled",
  "context_package_started",
  "github_delivery_updated",
  ...["clarification", "context_package", "requirements", "data_sources", "data_mapping",
    "data_flow", "data_model", "architecture", "test_cases", "prototype", "synthetic_data",
    "planning", "build", "final_tests"].map(stage => stage + "_completed"),
  ...["context", "requirements", "data_design", "architecture", "prototype", "synthetic_data",
    "planning", "build", "final_tests"].map(stage => stage + "_approval_recorded"),
]);

export const runProgressEvents = [
  "agent_run_queued",
  "workflow_progress",
  "conversation_retry_scheduled",
  ...lifecycleEvents,
  ...Object.keys(terminalRunEvents),
];

export function runTerminalStatus(eventType) {
  return Object.hasOwn(terminalRunEvents, eventType) ? terminalRunEvents[eventType] : null;
}

const sourceFailures = Object.freeze({
  source_evidence_incomplete: [
    "A selected source could not be read or verified.",
    "Check the files in Inputs, replace any unreadable file, then retry.",
  ],
  source_evidence_invalid_quote: [
    "A quoted passage could not be verified against its source.",
    "Retry verification. If it fails again, check the original passage in Inputs.",
  ],
  source_evidence_too_dense: [
    "The selected evidence exceeds the review limit.",
    "Narrow the selection to the required documents, or ask an administrator to increase the limit, then retry.",
  ],
});

/** Keep a specific recovery message across live events, polling and older saved runs. */
export function sourceEvidenceFailure(run) {
  if (!run || !Object.hasOwn(sourceFailures, run.error_code)) return null;
  const [summary, action] = sourceFailures[run.error_code];
  const saved = (run.current_message ?? run.message)?.trim();
  if (!saved || saved === "AI provider is temporarily unavailable." ||
      saved === "The workflow could not complete this action.") return `${summary} ${action}`;
  if (/\b(?:retry|resume with)\b/i.test(saved)) return saved;
  if (saved.startsWith("The complete index entry exceeds its storage limit.")) {
    return `${saved} Ask an administrator to increase the index storage limit, then retry.`;
  }
  return `${saved} ${action}`;
}

function reportedCount(payload, unit) {
  const completed = payload[unit + "_completed"];
  const total = payload[unit + "_total"];
  return Number.isSafeInteger(total) && Number.isSafeInteger(completed) &&
    total > 0 && completed >= 0 && completed <= total ? { completed, total } : null;
}

const isDocumentIndexStep = step => step === "indexing_source_sections" || step === "indexing_source_documents";

function stepProgress(payload) {
  const chunks = reportedCount(payload, "chunks");
  const documents = reportedCount(payload, "documents");
  const progress = chunks ?? documents;
  if (!progress) return null;
  if (isDocumentIndexStep(payload.step) && documents) {
    // The backend's section message includes the section count and source name.
    // Its document counter is the number already completed, excluding the active document.
    const current = payload.step === "indexing_source_sections" && documents.completed < documents.total;
    return {
      ...progress,
      label: current ? `Document ${documents.completed + 1} of ${documents.total}`
        : `${documents.completed} of ${documents.total} documents indexed`,
      unit: chunks ? "Source sections indexed" : "Source documents indexed",
    };
  }
  const docLabel = typeof payload.current_document === "string" && payload.current_document.trim()
    ? payload.current_document.trim()
    : null;
  const units = {
    drafting_stories: "Stories drafted",
    drafting_cases: "Scenarios covered",
    selecting_paths: "Workflow groups checked",
    reviewing_scenarios: "Scenario paths reviewed",
    reading_document_pages: "Pages read",
    reviewing_document_sections: "Sections reviewed",
    reviewing_documents: "Documents reviewed",
    reading_documents: "Documents read",
    reviewing: "Items reviewed",
  };
  const unit = units[payload.step];
  return {
    ...progress,
    ...(docLabel ? { label: docLabel } : {}),
    ...(unit ? { unit } : {}),
  };
}

/** Scope progress to one task even when independent work finishes out of order. */
export function updateRunProgress(steps, sequence, payload, eventType = "workflow_progress") {
  const terminal = runTerminalStatus(eventType);
  if (terminal) {
    const status = terminal === "failed" || terminal === "cancelled" ? "failed" : "done";
    return steps.map(item => item.status === "current" ? { ...item, status } : item);
  }
  if (typeof payload?.message !== "string" || !payload.message.trim()) return steps;
  const { stage, step, task_id: taskId, attempt, background, duration_ms: durationMs, severity } = payload;
  const activityKey = JSON.stringify([stage, isDocumentIndexStep(step) ? "source_index" : step ?? payload.message, taskId, attempt]);
  const failed = ["failed", "cancelled"].includes(payload.status) || step === "task_needs_repair";
  const status = failed ? "failed"
    : payload.status === "deferred" ? "deferred"
    : payload.status === "warning" ? "warning"
    : payload.status === "completed" ? "done"
    : "current";
  const entry = { id: String(sequence), sequence, message: payload.message.trim(), stage,
    step, taskId, attempt, activityKey, status };
  if (background === true) entry.background = true;
  if (typeof durationMs === "number" && durationMs >= 0) entry.durationMs = durationMs;
  if (typeof severity === "string") entry.severity = severity;
  if (Array.isArray(payload.revision_task_ids) && payload.revision_task_ids.length) {
    entry.revisionTaskIds = payload.revision_task_ids.filter((id) => typeof id === "string");
  }
  const progress = stepProgress(payload);
  if (progress) entry.progress = progress;
  if (step === "draft_ready" && typeof payload.draft_preview === "string") {
    entry.draftPreview = payload.draft_preview;
  }
  const previous = [];
  for (const item of steps) {
    if (taskId && item.taskId === taskId && item.stage === stage && item.attempt > attempt) return steps;
    if (item.status !== "current") {
      previous.push(item);
    } else if (item.activityKey === activityKey) {
      entry.id = item.id;
    } else if (background === true || item.background === true) {
      // Background preparation never closes active foreground steps (or vice versa).
      previous.push(item);
    } else if (!item.taskId || item.taskId === taskId || (stage && item.stage !== stage)) {
      const stopped = item.taskId && (failed || item.attempt < attempt || step === "task_retry");
      previous.push({ ...item, status: stopped ? "failed" : "done" });
    } else {
      previous.push(item);
    }
  }
  return [...previous, entry];
}

/** A replayed event can lag behind the latest lifecycle snapshot. */
export function currentRunSteps(run, steps) {
  const last = steps.at(-1);
  if (!run?.message || last?.taskId || last?.status !== "current" ||
      !(last.sequence < run.event_sequence) || last.message === run.message) return steps;
  return [...steps.slice(0, -1), { ...last, status: "done" }];
}
