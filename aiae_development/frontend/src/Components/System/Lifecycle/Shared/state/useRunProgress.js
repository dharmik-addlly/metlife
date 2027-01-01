import { setStreamHealth, signalRunUpdate } from "./streamHealth.js";
import { useEffect, useEffectEvent, useState } from "react";
import { useDispatch } from "react-redux";
import axiosClient from "../../../../../app/api/axiosClient.js";
import { contextApi } from "./contextApi.js";
import { lifecycleEvents, runProgressEvents, runTerminalStatus, sourceEvidenceFailure, updateRunProgress } from "./runProgress.js";

const EMPTY_PROGRESS = { steps: [], terminal: null };

/** Replay backend progress and restore polling when the connection drops. */
export default function useRunProgress(systemId, run) {
  const dispatch = useDispatch();
  const [snapshot, setSnapshot] = useState(null);
  const runId = run?.id;
  const currentRun = useEffectEvent(() => run);
  useEffect(() => {
    if (!systemId || !runId || typeof EventSource === "undefined") return;
    const base = (axiosClient.defaults.baseURL ?? "").replace(/\/$/, "");
    const stream = new EventSource(`${base}/systems/${systemId}/agent-runs/${runId}/events/stream`, { withCredentials: true });
    let steps = [];
    let disposed = false;
    let sequence = 0;
    let stage = currentRun().current_stage;
    let refreshTimer;
    const pending = new Set();
    const flush = (terminal = false) => {
      clearTimeout(refreshTimer);
      refreshTimer = undefined;
      dispatch(contextApi.util.invalidateTags([
        ...Array.from(pending, type => ({ type, id: systemId })),
        ...(terminal ? [{ type: "AgentRun", id: runId }, { type: "Artifact", id: `review-answers-project:${systemId}` }] : []),
      ]));
      if (pending.has("Lifecycle")) signalRunUpdate(runId);
      pending.clear();
    };
    const disconnected = () => setStreamHealth(systemId, runId, stream, false);
    stream.onopen = () => { if (!disposed) setStreamHealth(systemId, runId, stream, true); };
    stream.onerror = disconnected;
    const onProgress = (event) => {
      if (disposed) return;
      let entry;
      try { entry = JSON.parse(event.data); } catch { return; }
      const { payload, sequence: nextSequence } = entry ?? {};
      if (!Number.isSafeInteger(nextSequence) || nextSequence <= sequence || currentRun()?.id !== runId) return;
      const status = runTerminalStatus(event.type);
      const message = typeof payload?.message === "string" ? payload.message.trim() : "";
      sequence = nextSequence;
      // Replay still populates the timeline, but the snapshot already includes these changes.
      if (status) {
        pending.add("Build").add("Lifecycle");
        flush(true);
      } else if (sequence > (currentRun().event_sequence ?? 0)) {
        if (lifecycleEvents.has(event.type) || (payload?.stage && payload.stage !== stage)) pending.add("Lifecycle");
        if (payload?.stage) stage = payload.stage;
        if (event.type === "agent_run_cancellation_requested" ||
            ["task_completed", "task_needs_repair", "task_delivery"].includes(payload?.step)) pending.add("Build");
        if (pending.size && !refreshTimer) refreshTimer = setTimeout(flush, 250);
      }
      if (!status && !message) return;
      steps = updateRunProgress(steps, nextSequence, payload, event.type);
      setSnapshot({ systemId, runId, steps, terminal: status ? { status, message: status === "failed" ? sourceEvidenceFailure(payload) || message : message } : null });
      if (status) finish();
    };
    const finish = () => { disposed = true; clearTimeout(refreshTimer); disconnected(); stream.close(); };
    for (const name of runProgressEvents) stream.addEventListener(name, onProgress);
    return finish;
  }, [systemId, runId, dispatch]);
  return snapshot?.systemId === systemId && snapshot.runId === runId ? snapshot : EMPTY_PROGRESS;
}
