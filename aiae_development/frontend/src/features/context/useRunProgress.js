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
    let sequence = 0;
    stream.addEventListener("workflow_progress", (event) => {
      if (disposed) return;
      let entry;
      try { entry = JSON.parse(event.data); } catch { return; }
      const { payload, sequence: nextSequence } = entry;
      if (!payload || typeof payload.message !== "string" || !payload.message.trim() || !Number.isFinite(nextSequence) || nextSequence <= sequence) return;
      sequence = nextSequence;
      const message = payload.message.trim();
      const stage = payload.stage ?? "";
      const activityKey = JSON.stringify([stage, payload.step, payload.task_id]);
      const status = payload.status === "completed" ? "completed" : "running";
      if (status === "completed") {
        steps.forEach((step, index) => {
          if (step.activityKey === activityKey || (payload.step === "completed" && step.stage === stage)) {
            steps[index] = { ...step, status: "completed" };
          }
        });
      }
      if (status === "completed" && steps.some((step) => step.activityKey === activityKey && step.message === message)) {
        setSnapshot({ systemId, runId, steps: [...steps] });
        return;
      }
      const previous = steps.at(-1);
      if (previous?.message === message && previous.activityKey === activityKey && previous.status === status) return;
      // Every text change is recorded, including changes within the same step.
      // Keep this history through EventSource's automatic reconnects.
      steps.push({ id: String(nextSequence), message, stage, activityKey, status });
      setSnapshot({ systemId, runId, steps: [...steps] });
    });
    stream.addEventListener("agent_run_completed", () => {
      if (disposed) return;
      setSnapshot({ systemId, runId, steps: steps.map((step) => ({ ...step, status: "completed" })) });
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
