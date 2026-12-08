import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import axiosClient from "../../../app/api/axiosClient";
import { createUuid } from "../../../util/createUuid";

const TERMINAL = new Set(["waiting_human", "completed", "failed", "cancelled"]);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

async function request(path, options = {}) {
  try {
    const response = await axiosClient({ url: path, ...options });
    return response.data;
  } catch (error) {
    if (axios.isCancel(error) || !error.response) throw error;
    const message = error.response.data?.message;
    throw new Error(typeof message === "string" ? message : `Request failed (${error.response.status})`, { cause: error });
  }
}

/** Keep previews and approval state in the backend; session storage holds only a run pointer. */
export default function usePrototype(systemId, { resource = "prototypes", withPreview = true, label = "Prototype" } = {}) {
  const pointer = `aiae-${resource === "prototypes" ? "prototype" : resource}-run:${systemId}`;
  const [versions, setVersions] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [content, setContent] = useState(null);
  const [runId, setRunId] = useState(() => sessionStorage.getItem(pointer));
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [loading, setLoading] = useState(true);
  const root = `/systems/${systemId}`;
  const connected = UUID.test(systemId || "");

  const refresh = useCallback(async (signal) => {
    if (!connected) return;
    const rows = await request(`${root}/${resource}`, { signal });
    setVersions(rows);
    setSelectedId(current => rows.some(row => row.artifact_id === current) ? current : rows[0]?.artifact_id || null);
  }, [root, connected, resource]);

  useEffect(() => {
    const controller = new AbortController();
    Promise.resolve().then(() => refresh(controller.signal)).catch(err => {
      if (!axios.isCancel(err)) setError(err.message);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh, pointer]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([
      request(`${root}/${resource}/${selectedId}`, options),
      withPreview ? request(`${root}/${resource}/${selectedId}/preview`, { ...options, responseType: "text" }) : Promise.resolve(""),
    ]).then(([data, html]) => { setContent({ artifactId: selectedId, bundle: data, preview: html }); }).catch(err => {
      if (!axios.isCancel(err)) setError(err.message);
    });
    return () => controller.abort();
  }, [root, selectedId, resource, withPreview]);

  useEffect(() => {
    if (!runId || !connected) return;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const run = await request(`${root}/agent-runs/${runId}`, { signal: controller.signal });
        setProgress(run.current_message || `${label} request: ${run.status}`);
        if (TERMINAL.has(run.status)) {
          if (run.status === "failed" || run.status === "cancelled") setError(`${label} request ${run.status}${run.error_code ? `: ${run.error_code}` : ""}`);
          await refresh(controller.signal);
          sessionStorage.removeItem(pointer); setRunId(null);
        } else timer = setTimeout(poll, 1500);
      } catch (err) {
        if (!axios.isCancel(err)) {
          setError(`${err.message}. Reconnect to resume watching this saved run.`);
          timer = setTimeout(poll, 5000);
        }
      }
    }
    poll();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [runId, connected, root, pointer, refresh, label]);

  async function command(payload) {
    setError(""); setSubmitting(true);
    try {
      const run = await request(`${root}/agent-runs`, {
        method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": createUuid() },
        data: payload,
      });
      sessionStorage.setItem(pointer, run.id); setRunId(run.id);
      setProgress("Queued — waiting for the agent worker");
    } catch (err) { setError(err.message); }
    finally { setSubmitting(false); }
  }

  return { versions, selectedId, setSelectedId,
    bundle: content?.artifactId === selectedId ? content.bundle : null,
    preview: content?.artifactId === selectedId ? content.preview : "",
    progress, error, loading,
    connected, busy: submitting || Boolean(runId), command };
}
