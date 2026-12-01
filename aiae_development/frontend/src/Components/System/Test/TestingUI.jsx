import { useState } from "react";
import { Link } from "react-router-dom";
import PageHeader from "../../Layout/PageHeader";
import { buildPlan, currentUser } from "../../../data/mockData";
import { TestingDrawer, ResultStatus } from "./TestResults";
import { approveTesting, requestTestingChanges } from "./testingState";

export function TestingHeader({ title, subtitle, stats, approval, actions, system, status = "Draft" }) {
  return <section className="card min-w-0 overflow-hidden"><PageHeader eyebrow="Application Testing & Handover" title={title} subtitle={subtitle} stats={stats} approvalStatus={approval || status === "Simulation passed" ? "approved" : "draft"} approvalLabel={approval ? "Approved" : status} approvalVersion={approval?.version ?? buildPlan.version} approvalBy={approval?.by} approvalAt={approval?.at} extraActions={actions} system={system} /></section>;
}

export function TestingGuard({ system, type = "build" }) {
  return <section className="card p-6 sm:p-8"><h3 className="text-[18px] font-semibold text-ink">{type === "build" ? "Complete all Build tasks first" : type === "evidence" ? "Approve the test evidence first" : "Preparing test evidence"}</h3><p className="mt-2 text-[13px] leading-6 text-ink-2">{type === "build" ? "Every task must pass its checks before final application testing." : type === "evidence" ? "Review and approve the current final-regression evidence before handover." : "Results become available when final application testing finishes."}</p><Link className="btn btn--primary mt-4" to={`/systems/${system.id}/${type === "build" ? "build/tasks" : type === "evidence" ? "test/evidence" : "test/final"}`}>{type === "build" ? "Open Build" : type === "evidence" ? "Review evidence" : "Open final testing"}</Link></section>;
}

export function ExecutionRecord({ run }) {
  return <>
    <details className="card p-5"><summary className="cursor-pointer text-[13px] font-semibold text-ink">Execution record · Simulation</summary><dl className="mt-4 grid gap-4 text-[13px] leading-6 text-ink-2 sm:grid-cols-2"><div><dt className="eyebrow">Plan</dt><dd>Version {buildPlan.version}</dd></div><div><dt className="eyebrow">Execution scope</dt><dd>Simulated final regression</dd></div><div><dt className="eyebrow">Started</dt><dd>{run.startedAt}</dd></div>{run.finishedAt && <div><dt className="eyebrow">Finished</dt><dd>{run.finishedAt}</dd></div>}<div><dt className="eyebrow">Dataset</dt><dd>No approved dataset supplied</dd></div></dl></details>
    <section className="card flex flex-wrap gap-x-8 gap-y-3 p-5 text-[13px] text-ink-2"><span className="flex flex-wrap items-center gap-2">Reference application &amp; production CI <ResultStatus status="not-run" /></span><span className="flex flex-wrap items-center gap-2">Business UAT <ResultStatus status="not-run" /></span></section>
  </>;
}

export function TestingDecision({ system, kind, ready, onApproved }) {
  const [decision, setDecision] = useState(null);
  const [message, setMessage] = useState("");
  const [sent, setSent] = useState(false);
  const handover = kind === "handoverApproval";
  const label = handover ? "Approve handover" : "Approve";
  return <>
    {sent && <p role="status" className="text-[13px] text-ink-2">Changes requested for {handover ? "handover" : "test evidence"}.</p>}
    <footer className="card flex flex-wrap justify-end gap-2 p-4"><button type="button" className="btn btn--secondary" onClick={() => setDecision("changes")}>Request changes</button><button type="button" className="btn btn--approve" disabled={!ready} onClick={() => setDecision("approve")}>{label}</button></footer>
    {decision && <TestingDrawer title={decision === "approve" ? handover ? "Approve handover" : "Approve test evidence" : "Request changes"} description={handover ? "Handover" : "Test evidence"} onClose={() => setDecision(null)} footer={<><button type="button" className="btn btn--ghost" onClick={() => setDecision(null)}>Cancel</button><button type="button" className={decision === "approve" ? "btn btn--approve" : "btn btn--primary"} disabled={decision === "approve" ? !ready : !message.trim()} onClick={() => {
      if (decision === "approve") { approveTesting(system.id, kind, currentUser.name); setDecision(null); onApproved?.(); }
      else { requestTestingChanges(system.id, kind, message.trim(), currentUser.name); setMessage(""); setSent(true); setDecision(null); }
    }}>{decision === "approve" ? label : "Send request"}</button></>}>
      {decision === "approve" ? <p className="text-[14px] leading-6 text-ink-2">{handover ? "Confirm that you have reviewed the available deliverables in this handover pack." : "Confirm that you have reviewed the final simulation results and the checks that have not been run."} This approval does not record production CI or business UAT as passed.</p> : <label className="block"><span className="text-[13px] font-medium text-ink">Changes requested</span><textarea className="field mt-2 min-h-[160px] w-full" rows={6} value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Describe what needs to change…" /></label>}
    </TestingDrawer>}
  </>;
}
