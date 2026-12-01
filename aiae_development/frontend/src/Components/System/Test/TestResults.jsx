import { useEffect, useId, useRef, useState } from "react";
import Dropdown from "../../../util/Dropdown";
import Drawer from "../../../util/Drawer";
import { testCasesProgress } from "../Requirement/testCasesProgress";
import { resultRows } from "./testResultData";

export function TestingDrawer({ children, ...props }) {
  const id = useId();
  const trigger = useRef(document.activeElement);
  useEffect(() => {
    const focusBack = trigger.current;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const trap = (event) => {
      if (event.key !== "Tab" || event.defaultPrevented) return;
      const panel = document.getElementById(id)?.closest('[role="dialog"]');
      if (panel !== [...document.querySelectorAll('[role="dialog"]')].at(-1)) return;
      const controls = [...panel.querySelectorAll('button:not(:disabled), a[href], input, textarea, [tabindex="0"]')].filter((node) => node.getClientRects().length);
      const first = controls[0];
      const last = controls.at(-1);
      if (!panel.contains(document.activeElement) || (event.shiftKey && document.activeElement === first)) { event.preventDefault(); (event.shiftKey ? last : first)?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
    };
    document.addEventListener("keydown", trap);
    return () => { document.body.style.overflow = overflow; document.removeEventListener("keydown", trap); focusBack?.focus(); };
  }, [id]);
  return <Drawer {...props}><div id={id} className="min-w-0 [overflow-wrap:anywhere]">{children}</div></Drawer>;
}

export function ResultStatus({ status }) {
  return <span className="tag" data-tone={status === "passed" ? "success" : status === "failed" ? "danger" : undefined}>{status === "passed" ? "Passed" : status === "failed" ? "Failed" : "Not run"}</span>;
}


export default function TestResults({ system, build, state, requirements }) {
  const [suite, setSuite] = useState("final");
  const [status, setStatus] = useState("all");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null);
  const cases = testCasesProgress.use(system.id);
  const rows = resultRows(system, build, state, requirements, suite);
  const query = search.trim().toLowerCase();
  const filtered = rows.filter((row) => (status === "all" || row.status === status) && (!query || [row.name, row.id, row.taskId, ...(row.reqs ?? [])].join(" ").toLowerCase().includes(query)));
  const currentPage = Math.min(page, Math.max(1, Math.ceil(filtered.length / 15)));
  const start = (currentPage - 1) * 15;
  const suites = [{ id: "final", label: "Final regression" }, { id: "tasks", label: "Build task checks" }, { id: "cases", label: "Approved business cases" }];
  const statuses = [{ id: "all", label: "All results" }, { id: "passed", label: "Passed" }, { id: "failed", label: "Failed" }, { id: "not-run", label: "Not run" }];
  return <section className="card min-w-0 overflow-hidden" aria-label="Test results">
    <header className="border-b border-line px-5 py-4"><h3 className="text-[16px] font-semibold text-ink">Test results</h3><p className="mt-1 text-[13px] leading-5 text-ink-2">Inspect each result, its requirement and any failure details.</p></header>
    <div className="grid gap-3 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_minmax(0,0.7fr)]">
      <label className="min-w-0"><span className="mb-1.5 block text-[12px] font-medium text-ink-2">Test suite</span><Dropdown field full ariaLabel="Test suite" label={suites.find((item) => item.id === suite).label} selected={suite} items={suites.map((item) => ({ ...item, onSelect: () => { setSuite(item.id); setPage(1); } }))} /></label>
      <label className="min-w-0"><span className="mb-1.5 block text-[12px] font-medium text-ink-2">Search</span><input className="field w-full" type="search" placeholder="Test name, ID or requirement…" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} /></label>
      <label className="min-w-0"><span className="mb-1.5 block text-[12px] font-medium text-ink-2">Status</span><Dropdown field full ariaLabel="Result status" label={statuses.find((item) => item.id === status).label} selected={status} items={statuses.map((item) => ({ ...item, onSelect: () => { setStatus(item.id); setPage(1); } }))} /></label>
    </div>
    <p className="px-5 pb-4 text-[12px] leading-5 text-ink-3">{suite === "cases" ? `${cases.locked ? "Approved cases" : "Case catalogue awaiting approval"}. These cases have not been executed; actual results and sign-off remain blank.` : suite === "tasks" ? "Simulated Build task checks. These are separate from final regression and business UAT." : "Simulation results for the sample build. Application tests, external services and production CI were not executed."}</p>
    <div role="region" aria-label="Individual test results" tabIndex={0} className="overflow-x-auto border-y border-line">
      <table className="w-full min-w-[740px] text-left text-[13px] leading-5"><thead className="bg-n-25 text-[11px] uppercase tracking-wide text-ink-3"><tr>{["Test / check", "Requirement / task", "Result", "Duration", "Details"].map((title) => <th key={title} scope="col" className="px-5 py-3 font-semibold">{title}</th>)}</tr></thead><tbody>
        {filtered.slice(start, start + 15).map((row) => <tr key={row.id} className="border-t border-line hover:bg-n-25"><th scope="row" className="max-w-[340px] px-5 py-4 font-normal"><code className="text-[11px] text-primary">{row.id}</code><span className="mt-1 block font-medium text-ink">{row.name}</span>{row.status === "failed" && <span className="mt-1 block text-danger-700">{row.message}</span>}</th><td className="px-5 py-4 text-ink-2">{row.reqs?.join(", ") || "Application journey"}<span className="mt-1 block text-[12px] text-ink-3">{row.taskId || "Business acceptance"}</span></td><td className="px-5 py-4"><ResultStatus status={row.status} /></td><td className="px-5 py-4 text-ink-3">{typeof row.duration === "number" ? `${row.duration} ms (sample)` : "—"}</td><td className="px-5 py-4"><button type="button" className="btn btn--ghost btn--sm" onClick={() => setSelected(row)} aria-label={`Details for ${row.id}`}>Details</button></td></tr>)}
        {!filtered.length && <tr><td colSpan={5} className="px-5 py-10 text-center"><p className="font-semibold text-ink">No matching results</p><p className="mt-1 text-ink-3">Try another suite, status or search term.</p></td></tr>}
      </tbody></table>
    </div>
    <footer className="flex flex-wrap items-center justify-between gap-3 px-5 py-3"><p className="text-[12px] text-ink-3" role="status">{filtered.length ? start + 1 : 0}–{Math.min(start + 15, filtered.length)} of {filtered.length} results</p><div className="flex gap-2"><button type="button" className="btn btn--secondary btn--sm" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>Previous</button><button type="button" className="btn btn--secondary btn--sm" disabled={start + 15 >= filtered.length} onClick={() => setPage(currentPage + 1)}>Next</button></div></footer>
    {selected && <TestingDrawer title={selected.name} description={selected.id} width={760} onClose={() => setSelected(null)}>
      <ResultStatus status={selected.status} /><dl className="mt-4 grid gap-3 text-[13px] leading-6 sm:grid-cols-2"><div><dt className="eyebrow">Requirement</dt><dd>{selected.reqs?.join(", ") || "Application journey"}</dd></div><div><dt className="eyebrow">Task</dt><dd>{selected.taskId ? `${selected.taskId} · ${selected.taskTitle ?? ""}` : "Business acceptance"}</dd></div><div><dt className="eyebrow">Duration</dt><dd>{typeof selected.duration === "number" ? `${selected.duration} ms (sample)` : "Not recorded"}</dd></div></dl>
      {selected.businessCase ? <div className="mt-5 space-y-5"><p className="text-[13px] leading-6 text-ink-2">This case has not been executed. Actual results, tester and sign-off remain blank.</p>{[["Preconditions", selected.preconditions], ["Steps", selected.steps?.join("\n")], ["Inputs", selected.inputs], ["Expected result", selected.expected]].map(([title, content]) => <section key={title}><h4 className="eyebrow">{title}</h4><p className="mt-2 whitespace-pre-wrap text-[13px] leading-6 text-ink-2">{content || "Not specified"}</p></section>)}</div> : <section className="mt-5"><h4 className="eyebrow">{selected.status === "failed" ? "Failure details" : "Result"}</h4><p className="mt-2 text-[13px] leading-6 text-ink-2">{selected.message || "No result recorded."}</p><p className="mt-3 text-[12px] leading-5 text-ink-3">Simulation only; this does not attest to application testing, production CI or business UAT.</p></section>}
    </TestingDrawer>}
  </section>;
}
