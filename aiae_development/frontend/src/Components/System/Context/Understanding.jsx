import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import PageHeader from "../../Layout/PageHeader";
import { contextProgress } from "./contextProgress";
import { intakeProgress } from "../Intake/intakeProgress";
import { understandingFor } from "./contextDocument";
import { contextInputs, understandingApprovalFor } from "./contextSnapshots";
import ContextDocumentView from "./ContextDocumentView";
import ContextDecision from "./ContextDecision";

export default function Understanding({ system, onEditAnswers, onCreatePackage }) {
  const state = contextProgress.use(system.id);
  intakeProgress.use(system.id);
  const navigate = useNavigate();
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const inputs = contextInputs(system.id);
  const document = understandingFor(system, state, inputs);
  const approval = understandingApprovalFor(system, state, inputs);
  useEffect(() => {
    if (!running) return undefined;
    const interval = setInterval(() => setProgress((value) => Math.min(value + 10, 95)), 150);
    const finish = setTimeout(() => { contextProgress.write(system.id, (current) => ({ ...current, analysisDone: true })); setRunning(false); setProgress(100); }, 1600);
    return () => { clearInterval(interval); clearTimeout(finish); };
  }, [running, system.id]);
  return <div className="mx-auto w-full min-w-0 max-w-[1500px]">
    <section className="card min-w-0 overflow-clip">
      <PageHeader eyebrow="Context · Understanding" title="Overall understanding" subtitle="Review the business purpose, application journey and the local decisions still to confirm." approvalStatus={approval ? "approved" : "draft"} approvalLabel={approval ? "Approved" : state.analysisDone ? "For review" : "Ready to prepare"} approvalVersion={state.version} approvalBy={approval?.by} approvalAt={approval?.at} system={system} extraActions={onEditAnswers && <button className="btn btn--secondary" type="button" onClick={onEditAnswers}>Edit clarification answers</button>} />
      {!state.analysisDone ? <div className="px-5 py-8 sm:px-8"><h3 className="text-[18px] font-semibold text-ink">{running ? "Preparing your understanding" : "Ready to review your inputs"}</h3><p className="mt-2 max-w-[650px] text-[14px] leading-7 text-ink-2">Prepare the review document from the recorded project inputs and clarification responses. Missing source details and unconfirmed rules remain visible for review.</p>{running ? <div className="mt-5 max-w-[460px]" role="status"><progress max={100} value={progress} className="h-2 w-full" aria-label="Preparing understanding" /><p className="mt-2 text-[12px] text-ink-3">Preparing review · {progress}%</p></div> : <button type="button" className="btn btn--primary mt-5" onClick={() => { setProgress(0); setRunning(true); }}>Start analysis</button>}</div> : <>
        {state.staleReason && !approval && <p role="status" className="mx-5 mt-5 rounded-ctl border border-warning-200 bg-warning-50 px-4 py-3 text-[13px] leading-6 text-ink-2">{state.staleReason} Prior approvals remain in version history; review this current basis again.</p>}
        <ContextDocumentView document={document} kind="understanding" />
        <ContextDecision system={system} kind="understanding" approved={Boolean(approval)} onApprove={onCreatePackage} onContinue={() => navigate(`/systems/${system.id}/context/package`)} />
      </>}
    </section>
  </div>;
}
