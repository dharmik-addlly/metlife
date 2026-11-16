import { useState } from "react";
import usePrototype from "./usePrototype";

/** Review actual generated HTML and exact-version decisions from the backend. */
export default function PrototypeAndVersions(props) {
  return <PrototypeView key={props.system?.id} {...props} />;
}

function PrototypeView({ system }) {
  const state = usePrototype(system?.id);
  const [feedback, setFeedback] = useState("");
  const selected = state.versions.find(row => row.artifact_id === state.selectedId);
  const latest = state.versions[0]?.artifact_id === state.selectedId;
  const approved = selected?.approvals.length > 0 && selected.approvals.every(a => a.status === "approved");
  const needsRevision = selected?.approvals.some(a => a.status === "changes_requested");
  const active = latest && selected?.current_stage === "solution_design";

  function decide(decision) {
    state.command({ action: "decide_prototype", conversation_id: selected.conversation_id,
      artifact_id: selected.artifact_id, decision, ...(feedback.trim() ? { comment: feedback.trim() } : {}) });
  }

  function download() {
    const url = URL.createObjectURL(new Blob([state.preview], { type: "text/html" }));
    const anchor = document.createElement("a");
    anchor.href = url; anchor.download = `prototype-v${selected.revision}.html`; anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <section className="card p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-[22px] font-semibold text-ink">HTML Prototype</h2>
            <p className="mt-1 text-sm text-ink-2">Connected screens generated from approved requirements, data design and implementation tasks.</p>
          </div>
          {state.versions.length > 0 && (
            <label className="text-sm text-ink-2">Saved version
              <select className="ml-2 rounded border border-line bg-surface p-2" value={state.selectedId || ""}
                onChange={event => state.setSelectedId(event.target.value)}>
                {state.versions.map(row => <option key={row.artifact_id} value={row.artifact_id}>Version {row.revision}</option>)}
              </select>
            </label>
          )}
        </div>
        {!state.connected && <p className="mt-4 text-sm text-ink-2">Open a backend project to generate its prototype. This demonstration project is not connected.</p>}
        {state.loading && <p className="mt-4 text-sm" role="status">Loading saved prototypes…</p>}
        {state.error && <p className="mt-4 text-sm text-red-700" role="alert">{state.error}</p>}
        {state.busy && <p className="mt-4 text-sm text-ink-2" role="status">{state.progress}</p>}
        {state.connected && !state.loading && !state.versions.length && (
          <div className="mt-5 rounded border border-line p-5">
            <p className="text-sm text-ink-2">Generate the complete screen inventory and clickable previews after the implementation task plan is approved.</p>
            <button className="btn btn--primary mt-4" disabled={state.busy}
              onClick={() => state.command({ action: "start_prototype", view_key: "prototype" })}>Generate prototype</button>
          </div>
        )}
      </section>

      {state.bundle && (
        <>
          <section className="card p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div><h3 className="text-lg font-semibold text-ink">{state.bundle.plan.title}</h3>
                <p className="mt-1 text-sm text-ink-2">{state.bundle.plan.summary}</p></div>
              <button className="btn btn--secondary" onClick={download} disabled={!state.preview}>Download HTML preview</button>
            </div>
            <p className="mt-3 text-sm text-ink-2">{state.bundle.plan.screens.length} screens · {state.bundle.plan.coverage.length} requirements accounted for · Version {selected.revision}</p>
            {state.preview && <iframe title="Clickable prototype preview" sandbox="allow-scripts allow-forms" srcDoc={state.preview}
              className="mt-4 h-[760px] w-full rounded border border-line bg-white" />}
          </section>

          <section className="card p-5 sm:p-6">
            <h3 className="font-semibold text-ink">Screens and requirement coverage</h3>
            <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {state.bundle.plan.screens.map(screen => (
                <article key={screen.screen_id} className="rounded border border-line p-4">
                  <h4 className="font-semibold text-ink">{screen.title}</h4>
                  <p className="mt-1 text-xs text-ink-3">{screen.route} · {screen.roles.join(", ")}</p>
                  <p className="mt-2 text-sm text-ink-2">{screen.purpose}</p>
                  <p className="mt-2 text-xs text-ink-3">{screen.requirement_ids.join(", ")}</p>
                  {screen.task_ids?.length > 0 && <p className="mt-1 text-xs text-ink-3">Tasks: {screen.task_ids.join(", ")}</p>}
                  {screen.open_decisions.map((item, index) => <p key={index} className="mt-2 text-xs text-amber-800">Decision needed: {item}</p>)}
                </article>
              ))}
            </div>
            <details className="mt-4"><summary className="cursor-pointer text-sm font-medium">Coverage and open decisions</summary>
              <ul className="mt-2 list-disc pl-5 text-sm text-ink-2">
                {state.bundle.plan.coverage.map(item => <li key={item.requirement_id}>{item.requirement_id}: {item.disposition} — {item.rationale}</li>)}
                {state.bundle.plan.open_decisions.map((item, index) => <li key={index}>Decision needed: {item}</li>)}
              </ul>
            </details>
          </section>

          <section className="card p-5 sm:p-6">
            <h3 className="font-semibold text-ink">Version {selected.revision} review</h3>
            <ul className="mt-2 text-sm text-ink-2">{selected.approvals.map(a => <li key={a.role}>{a.role.replaceAll("_", " ")}: {a.status.replaceAll("_", " ")}{a.comment ? ` — ${a.comment}` : ""}</li>)}</ul>
            {active && !approved && (
              <>
                <label className="mt-4 block text-sm font-medium text-ink">Review feedback
                  <textarea className="mt-2 block min-h-24 w-full rounded border border-line bg-surface p-3" value={feedback}
                    onChange={event => setFeedback(event.target.value)} placeholder="Describe the screen or interaction to revise" />
                </label>
                <div className="mt-4 flex flex-wrap gap-3">
                  {needsRevision ? <button className="btn btn--primary" disabled={state.busy} onClick={() => state.command({ action: "revise_prototype", conversation_id: selected.conversation_id })}>Generate revised version</button> : <>
                    <button className="btn btn--primary" disabled={state.busy} onClick={() => decide("approve")}>Record my role's approval</button>
                    <button className="btn btn--secondary" disabled={state.busy || !feedback.trim()} onClick={() => decide("request_changes")}>Request changes</button>
                  </>}
                </div>
              </>
            )}
            {approved && latest && selected.current_stage === "build" && <p className="mt-3 text-sm text-success-700">Approved — ready for Build.</p>}
            {!latest && <p className="mt-3 text-sm text-ink-2">Historical version. Review decisions apply to the latest version.</p>}
          </section>
        </>
      )}
    </div>
  );
}
