import { useEffect, useState } from "react";
import axiosClient from "../../app/api/axiosClient";
import { updateRunProgress } from "./runProgress";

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
      if (!payload || typeof payload.message !== "string" || !payload.message.trim() || !Number.isFinite(nextSequence) || nextSequence <= sequence) return;
      sequence = nextSequence;
      steps = updateRunProgress(steps, nextSequence, payload, event.type);
      setSnapshot({ systemId, runId, steps });
    };
    for (const name of ["agent_run_queued", "agent_run_started", "workflow_progress", "stage_retry_scheduled", "workflow_failed", "agent_run_cancelled", "agent_run_completed"]) {
      stream.addEventListener(name, onProgress);
    }
    const finish = () => { disposed = true; stream.close(); };
    for (const name of ["agent_run_completed", "workflow_failed", "agent_run_cancelled"]) stream.addEventListener(name, finish);
    return () => { disposed = true; stream.close(); };
  }, [systemId, runId]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot.steps : [];
}
