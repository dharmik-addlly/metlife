import { useEffect, useState } from "react";
import axiosClient from "../../app/api/axiosClient";

/** Replay backend progress without changing the lifecycle polling schedule. */
export default function useRunProgress(systemId, runId) {
  const [snapshot, setSnapshot] = useState(null);
  useEffect(() => {
    if (!systemId || !runId) return;
    const base = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
    const stream = new EventSource(`${base}/systems/${systemId}/agent-runs/${runId}/events/stream`, { withCredentials: true });
    const steps = [];
    let disposed = false;
    stream.onerror = () => { if (!disposed) setSnapshot(null); };
    let sequence = 0;
    stream.addEventListener("workflow_progress", (event) => {
      if (disposed) return;
      let entry;
      try { entry = JSON.parse(event.data); } catch { return; }
      const { payload, sequence: nextSequence } = entry;
      if (!payload || typeof payload.message !== "string" || !payload.message.trim() || !Number.isFinite(nextSequence) || nextSequence <= sequence) return;
      sequence = nextSequence;
      const id = `${payload.stage ?? ""}:${payload.step ?? nextSequence}`;
      const existing = steps.findIndex((step) => step.id === id);
      if (existing >= 0) steps.splice(existing, 1);
      // Earlier running steps are recorded activity, not assumed to be complete.
      steps.push({ id, message: payload.message, status: payload.status });
      if (steps.length > 5) steps.shift();
      setSnapshot({ systemId, runId, steps: [...steps] });
    });
    for (const event of ["agent_run_completed", "workflow_failed", "agent_run_cancelled"]) {
      stream.addEventListener(event, () => stream.close());
    }
    return () => { disposed = true; stream.close(); };
  }, [systemId, runId]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot.steps : [];
}
