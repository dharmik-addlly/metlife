import NumberedTable from "../../../util/NumberedTable";
import { useState } from "react";
import { CodeBracketIcon, DocumentTextIcon, CircleStackIcon, ClipboardDocumentCheckIcon, WindowIcon, TableCellsIcon } from "@heroicons/react/24/outline";
import { dataModel } from "../../../data/mockData";
import Dropdown from "../../../util/Dropdown";
import { sampleTables } from "../Data/syntheticPreview";
import { buildProgress } from "../Build/buildProgress";
import { CodeReview } from "../Build/BuildTasks";
import { testingState, currentRun, finalPassed, currentApproval } from "../Test/testingState";
import TestResults, { TestingDrawer } from "../Test/TestResults";
import { TestingHeader, TestingGuard, TestingDecision, ExecutionRecord } from "../Test/TestingUI";
import { businessCases, download, evidenceSnapshot, handoverZIP, projectSnapshot, sourceFiles, uatCSV } from "../Test/handoverArtifacts";

function DataPreview({ system }) {
  const tables = sampleTables(dataModel, system.marketCode);
  const [tableId, setTableId] = useState(tables[0]?.id);
  const [page, setPage] = useState(1);
  const table = tables.find((item) => item.id === tableId) ?? tables[0];
  if (!table) return <p className="text-[13px] text-ink-2">No ER tables available.</p>;
  const start = (page - 1) * 10;
  return <div className="space-y-4"><p className="text-[13px] leading-6 text-ink-2">ER-based sample preview only. No approved dataset has been supplied and these rows were not used by application tests.</p><Dropdown field full ariaLabel="Preview data table" label={`${table.label ?? table.name ?? table.id} (${table.rows.length})`} selected={table.id} items={tables.map((item) => ({ id: item.id, label: `${item.label ?? item.name ?? item.id} (${item.rows.length})`, onSelect: () => { setTableId(item.id); setPage(1); } }))} /><div className="overflow-x-auto rounded-ctl border border-line" role="region" aria-label="Sample dataset rows" tabIndex={0}><table className="w-full min-w-max text-left text-[12px] leading-5"><thead className="border-b border-line bg-n-25"><tr><th className="px-3 py-2">Row</th>{table.fields.map((field) => <th key={field.id} className="px-3 py-2 font-semibold text-ink-2">{field.id}</th>)}</tr></thead><tbody>{table.rows.slice(start, start + 10).map((row, index) => <tr key={index} className="border-b border-line last:border-0"><th className="px-3 py-3 font-medium">{start + index + 1}</th>{table.fields.map((field) => <td key={field.id} className="px-3 py-3 text-ink-2">{String(row[field.id] ?? "")}</td>)}</tr>)}</tbody></table></div><div className="flex flex-wrap items-center justify-between gap-3 text-[12px] text-ink-3"><span>{start + 1}–{Math.min(start + 10, table.rows.length)} of {table.rows.length} rows</span><div className="flex gap-2"><button className="btn btn--secondary btn--sm" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><button className="btn btn--secondary btn--sm" disabled={start + 10 >= table.rows.length} onClick={() => setPage(page + 1)}>Next</button></div></div></div>;
}

function UATPreview({ system, requirements }) {
  const rows = businessCases(system, requirements);
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const start = (page - 1) * 15;
  return <div className="space-y-4"><p className="text-[13px] leading-6 text-ink-2">Business UAT has not been executed. Actual results, tester and sign-off remain blank for business users to complete.</p><div className="overflow-x-auto rounded-ctl border border-line" role="region" aria-label="Business UAT sheet" tabIndex={0}><NumberedTable rowOffset={start} className="w-full min-w-[1000px] text-left text-[12px] leading-5"><thead className="bg-n-25"><tr>{["Test case", "Scenario / requirement", "Expected result", "Actual result", "Tester", "Sign-off", "Details"].map((title) => <th key={title} className="px-3 py-3 font-semibold text-ink-2">{title}</th>)}</tr></thead><tbody>{rows.slice(start, start + 15).map((row) => <tr key={row.id} className="border-t border-line"><th className="px-3 py-3 font-mono font-normal text-primary">{row.id}</th><td className="max-w-[230px] px-3 py-3 text-ink-2">{row.scenario}<span className="block text-ink-3">{row.requirement}</span></td><td className="max-w-[280px] px-3 py-3 text-ink-2">{row.expected}</td><td className="px-3 py-3" aria-label="Actual result blank">—</td><td className="px-3 py-3" aria-label="Tester blank">—</td><td className="px-3 py-3" aria-label="Sign-off blank">—</td><td className="px-3 py-3"><button className="btn btn--ghost btn--sm" onClick={() => setSelected(row)}>Details</button></td></tr>)}</tbody></NumberedTable></div><div className="flex flex-wrap items-center justify-between gap-3 text-[12px] text-ink-3"><span>{start + 1}–{Math.min(start + 15, rows.length)} of {rows.length} cases</span><div className="flex gap-2"><button className="btn btn--secondary btn--sm" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button><button className="btn btn--secondary btn--sm" disabled={start + 15 >= rows.length} onClick={() => setPage(page + 1)}>Next</button></div></div>{selected && <TestingDrawer title={selected.scenario} description={selected.id} width={760} onClose={() => setSelected(null)}><div className="space-y-5">{[["Preconditions", selected.preconditions], ["Steps", selected.steps.join("\n")], ["Inputs", selected.inputs], ["Expected result", selected.expected]].map(([title, content]) => <section key={title}><h4 className="eyebrow">{title}</h4><p className="mt-2 whitespace-pre-wrap text-[13px] leading-6 text-ink-2">{content || "Not specified"}</p></section>)}</div></TestingDrawer>}</div>;
}

const artifacts = [
  { id: "code", title: "Code", icon: CodeBracketIcon, description: "Inspect the available sample application source and its changes.", availability: "Sample source" },
  { id: "documents", title: "Project documents", icon: DocumentTextIcon, description: "Context, requirements, architecture, ER model, plan and current approvals.", availability: "Current snapshot", download: "Download JSON" },
  { id: "data", title: "Test data", icon: CircleStackIcon, description: "Preview ER-based sample rows. An approved execution dataset has not been supplied.", availability: "Sample data" },
  { id: "evidence", title: "Test evidence", icon: ClipboardDocumentCheckIcon, description: "Inspect final simulation checks, results and the execution record.", availability: "Simulation", download: "Download JSON" },
  { id: "prototype", title: "Interactive prototype", icon: WindowIcon, description: "The interactive preview will appear here when it is ready.", availability: "Awaiting prototype" },
  { id: "uat", title: "Business UAT sheet", icon: TableCellsIcon, description: "Review acceptance cases and expected results. Actual results remain blank.", availability: "Not run", download: "Download CSV" },
];

export default function Handover({ system, requirements }) {
  const build = buildProgress.use(system.id);
  const state = testingState.use(system.id);
  const run = currentRun(state, build);
  const evidenceApproved = finalPassed(run) && currentApproval(state.evidenceApproval, run);
  const approval = evidenceApproved && currentApproval(state.handoverApproval, run);
  const [preview, setPreview] = useState(null);
  const [code, setCode] = useState(null);
  const [exportError, setExportError] = useState(null);
  const saveArtifact = (kind) => {
    if (kind === "uat") download(`${system.id}-business-uat.csv`, uatCSV(system, requirements), "text/csv;charset=utf-8");
    else download(`${system.id}-${kind}.json`, JSON.stringify(kind === "evidence" ? evidenceSnapshot(system, build, state, requirements) : projectSnapshot(system, state, requirements), null, 2), "application/json");
  };
  const selected = artifacts.find((item) => item.id === preview);
  return <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-5">
    <TestingHeader title="Handover" subtitle="Preview the deliverables, then download the available source and artifact pack." system={system} approval={approval} status={evidenceApproved ? "For review" : "Not ready"} actions={evidenceApproved && <button type="button" className="btn btn--primary" onClick={() => { try { setExportError(null); download(`${system.id}-handover.zip`, handoverZIP(system, build, state, requirements)); } catch (error) { setExportError(error.message || "The handover pack could not be prepared. Try again."); } }}>Download complete ZIP</button>} />
    {!evidenceApproved ? <TestingGuard system={system} type="evidence" /> : <>
      {exportError && <p role="alert" className="banner text-[13px] text-danger-700">{exportError}</p>}
      <section className="grid min-w-0 gap-4 md:grid-cols-2 xl:grid-cols-3" aria-label="Handover artifacts">{artifacts.map((artifact) => <article className="card flex min-w-0 flex-col p-5 sm:p-6" key={artifact.id}><div className="flex items-start justify-between gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-ctl bg-blue-50 text-primary"><artifact.icon className="h-5 w-5" aria-hidden="true" /></span><span className="tag" data-tone={artifact.id === "prototype" ? undefined : "info"}>{artifact.availability}</span></div><h3 className="mt-4 text-[16px] font-semibold text-ink">{artifact.title}</h3><p className="mt-2 flex-1 text-[13px] leading-6 text-ink-2">{artifact.description}</p><footer className="mt-5 flex flex-wrap gap-2"><button type="button" className="btn btn--secondary btn--sm" aria-label={`Preview ${artifact.title}`} disabled={artifact.id === "prototype"} title={artifact.id === "prototype" ? "Awaiting prototype preview" : undefined} onClick={(event) => artifact.id === "code" ? setCode({ trigger: event.currentTarget }) : setPreview(artifact.id)}>Preview</button>{artifact.download && <button type="button" className="btn btn--ghost btn--sm" onClick={() => saveArtifact(artifact.id)}>{artifact.download}</button>}</footer></article>)}</section>
      {approval ? <p role="status" className="card p-5 text-[14px] font-semibold text-success-700">Handover approved</p> : <TestingDecision system={system} kind="handoverApproval" ready={Boolean(evidenceApproved)} />}
    </>}
    {selected && evidenceApproved && <TestingDrawer title={selected.title} width={1100} description={selected.availability} onClose={() => setPreview(null)}>
      {preview === "documents" && <pre tabIndex={0} className="whitespace-pre-wrap break-words text-[12px] leading-6 text-ink-2 [overflow-wrap:anywhere]">{JSON.stringify(projectSnapshot(system, state, requirements), null, 2)}</pre>}
      {preview === "data" && <DataPreview system={system} />}
      {preview === "evidence" && <div className="space-y-4"><TestResults system={system} build={build} state={state} requirements={requirements} /><ExecutionRecord run={run} /></div>}
      {preview === "uat" && <UATPreview system={system} requirements={requirements} />}
    </TestingDrawer>}
    {code && evidenceApproved && <CodeReview files={sourceFiles(system, build)} returnFocus={code.trigger} onClose={() => setCode(null)} />}
  </div>;
}
