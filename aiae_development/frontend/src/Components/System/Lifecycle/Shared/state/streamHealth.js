// Only the layout owns a workflow stream. A late close must not clear its successor.
const connected = new Map();
const listeners = new Set();

export function subscribeStreams(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function connectedRun(systemId) {
  return connected.get(systemId)?.runId ?? null;
}

export function signalRunUpdate(runId) {
  for (const notify of listeners) notify(runId, true);
}

export function setStreamHealth(systemId, runId, source, open) {
  const current = connected.get(systemId);
  if (!open && current?.source !== source) return;
  if (open && current?.source === source) return;
  if (open) connected.set(systemId, { runId, source });
  else connected.delete(systemId);
  if (open && current && current.runId !== runId) {
    for (const notify of listeners) notify(current.runId);
  }
  for (const notify of listeners) notify(runId);
}

export function streamInterval(active, connectedId, fallback) {
  if (!active.length) return 0;
  return connectedId && active.every(run => run.id === connectedId) ? 10000 : fallback;
}

export function waitForRun(signal, runId, allowSlowPoll) {
  if (signal.aborted) return Promise.resolve();
  const live = () => Array.from(connected.values()).some(entry => entry.runId === runId);
  return new Promise(resolve => {
    function finish() {
      clearTimeout(timer);
      unsubscribe();
      signal.removeEventListener("abort", finish);
      resolve();
    }
    // Submission can start feedback before the layout opens the run stream.
    const schedule = () => setTimeout(finish, live() ? (allowSlowPoll ? 30000 : 10000) : 4000);
    let timer = schedule();
    const unsubscribe = subscribeStreams((id, update) => {
      if (id !== runId) return;
      if (update || !live()) return finish();
      clearTimeout(timer);
      timer = schedule();
    });
    signal.addEventListener("abort", finish, { once: true });
  });
}

export function runInterval(connectedId, run, fallback) {
  return connectedId && connectedId === run?.id ? 10000 : fallback;
}
