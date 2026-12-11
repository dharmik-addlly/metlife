import { useEffect, useState } from "react";
import axiosClient from "../../app/api/axiosClient";
import { runTerminalStatus, terminalRunEvents, updateRunProgress } from "./runProgress";

const EMPTY_PROGRESS = { steps: [], terminal: null };
const RUN_EVENTS = ["agent_run_queued", "agent_run_started", "workflow_progress", "stage_retry_scheduled", ...Object.keys(terminalRunEvents)];

/** Replay backend progress without changing the lifecycle polling schedule. */
export default function useRunProgress(systemId, runId) {
  const [snapshot, setSnapshot] = useState(null);
  useEffect(() => {
    if (!systemId || !runId) return;
    const base = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
    const stream = new EventSource(`${base}/systems/${systemId}/agent-runs/${runId}/events/stream`, { withCredentials: true });
    let steps = [];
    let disposed = false;
    let sequence = 0;
    const onProgress = (event) => {
      if (disposed) return;
      let entry;
      try { entry = JSON.parse(event.data); } catch { return; }
      const { payload, sequence: nextSequence } = entry;
      if (!Number.isFinite(nextSequence) || nextSequence <= sequence) return;
      const status = runTerminalStatus(event.type);
      const message = typeof payload?.message === "string" ? payload.message.trim() : "";
      if (!status && !message) return;
      sequence = nextSequence;
      steps = updateRunProgress(steps, nextSequence, payload, event.type);
      setSnapshot({ systemId, runId, steps, terminal: status ? { status, message } : null });
      if (status) finish();
    };
    const finish = () => { disposed = true; stream.close(); };
    for (const name of RUN_EVENTS) stream.addEventListener(name, onProgress);
    return finish;
  }, [systemId, runId]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot : EMPTY_PROGRESS;
}
