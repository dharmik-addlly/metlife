import PreviewButton from "../../../../util/PreviewButton.jsx";
import { useState } from "react";
import Dropdown from "../../../../util/Dropdown.jsx";
import { CheckCircleIcon, ClockIcon, XCircleIcon } from "@heroicons/react/24/outline";
import BoundedTable from "../Shared/BoundedTable.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import StatusIndicator from "../../../../util/StatusIndicator.jsx";
import Drawer from "../../../../util/Drawer.jsx";
import { titleizeKey } from "../../../../features/systems/systemMappers.js";
import { SettingsPanel, SettingsTable } from "../../../settings/SettingsPanel.jsx";

export function FinalTestReview({ value }) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const selectedResult = selected?.automated_result ?? selected?.status;
  const deferredCount = value.cases.filter((item) => item.deferred_reason).length;
  const query = search.trim().toLowerCase();
  const cases = value.cases.filter((item) =>
    (!status || item.automated_result === status) &&
    [item.test_id, item.test_name, ...(item.requirement_ids ?? [])].some((term) => term?.toLowerCase().includes(query)));
  const totals = [
    [value.passed_cases, "Passed", CheckCircleIcon, "text-success-700"],
    [value.failed_cases, "Failed", XCircleIcon, "text-danger-700"],
    [value.not_run_cases + (value.skipped_cases ?? 0), "Not run or skipped", ClockIcon, "text-ink-3"],
  ];
  return (
    <section className="space-y-3">
      <section className="overflow-hidden rounded-card border border-line bg-panel" aria-label="Testing summary">
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 py-3">
          <div>
            <h3 className="type-section-title">{value.passed ? "Application tests passed" : "Application tests need attention"}</h3>
            <p className="type-subtitle mt-1 text-ink-3">
              {value.passed_cases} of {value.cases.length - deferredCount} checks passed.
              {deferredCount > 0 && ` ${deferredCount} ${deferredCount === 1 ? "check remains" : "checks remain"} on hold.`}
            </p>
          </div>
          <StatusIndicator status={value.passed ? "passed" : "needs-attention"}
            label={value.passed ? "Passed" : "Needs attention"} />
        </header>
        {value.unexpected_tests?.length > 0 && <div className="border-t border-line px-4 py-3" role="alert">
          <p className="font-semibold text-danger-700">QA approval is blocked by results outside the approved suite.</p>
          <ul className="mt-1 list-disc pl-5 font-mono text-sm text-ink-2">
            {value.unexpected_tests.map((name) => <li key={name}>{name}</li>)}
          </ul>
        </div>}
        <dl className="grid grid-cols-3 divide-x divide-line border-t border-line" aria-label="Test result totals">
          {totals.map(([count, label, Icon, tone]) => <div key={label} className="flex flex-col items-start gap-1 px-3 py-3 sm:flex-row sm:items-center sm:gap-3 sm:px-4">
            <Icon className={`h-4 w-4 shrink-0 ${tone}`} aria-hidden="true" />
            <dt className="order-last text-[13px] leading-5 text-ink-2">{label}</dt>
            <dd className="text-xl font-semibold leading-6 tabular-nums text-ink">{count}</dd>
          </div>)}
        </dl>
      </section>
      <SettingsPanel title="Regression results"
        className="[&_thead_th:last-child]:text-right [&>div:first-child>div:last-child]:max-w-full [&>div:first-child>div:last-child]:flex-wrap"
        actions={<>
          <label className="text-xs font-medium text-ink-2">Search
            <input type="search" className="field mt-1 block w-full sm:w-60" placeholder="Test or requirement" value={search} onChange={(event) => setSearch(event.target.value)} />
          </label>
          <div>
            <span className="mb-1 block text-xs font-medium text-ink-2">Status</span>
            <Dropdown field ariaLabel="Status" selected={status}
              label={status ? titleizeKey(status) : "All results"}
              items={[["", "All results"], ["passed", "Passed"], ["failed", "Failed"], ["not_run", "Not run"], ["skipped", "Skipped"]]
                .map(([id, label]) => ({ id, label, onSelect: () => setStatus(id) }))} />
          </div>
          <div className="self-end"><LifecycleActions /></div>
        </>}>
        {cases.length ? <BoundedTable resetKey={`${status}:${query}`} noun="results">
          <SettingsTable ariaLabel="Regression test results" head={["Test case", "Requirements", "Result", "Actions"]}>
            {cases.map((item) => <tr key={item.test_id} className="border-b border-line last:border-0 hover:bg-blue-25">
              <th scope="row" className="px-5 py-3 text-left font-mono text-[13px] font-medium leading-5 text-ink">{item.test_id}</th>
              <td className="px-5 py-3 text-[13px] leading-5 text-ink-2">{item.requirement_ids?.join(", ") || "—"}</td>
              <td className="px-5 py-3">
                <StatusIndicator status={item.automated_result ?? item.status} label={titleizeKey(item.automated_result ?? item.status ?? "")}
                  tone={item.automated_result === "passed" ? "success" : item.automated_result === "failed" ? "danger" : undefined} />
              </td>
              <td className="px-5 py-3 text-right"><PreviewButton label="View details" name={item.test_id} ariaLabel={`View details for ${item.test_id}`} onClick={() => setSelected(item)} /></td>
            </tr>)}
          </SettingsTable>
        </BoundedTable> : <p className="hint p-5" role="status">No results match these filters.</p>}
      </SettingsPanel>
      {selected && <Drawer title={`${selected.test_id} · Test details`} onClose={() => setSelected(null)}>
        <section className="overflow-hidden rounded-card border border-line bg-panel" aria-label="Test result">
          <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-3">
            <h3 className="text-sm font-semibold text-ink">Result</h3>
            <StatusIndicator status={selectedResult} label={titleizeKey(selectedResult ?? "Unknown")}
              tone={selectedResult === "failed" ? "danger" : selectedResult === "passed" ? "success" : "neutral"} />
          </div>
          <dl className="space-y-4 px-4 py-4">
            <div>
              <dt className="eyebrow">Test name</dt>
              <dd className="mt-1.5 break-words font-mono text-xs leading-5 text-ink-2">{selected.test_name || "—"}</dd>
            </div>
            <div>
              <dt className="eyebrow">Requirements</dt>
              <dd className="mt-1.5 flex flex-wrap gap-1.5 text-[13px] text-ink-2">
                {selected.requirement_ids?.length ? selected.requirement_ids.map((id) => <span key={id} className="tag font-mono">{id}</span>) : "—"}
              </dd>
            </div>
          </dl>
        </section>
        <section className={`mt-5 overflow-hidden rounded-card border ${selectedResult === "failed" ? "border-danger-200" : "border-line"}`}
          aria-label={selectedResult === "failed" ? "Failure diagnostics" : "Diagnostics"}>
          <h3 className={`flex items-center gap-2 border-b px-4 py-3 text-sm font-semibold ${selectedResult === "failed" ? "border-danger-200 text-danger-700" : "border-line text-ink"}`}>
            {selectedResult === "failed" && <XCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" />}
            {selectedResult === "failed" ? "Failure diagnostics" : "Diagnostics"}
          </h3>
          {selected.deferred_reason ? <p className="type-subtitle px-4 py-4 text-ink-3">
            {selected.deferred_reason}
          </p> : selected.diagnostics?.length ? <div className="divide-y divide-line">
            {selected.diagnostics.map((detail, index) => <pre key={index}
              className="overflow-auto whitespace-pre-wrap break-words bg-n-25 px-4 py-4 font-mono text-xs leading-6 text-ink-2"><code>{detail.message}</code></pre>)}
          </div> : <p className="type-subtitle px-4 py-4 text-ink-3">No diagnostics were recorded.</p>}
        </section>
      </Drawer>}
    </section>
  );
}
