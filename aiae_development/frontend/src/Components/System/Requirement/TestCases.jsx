import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChevronRightIcon, MagnifyingGlassIcon } from "@heroicons/react/24/outline";
import PageHeader from "../../Layout/PageHeader";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import {
  testCasesScreen,
} from "../../../data/mockData";
import { testCasesProgress } from "./testCasesProgress";

import { caseCatalogue } from "./testCaseCatalogue";

const PAGE_SIZE = 12;
const ICON = { strokeWidth: 1.75 };


function CaseDetails({ item, system, onClose, returnFocus }) {
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const trapFocus = (event) => {
      if (event.key !== "Tab") return;
      const dialog = document.querySelector('[role="dialog"]');
      const controls = [...(dialog?.querySelectorAll('button, a[href], input, select, textarea, [tabindex="0"]') ?? [])]
        .filter((element) => element.getClientRects().length);
      const first = controls[0];
      const last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", trapFocus);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", trapFocus);
      returnFocus?.focus();
    };
  }, [returnFocus]);

  const references = [
    ["Sources", item.sourceRefs],
    ["Test data", item.testDataRefs],
    ["UAT references", item.uatRefs],
  ].filter(([, values]) => values?.length);

  return (
    <Drawer title="Test case details" description={`${item.id} · Version ${testCasesScreen.version}`} width={760} onClose={onClose}
      footer={<button type="button" className="btn btn--secondary" onClick={onClose}>Close</button>}>
      <article className="min-w-0 space-y-5 [overflow-wrap:anywhere]">
        <div>
          <h3 className="text-[18px] leading-6 font-semibold text-ink">{item.scenarioTitle}</h3>
          <p className="mt-1 text-[13px] leading-5 text-ink-2">{item.title}</p>
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Link to={`/systems/${system.id}/requirements/review?req=${encodeURIComponent(item.req)}`} className="text-[12px] leading-5 font-medium text-blue-700 underline decoration-blue-200 underline-offset-4">
              {item.req} · {item.reqTitle}
            </Link>
            <span className="tag" data-tone={item.tone}>{item.label}</span>
          </div>
        </div>
        <section>
          <h4 className="eyebrow">Preconditions</h4>
          <p className="mt-2 text-[13px] leading-6 text-ink-2">{item.preconditions || "Not specified in this version."}</p>
        </section>
        <section>
          <h4 className="eyebrow">Inputs</h4>
          <p className="mt-2 text-[13px] leading-6 text-ink-2">{item.inputs || "Not specified in this version."}</p>
        </section>
        <section>
          <h4 className="eyebrow">Test steps</h4>
          <ol className="mt-2 list-decimal space-y-2 pl-5 text-[13px] leading-6 text-ink-2">
            {item.steps.map((step, index) => <li key={index}>{step}</li>)}
          </ol>
        </section>
        <section className="rounded-ctl border border-success-200 bg-success-50 p-4">
          <h4 className="eyebrow text-success-700">Expected result</h4>
          <p className="mt-2 text-[13px] leading-6 text-ink">{item.expected || "Not specified in this version."}</p>
        </section>
        {references.length > 0 && (
          <details className="border-t border-line pt-4">
            <summary className="cursor-pointer text-[13px] font-semibold text-ink">References</summary>
            <dl className="mt-3 space-y-3 text-[12px] leading-5 text-ink-2">
              {references.map(([label, values]) => <div key={label}><dt className="font-semibold text-ink">{label}</dt><dd>{values.join(", ")}</dd></div>)}
            </dl>
          </details>
        )}
      </article>
    </Drawer>
  );
}

function TestCasesPage({ system, requirements, initialRequirement, onApprove, onRequestChanges }) {
  const state = testCasesProgress.use(system.id);
  const [search, setSearch] = useState("");
  const [requirement, setRequirement] = useState(initialRequirement);
  const [type, setType] = useState("");
  const [page, setPage] = useState(1);
  const [selection, setSelection] = useState(null);
  const running = !state.drafted;

  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(() => {
      testCasesProgress.write(system.id, (current) => {
        const draftStep = Math.min(current.draftStep + 1, testCasesScreen.draftSteps.length);
        return { ...current, draftStep, drafted: draftStep === testCasesScreen.draftSteps.length };
      });
    }, 240);
    return () => clearInterval(timer);
  }, [running, system.id]);

  const caseTypes = testCasesScreen.caseTypes;
  const { titles, scenarios, allCases } = caseCatalogue(system, requirements);
  const requirementOptions = [...new Set(allCases.map((item) => item.req))];
  const query = search.trim().toLowerCase();
  const matching = allCases.filter((item) =>
    (!requirement || item.req === requirement) && (!type || item.type === type) &&
    (!query || [item.id, item.title, item.scenarioTitle, item.req, item.reqTitle, item.inputs, item.expected].join(" ").toLowerCase().includes(query)),
  );
  const pageCount = Math.max(1, Math.ceil(matching.length / PAGE_SIZE));
  const currentPage = Math.min(page, pageCount);
  const start = (currentPage - 1) * PAGE_SIZE;
  const selected = allCases.find((item) => item.id === selection?.id);
  const validCases = allCases.length > 0 && allCases.every((item) => item.expected?.trim() && item.steps?.length && item.steps.every((step) => step?.trim()));
  const clearFilters = () => { setSearch(""); setRequirement(""); setType(""); setPage(1); };

  return (
    <div className="mx-auto w-full min-w-0 max-w-[1500px]">
      <article className="card min-w-0 overflow-hidden">
        <PageHeader eyebrow="Test Cases" title="Test cases" subtitle="Review the scenarios, test steps and expected results."
          stats={[{ label: "Test cases", value: allCases.length }, { label: "Scenarios", value: scenarios.length }, { label: "Requirements", value: requirementOptions.length }]}
          approvalStatus={state.locked ? "approved" : "draft"} approvalLabel={state.locked ? "Approved" : "Draft"}
          approvalVersion={testCasesScreen.version} approvalAt={state.lockedAt} system={system} />

        {running ? (
          <div className="flex min-h-40 items-center justify-center gap-3 px-4 py-8 text-[13px] text-ink-2" role="status" aria-live="polite">
            <span className="spinner" aria-hidden="true" /> Preparing test cases…
          </div>
        ) : (
          <>
            <div className="grid gap-3 border-b border-line p-4 sm:p-6 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)_minmax(0,0.7fr)]">
              <label className="relative min-w-0">
                <span className="sr-only">Search test cases</span>
                <MagnifyingGlassIcon className="pointer-events-none absolute top-3 left-3 h-4 w-4 text-ink-3" aria-hidden="true" {...ICON} />
                <input type="search" value={search} onChange={(event) => { setSearch(event.target.value); setPage(1); }} placeholder="Search cases, scenarios or expected results…" className="field w-full min-w-0 pl-9" />
              </label>
              <Dropdown
                field full ariaLabel="Filter by requirement"
                label={requirement ? `${requirement} · ${titles.get(requirement) ?? requirement}` : "All requirements"}
                selected={requirement}
                items={[{ id: "", label: "All requirements" }, ...requirementOptions.map((code) => ({ id: code, label: `${code} · ${titles.get(code) ?? code}` }))]
                  .map((item) => ({ ...item, onSelect: () => { setRequirement(item.id); setPage(1); } }))}
              />
              <Dropdown
                field full ariaLabel="Filter by case type"
                label={caseTypes.find((item) => item.id === type)?.label ?? "All types"}
                selected={type}
                items={[{ id: "", label: "All types" }, ...caseTypes.map((item) => ({ id: item.id, label: item.label }))]
                  .map((item) => ({ ...item, onSelect: () => { setType(item.id); setPage(1); } }))}
              />
            </div>
            <div aria-label="Test cases">
              <div className="hidden grid-cols-[minmax(0,1fr)_130px_120px_16px] gap-4 border-b border-line bg-n-25 px-6 py-3 text-[11px] font-semibold tracking-[0.04em] text-ink-3 uppercase md:grid" aria-hidden="true">
                <span>Test case</span><span>Requirement</span><span>Type</span><span />
              </div>
              {matching.slice(start, start + PAGE_SIZE).map((item) => (
                <button type="button" key={item.id} onClick={(event) => setSelection({ id: item.id, trigger: event.currentTarget })}
                  aria-label={`${item.id}: ${item.scenarioTitle} — ${item.title}`}
                  className="grid w-full min-w-0 grid-cols-[minmax(0,1fr)_16px] items-center gap-x-3 gap-y-2 border-b border-line px-4 py-4 text-left transition-colors hover:bg-blue-25 sm:px-6 md:grid-cols-[minmax(0,1fr)_130px_120px_16px] md:gap-4">
                  <span className="min-w-0 [overflow-wrap:anywhere]">
                    <span className="block font-mono text-[11px] leading-5 text-blue-700">{item.id}</span>
                    <strong className="mt-0.5 block text-[13px] leading-5 font-semibold text-ink">{item.scenarioTitle}</strong>
                    <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{item.title}</span>
                  </span>
                  <span className="col-start-1 row-start-2 flex flex-wrap items-center gap-2 md:contents">
                    <span title={item.reqTitle} className="w-fit rounded-ctl border border-line bg-n-25 px-2 py-1 font-mono text-[11px] text-ink-2">{item.req}</span>
                    <span className="tag w-fit md:hidden" data-tone={item.tone}>{item.label}</span>
                  </span>
                  <span className="tag hidden w-fit md:inline-flex" data-tone={item.tone}>{item.label}</span>
                  <ChevronRightIcon className="col-start-2 row-start-1 h-4 w-4 text-ink-3 md:col-start-4" aria-hidden="true" {...ICON} />
                </button>
              ))}
              {matching.length === 0 && <div className="px-4 py-12 text-center sm:px-6">
                <h3 className="text-[15px] font-semibold text-ink">No matching test cases</h3>
                <p className="mt-2 text-[13px] text-ink-3">Try another search or clear your filters.</p>
                <button type="button" onClick={clearFilters} className="btn btn--secondary mt-4">Clear filters</button>
              </div>}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 text-[12px] text-ink-3 sm:px-6">
              <span role="status" aria-live="polite">{matching.length ? start + 1 : 0}–{Math.min(start + PAGE_SIZE, matching.length)} of {matching.length} cases</span>
              <div className="flex flex-wrap items-center gap-2">
                <button type="button" className="btn btn--secondary btn--sm" disabled={currentPage === 1} onClick={() => setPage(currentPage - 1)}>Previous</button>
                <span>Page {currentPage} of {pageCount}</span>
                <button type="button" className="btn btn--secondary btn--sm" disabled={currentPage === pageCount} onClick={() => setPage(currentPage + 1)}>Next</button>
              </div>
            </div>
          </>
        )}
        <footer className="flex flex-wrap items-center justify-end gap-2 px-4 py-4 sm:px-6">
          {state.locked ? <span className="tag" data-tone="success">Approved</span> : <>
            <button type="button" className="btn btn--secondary" onClick={onRequestChanges}>Request changes</button>
            <button type="button" className="btn btn--approve" onClick={onApprove} disabled={running || !validCases}>Approve</button>
          </>}
        </footer>
      </article>
      {selected && <CaseDetails key={selected.id} item={selected} system={system} returnFocus={selection.trigger} onClose={() => setSelection(null)} />}
    </div>
  );
}

export default function TestCases(props) {
  const [searchParams] = useSearchParams();
  const initialRequirement = searchParams.get("req") ?? "";
  return <TestCasesPage key={`${props.system.id}:${initialRequirement}`} {...props} initialRequirement={initialRequirement} />;
}
