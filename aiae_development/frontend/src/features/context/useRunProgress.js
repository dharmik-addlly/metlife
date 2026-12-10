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
      steps = updateRunProgress(steps, nextSequence, payload);
      setSnapshot({ systemId, runId, steps });
    };
    stream.addEventListener("workflow_progress", onProgress);
    stream.addEventListener("stage_retry_scheduled", onProgress);
    stream.addEventListener("agent_run_completed", () => {
      if (disposed) return;
      disposed = true;
      stream.close();
    });
    for (const event of ["workflow_failed", "agent_run_cancelled"]) {
      stream.addEventListener(event, () => stream.close());
    }
    return () => { disposed = true; stream.close(); };
  }, [systemId, runId]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot.steps : [];
}
