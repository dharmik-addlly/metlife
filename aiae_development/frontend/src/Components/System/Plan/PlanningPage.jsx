import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import Dropdown from "../../../util/Dropdown";
import usePrototype from "../Design/usePrototype";

/** Review actual requirement-linked tasks before generating the project's screens. */
export default function PlanningPage() {
  const { systemId } = useParams();
  return <PlanningView key={systemId} systemId={systemId} />;
}

function PlanningView({ systemId }) {
  const state = usePrototype(systemId, { resource: "implementation-plans", withPreview: false, label: "Planning" });
  const [feedback, setFeedback] = useState("");
  const selected = state.versions.find(row => row.artifact_id === state.selectedId);
  const latest = state.versions[0]?.artifact_id === state.selectedId;
  const approved = selected?.approvals.length > 0 && selected.approvals.every(a => a.status === "approved");
  const needsRevision = selected?.approvals.some(a => a.status === "changes_requested");
  const active = latest && selected?.current_stage === "planning";
  const plan = state.bundle?.plan;
  const tasks = new Map(plan?.tasks.map(task => [task.task_id, task]) || []);

  function decide(decision) {
    state.command({ action: "decide_planning", conversation_id: selected.conversation_id,
      artifact_id: selected.artifact_id, decision, ...(feedback.trim() ? { comment: feedback.trim() } : {}) });
  }

  return <div className="mx-auto flex max-w-[1200px] flex-col gap-4 p-5 [overflow-wrap:anywhere]">
    <nav className="flex flex-wrap gap-4 text-sm text-ink-2">
      <Link to="/systems" className="underline">Systems</Link>
      <Link to={`/systems/${systemId}/prototype`} className="underline">Prototype</Link>
    </nav>
    <section className="card p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div><h1 className="text-[22px] font-semibold text-ink">Implementation planning</h1>
          <p className="mt-1 text-sm text-ink-2">Requirement-linked tasks derived from approved data design. Approve the plan before prototyping.</p></div>
        {state.versions.length > 0 && <div className="min-w-0"><Dropdown field ariaLabel="Saved version" selected={state.selectedId || ""}
            label={`Version ${selected?.revision ?? state.versions[0].revision}`}
            items={state.versions.map(row => ({ id: row.artifact_id, label: `Version ${row.revision}`,
              onSelect: () => state.setSelectedId(row.artifact_id) }))} /></div>}
      </div>
      {state.loading && <p className="mt-4 text-sm" role="status">Loading implementation plans…</p>}
      {!state.connected && <p className="mt-4 text-sm">Open a backend system to generate and review its implementation plan.</p>}
      {state.error && <p className="mt-4 text-sm text-red-700" role="alert">{state.error}</p>}
      {state.busy && <p className="mt-4 text-sm" role="status">{state.progress}</p>}
      {state.connected && !state.loading && !state.versions.length && <button className="btn btn--primary mt-4" disabled={state.busy}
        onClick={() => state.command({ action: "start_planning", view_key: "planning" })}>Generate implementation plan</button>}
    </section>

    {plan && <>
      <section className="card p-5 sm:p-6">
        <h2 className="text-lg font-semibold text-ink">{plan.title}</h2>
        <p className="mt-1 text-sm text-ink-2">{plan.summary}</p>
        <p className="mt-3 text-sm text-ink-2">{plan.tasks.length} tasks · {plan.coverage.length} requirements · Version {selected.revision}</p>
        <div className="mt-4 flex flex-col gap-3">
          {plan.coverage.map(item => <details key={item.requirement_id} className="rounded border border-line p-4">
            <summary className="cursor-pointer font-medium text-ink">{item.requirement_id} · {item.task_ids.length} {item.task_ids.length === 1 ? "task" : "tasks"}</summary>
            <p className="mt-2 text-sm text-ink-2">{item.rationale}</p>
            {item.task_ids.map(id => { const task = tasks.get(id); return task && <article key={id} className="mt-4 border-t border-line pt-4">
              <h3 className="font-semibold text-ink">{task.task_id} · {task.title}</h3>
              <p className="mt-2 text-sm text-ink-2">{task.description}</p>
              <p className="mt-2 text-xs text-ink-3">Readiness: {task.readiness || "proposed"}</p>
              {task.blockers?.map((value, index) => <p key={index} className="mt-2 text-xs text-amber-800">Blocked: {value}</p>)}
              <p className="mt-2 text-xs text-ink-3">Requirements: {task.requirement_ids.join(", ")} · Depends on: {task.depends_on.join(", ") || "None"}</p>
              <ul className="mt-2 list-disc pl-5 text-sm text-ink-2">{task.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}</ul>
              {task.source_criteria?.length > 0 && <details className="mt-2 text-xs text-ink-2"><summary className="cursor-pointer">Source criteria</summary>
                {task.source_criteria.map((value, index) => <blockquote key={index} className="mt-2 border-l border-line pl-3">{value.requirement_id}: {value.source_quote}</blockquote>)}
              </details>}
              <p className="mt-2 text-sm text-ink-2">Prototype context ({task.ui_impact.replaceAll("_", " ")}): {task.ui_intent}</p>
              {task.test_ids.length > 0 && <p className="mt-2 text-xs text-ink-3">Tests: {task.test_ids.join(", ")}</p>}
              {task.data_references.length > 0 && <p className="mt-2 text-xs text-ink-3">Data: {task.data_references.join(", ")}</p>}
              {task.open_decisions.map((value, index) => <p key={index} className="mt-2 text-xs text-amber-800">Decision needed: {value}</p>)}
            </article>; })}
          </details>)}
        </div>
        {plan.open_decisions.length > 0 && <details className="mt-4"><summary className="cursor-pointer text-sm font-medium">Open decisions</summary>
          <ul className="mt-2 list-disc pl-5 text-sm">{plan.open_decisions.map((value, index) => <li key={index}>{value}</li>)}</ul></details>}
      </section>
      <section className="card p-5 sm:p-6">
        <h2 className="font-semibold text-ink">Version {selected.revision} review</h2>
        <ul className="mt-2 text-sm">{selected.approvals.map(a => <li key={a.role}>{a.role.replaceAll("_", " ")}: {a.status.replaceAll("_", " ")}</li>)}</ul>
        {active && !approved && <>
          <label className="mt-4 block text-sm font-medium">Review feedback
            <textarea className="mt-2 block min-h-24 w-full rounded border border-line bg-surface p-3" value={feedback} onChange={event => setFeedback(event.target.value)} /></label>
          <div className="mt-4 flex flex-wrap gap-3">
            {needsRevision ? <button className="btn btn--primary" disabled={state.busy} onClick={() => state.command({ action: "revise_planning", conversation_id: selected.conversation_id })}>Generate revised plan</button> : <>
              <button className="btn btn--primary" disabled={state.busy} onClick={() => decide("approve")}>Record my role's approval</button>
              <button className="btn btn--secondary" disabled={state.busy || !feedback.trim()} onClick={() => decide("request_changes")}>Request changes</button>
            </>}
          </div>
        </>}
        {approved && latest && selected.current_stage === "solution_design" && <Link className="btn btn--primary mt-4" to={`/systems/${systemId}/prototype`}>Continue to Prototype</Link>}
        {!latest && <p className="mt-3 text-sm text-ink-2">Historical version. Decisions apply to the latest plan.</p>}
      </section>
    </>}
  </div>;
}
