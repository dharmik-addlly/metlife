import { useCallback, useEffect, useState } from "react";

const API = (import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/v1").replace(/\/$/, "");
const TERMINAL = new Set(["waiting_human", "completed", "failed", "cancelled"]);
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

async function request(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    ...options,
    credentials: "include",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.message === "string" ? body.message : `Request failed (${response.status})`);
  }
  return response;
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
    const rows = await (await request(`${root}/${resource}`, { signal })).json();
    setVersions(rows);
    setSelectedId(current => rows.some(row => row.artifact_id === current) ? current : rows[0]?.artifact_id || null);
  }, [root, connected, resource]);

  useEffect(() => {
    const controller = new AbortController();
    Promise.resolve().then(() => refresh(controller.signal)).catch(err => {
      if (err.name !== "AbortError") setError(err.message);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [refresh, pointer]);

  useEffect(() => {
    if (!selectedId) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([
      request(`${root}/${resource}/${selectedId}`, options).then(r => r.json()),
      withPreview ? request(`${root}/${resource}/${selectedId}/preview`, options).then(r => r.text()) : Promise.resolve(""),
    ]).then(([data, html]) => { setContent({ artifactId: selectedId, bundle: data, preview: html }); }).catch(err => {
      if (err.name !== "AbortError") setError(err.message);
    });
    return () => controller.abort();
  }, [root, selectedId, resource, withPreview]);

  useEffect(() => {
    if (!runId || !connected) return;
    const controller = new AbortController();
    let timer;
    async function poll() {
      try {
        const run = await (await request(`${root}/agent-runs/${runId}`, { signal: controller.signal })).json();
        setProgress(run.current_message || `${label} request: ${run.status}`);
        if (TERMINAL.has(run.status)) {
          if (run.status === "failed" || run.status === "cancelled") setError(`${label} request ${run.status}${run.error_code ? `: ${run.error_code}` : ""}`);
          await refresh(controller.signal);
          sessionStorage.removeItem(pointer); setRunId(null);
        } else timer = setTimeout(poll, 1500);
      } catch (err) {
        if (err.name !== "AbortError") {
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
      const run = await (await request(`${root}/agent-runs`, {
        method: "POST", headers: { "Content-Type": "application/json", "Idempotency-Key": crypto.randomUUID() },
        body: JSON.stringify(payload),
      })).json();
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
