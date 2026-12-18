import { useEffect, useState } from "react";
import { useDispatch } from "react-redux";
import axiosClient from "../../app/api/axiosClient";
import { contextApi } from "./contextApi";
import { runProgressEvents, runTerminalStatus, updateRunProgress } from "./runProgress";

const EMPTY_PROGRESS = { steps: [], terminal: null };

/** Replay backend progress without changing the lifecycle polling schedule. */
export default function useRunProgress(systemId, runId) {
  const dispatch = useDispatch();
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
      if (status || event.type === "agent_run_cancellation_requested" ||
          ["task_completed", "task_needs_repair", "task_delivery"].includes(payload?.step)) {
        dispatch(contextApi.util.invalidateTags([
          { type: "Build", id: systemId },
          { type: "Lifecycle", id: systemId },
        ]));
      }
      steps = updateRunProgress(steps, nextSequence, payload, event.type);
      setSnapshot({ systemId, runId, steps, terminal: status ? { status, message } : null });
      if (status) finish();
    };
    const finish = () => { disposed = true; stream.close(); };
    for (const name of runProgressEvents) stream.addEventListener(name, onProgress);
    return finish;
  }, [systemId, runId, dispatch]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot : EMPTY_PROGRESS;
}
