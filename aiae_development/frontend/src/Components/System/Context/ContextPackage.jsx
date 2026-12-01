import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import PageHeader from "../../Layout/PageHeader";
import Dropdown from "../../../util/Dropdown";
import { contextProgress } from "./contextProgress";
import { intakeProgress } from "../Intake/intakeProgress";
import { contextInputs, packageSnapshotFor, packageApprovalFor, exportContextPackage, readContextExport } from "./contextSnapshots";
import ContextDocumentView from "./ContextDocumentView";
import ContextDecision from "./ContextDecision";

export default function ContextPackage({ system, onApprove, onContinueToRequirements }) {
  const state = contextProgress.use(system.id);
  intakeProgress.use(system.id);
  const navigate = useNavigate();
  const fileInput = useRef(null);
  const [reopened, setReopened] = useState(null);
  const [historical, setHistorical] = useState(null);
  const [error, setError] = useState(null);
  const inputs = contextInputs(system.id);
  const current = packageSnapshotFor(system, state, inputs);
  const readOnly = Boolean(reopened || historical);
  const snapshot = reopened || historical || current || state.packageSnapshot;
  const approval = readOnly ? snapshot?.approval : packageApprovalFor(system, state, inputs);
  const history = state.packageHistory ?? [];
  const returnSaved = () => { setReopened(null); setHistorical(null); setError(null); };
  const more = [...(history.length > 1 ? [...history].reverse().map((item) => ({ id: item.id, label: `Version ${item.number}${item.id === current?.id ? " · Current" : ""}`, onSelect: () => { setReopened(null); setHistorical(item.id === current?.id ? null : item); setError(null); } })) : []), ...(history.length > 1 ? [{id: "history-divider", divider: true}] : []), { id: "open-export", label: "Open exported package", onSelect: () => fileInput.current?.click() }];
  return <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
    {readOnly && <section role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-card border border-blue-200 bg-blue-50 px-5 py-4"><p className="text-[13px] leading-6 text-ink-2">{reopened ? "Opened export" : "Historical version"} · Read only. This view does not change saved answers, approvals or the current package.</p><button type="button" className="btn btn--secondary" onClick={returnSaved}>Return to saved package</button></section>}
    {error && <p role="alert" className="rounded-ctl border border-danger-200 bg-danger-50 p-4 text-[13px] leading-6 text-danger-700">{error}</p>}
    <section className="card min-w-0 overflow-clip">
      <PageHeader eyebrow="Context · Business brief" title="Context package" subtitle="The reviewed business brief: scope, lead journey, responsibilities and decisions still to confirm." approvalStatus={approval ? "approved" : "draft"} approvalLabel={approval ? readOnly ? "Exported / historical approval" : "Approved" : current ? "For review" : "Needs current understanding"} approvalVersion={snapshot?.number ?? state.version} approvalBy={approval?.by} approvalAt={approval?.at} system={system} extraActions={<>{snapshot && <button type="button" className="btn btn--secondary" onClick={() => exportContextPackage(snapshot)}>Export package</button>}<Dropdown label="More options" ariaLabel="Context package options" align="end" items={more} /></>} />
      <input ref={fileInput} type="file" accept="application/json,.json" className="hidden" aria-label="Open exported Context Package" onChange={async (event) => { const file = event.target.files?.[0]; event.target.value = ""; if (!file) return; try { if (file.size > 10 * 1024 * 1024) throw new Error("Choose a Context Package JSON export smaller than 10 MB."); const value = readContextExport(JSON.parse(await file.text()), system.id); setReopened(value); setHistorical(null); setError(null); } catch (failure) { setError(failure instanceof SyntaxError ? "This file is not valid JSON. Choose a Context Package export for this project." : failure.message); } }} />
      {!snapshot ? <div className="px-5 py-8 sm:px-8"><h3 className="text-[18px] font-semibold text-ink">Approve the overall understanding first</h3><p className="mt-2 max-w-[650px] text-[14px] leading-7 text-ink-2">The Context Package is generated from the exact approved Understanding snapshot. Unresolved assumptions stay visible in the brief.</p><button type="button" className="btn btn--primary mt-4" onClick={() => navigate(`/systems/${system.id}/context/understanding`)}>Review understanding</button></div> : <>
        {!current && !readOnly && <div role="status" className="mx-5 mt-5 rounded-ctl border border-warning-200 bg-warning-50 px-4 py-3"><p className="text-[13px] leading-6 text-ink-2">This saved snapshot is no longer the current source or response basis. Current context is Version {state.version}. Review and approve the latest understanding to prepare its package.</p><button type="button" className="btn btn--secondary btn--sm mt-3" onClick={() => navigate(`/systems/${system.id}/context/understanding`)}>Review understanding</button></div>}
        <ContextDocumentView key={snapshot.id ?? `export-${snapshot.number}`} document={snapshot.document} kind="package" />
        {!readOnly && <ContextDecision system={system} kind="package" approved={Boolean(approval)} ready={Boolean(current)} onApprove={onApprove} onContinue={onContinueToRequirements} />}
      </>}
    </section>
    {state.changes.length > 0 && !readOnly && <details className="card p-5"><summary className="cursor-pointer text-[13px] font-semibold text-ink">Version change history</summary><ol className="mt-3 list-none space-y-3 p-0">{state.changes.map((change, index) => <li key={index} className="text-[13px] leading-6 text-ink-2"><strong>Version {change.version}</strong> · {change.reason || "Source basis changed"}{change.source ? ` · ${change.source}` : ""}{change.from || change.to ? ` · ${change.from || "Not recorded"} → ${change.to || "Not recorded"}` : ""}<span className="block text-[12px] text-ink-3">{change.at}</span></li>)}</ol></details>}
  </div>;
}
