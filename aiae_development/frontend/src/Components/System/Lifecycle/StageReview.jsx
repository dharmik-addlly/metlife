import { useEffect, useState } from "react";
import Dropdown from "../../../util/Dropdown";
import { ArrowUpRightIcon, CheckCircleIcon, ClockIcon, XCircleIcon } from "@heroicons/react/24/outline";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import StatusIndicator from "../../../util/StatusIndicator";
import Drawer from "../../../util/Drawer";
import InfoButton from "../../../util/InfoButton";
import { LoaderStatus } from "../../../util/Loader";
import { titleizeKey } from "../../../features/systems/systemMappers";
import { getErrorMessage } from "../../../features/auth/authUtils";
import { SettingsPanel, SettingsTable } from "../../settings/SettingsPanel";

function Table({ label, columns, rows, noun = "rows" }) {
  return (
    <BoundedTable resetKey={label} noun={noun}>
      <SettingsTable ariaLabel={label} head={columns}>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-line align-top last:border-0 hover:bg-blue-25">
              {row.map((value, column) => (
                <td key={column} className={`px-5 py-3 text-[13px] leading-5 text-ink-2 ${/^(id|.*_id|email|.*_at)$/i.test(columns[column]) ? "whitespace-nowrap" : ""}`}>{typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}</td>
              ))}
            </tr>
          ))}
      </SettingsTable>
    </BoundedTable>
  );
}

export function SourceSelection({ files, loading, initialIds, selectedIds, onSelectionChange, editable, busy, onFiles }) {
  const ready = files.filter((file) => file.guardrail === "passed");
  const chosen = selectedIds ?? initialIds ?? ready.map((file) => file.id);
  const shown = editable ? files : initialIds ? files.filter((file) => initialIds.includes(file.id)) : files;
  return (
    <section className="card overflow-hidden" aria-label="Source files">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <h3 className="text-sm font-semibold">Source files</h3>
        <div className="flex min-w-0 flex-wrap items-center gap-2"><button type="button" className="btn btn--secondary" onClick={onFiles}>Open files</button><LifecycleActions /></div>
      </header>
      {loading ? <div className="p-5"><LoaderStatus title="Loading source files…" /></div>
        : shown.length === 0 ? <p className="hint px-5 py-4">Add a source file to start field mapping.</p>
          : <ul className="divide-y divide-line">
            {shown.map((file) => (
              <li key={file.id}>
                <label className="flex items-center gap-3 px-5 py-3">
                  {editable && <input type="checkbox" className="check shrink-0" checked={chosen.includes(file.id)}
                    disabled={busy || file.guardrail !== "passed"}
                    onChange={(event) => onSelectionChange(event.target.checked
                      ? [...chosen, file.id] : chosen.filter((id) => id !== file.id))} />}
                  <span className="min-w-0">
                    <span className="block break-words text-sm font-medium">{file.name}</span>
                    <span className="hint">{file.sourceType} · {file.size}{file.guardrail !== "passed" && " · Unavailable"}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>}
    </section>
  );
}

export function DatasetReview({ value }) {
  const [tableId, setTableId] = useState(value.tables[0]?.entity_id ?? "");
  const table = value.tables.find((item) => item.entity_id === tableId) ?? value.tables[0];
  if (!table) return null;
  const recordCount = value.tables.reduce((total, item) => total + item.rows.length, 0);
  return (
    <SettingsPanel title={value.title}
      description={`${recordCount} ${recordCount === 1 ? "record" : "records"} · ${titleizeKey(value.origin)}`}
      className="[&>div:first-child>div:last-child]:max-w-full"
      footer={table.record_count_rationale}
      actions={<div className="flex min-w-0 flex-wrap items-center gap-2">
          <Dropdown field ariaLabel="Dataset entity" selected={table.entity_id}
            label={`${table.entity_id} · ${table.rows.length} ${table.rows.length === 1 ? "record" : "records"}`}
            items={value.tables.map((item) => ({ id: item.entity_id, label: `${item.entity_id} · ${item.rows.length} ${item.rows.length === 1 ? "record" : "records"}`,
              onSelect: () => setTableId(item.entity_id) }))} />
        <LifecycleActions /></div>}>
      <Table label={table.entity_id} columns={table.columns} rows={table.rows} noun="records" />
    </SettingsPanel>
  );
}

export function TaskReview({ tasks, summary, openDecisions = [], build = false, linkedTaskId, onRequestChanges, initialTaskId, onEdit, editDisabled }) {
  const [selectedId, setSelectedId] = useState(initialTaskId);
  const [showDecisions, setShowDecisions] = useState(false);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const selected = tasks.find((task) => task.task_id === selectedId);
  const editing = draft?.taskId === selectedId && draft;
  const validDraft = editing && draft.title.trim() && draft.description.trim() &&
    (draft.title.trim() !== selected?.title || draft.description.trim() !== selected?.description);
  useEffect(() => {
    if (!initialTaskId) return;
    const timer = setTimeout(() => {
      setShowDecisions(false);
      setSelectedId(initialTaskId);
    }, 0);
    return () => clearTimeout(timer);
  }, [initialTaskId]);
  const needsReview = tasks.filter((task) =>
    task.readiness === "blocked" || task.blockers?.length,
  );
  const close = () => {
    setDraft(null);
    setSelectedId(null);
  };
  const openTask = (taskId) => {
    setShowDecisions(false);
    setSelectedId(taskId);
  };
  const save = async (event) => {
    event.preventDefault();
    const title = draft.title.trim();
    const description = draft.description.trim();
    if (!validDraft || saving || editDisabled) return;
    setSaving(true);
    setError("");
    try {
      await onEdit(selectedId, { title, description });
      setDraft(null);
      setNotice(`${selectedId} was updated. The new plan version is ready for review.`);
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not save the task."));
    } finally {
      setSaving(false);
    }
  };
  const reviewStatus = needsReview.length > 0 && <StatusIndicator status="blocked"
    label={`${needsReview.length} ${needsReview.length === 1 ? "task needs" : "tasks need"} review`} />;
  const decisionsAction = openDecisions.length > 0 && <button type="button" className="btn btn--secondary"
    aria-haspopup="dialog" aria-expanded={showDecisions} onClick={() => {
      close();
      setShowDecisions(true);
    }}>
    Open decisions <span className="tag tabular-nums">{openDecisions.length}</span>
  </button>;
  return (
    <section>
      {build && <div className="flex min-w-0 flex-wrap items-center justify-between gap-3"><div className="flex flex-wrap items-center gap-3"><p className="hint">{tasks.length} build tasks</p>{reviewStatus}</div><div className="flex min-w-0 flex-wrap items-center gap-2">{decisionsAction}<LifecycleActions /></div></div>}
      {notice && !selected && <p className="banner mt-3" data-tone="success" role="status">{notice}</p>}
      {build && summary && <p className="hint mt-2">{summary}</p>}
      {build ? <div className="mt-4 grid gap-4 xl:grid-cols-2">
        {tasks.map((task) => (
          <button type="button" className="card p-5 text-left hover:border-primary" key={task.task_id}
            onClick={() => openTask(task.task_id)}>
            <div className="flex items-center justify-between gap-2">
              <span className="tag font-mono" data-tone="info">{task.task_id}</span>
              {task.readiness && <StatusIndicator className="ml-auto" status={task.readiness} label={titleizeKey(task.readiness)}
                tone={task.readiness === "ready" ? "success" : task.readiness === "blocked" ? "warning" : "info"} />}
              <ArrowUpRightIcon className="h-4 w-4 text-ink-3" aria-hidden="true" />
            </div>
            <h3 className="mt-3 font-semibold">{task.title ?? task.task_id}</h3>
            {task.description && <p className="mt-2 line-clamp-2 text-sm leading-6 text-ink-2">{task.description}</p>}
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
              {task.requirement_ids.map((id) => <span className="tag" key={id}>{id}</span>)}
              {task.depends_on && <p className="hint ml-auto">{task.depends_on.length ? `After ${task.depends_on.join(", ")}` : "No dependencies"}</p>}
              {task.status && <span className="tag ml-auto">{titleizeKey(task.status)}</span>}
            </div>
          </button>
        ))}
      </div> : <SettingsPanel title="Implementation plan" className="[&_thead_th:last-child]:text-right [&>div:first-child>div:last-child]:max-w-full [&>div:first-child>div:last-child]:flex-wrap"
        description={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="inline-flex items-center gap-1.5">{tasks.length} implementation {tasks.length === 1 ? "task" : "tasks"}{summary && <InfoButton title="Implementation plan summary" what={summary} openOnHover />}</span>{reviewStatus}</span>}
        actions={<>{decisionsAction}<LifecycleActions /></>}>
        <BoundedTable noun="tasks"><SettingsTable head={["Task", "Readiness", "Requirements", "Dependencies", "Actions"]}>
          {tasks.map((task) => (
            <tr key={task.task_id} className="border-b border-line last:border-0 hover:bg-blue-25">
              <th scope="row" className="px-5 py-3 text-left">
                <p className="text-[14px] leading-5 font-semibold text-ink">{task.title}</p>
                <span className="mt-1 block font-mono text-[12px] leading-4 font-normal text-ink-3">{task.task_id}</span>
              </th>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.readiness ? <StatusIndicator status={task.readiness} label={titleizeKey(task.readiness)}
                tone={task.readiness === "ready" ? "success" : task.readiness === "blocked" ? "warning" : "info"} /> : "—"}</td>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.requirement_ids.length ? <div className="flex flex-wrap gap-1">
                {task.requirement_ids.map((id) => <span className="tag" key={id}>{id}</span>)}
              </div> : "—"}</td>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.depends_on?.length ? <div className="flex flex-wrap gap-1">{task.depends_on.map((id) => <span key={id} className="tag font-mono">{id}</span>)}</div> : "—"}</td>
              <td className="px-5 py-3 text-right"><button type="button" className="btn btn--secondary btn--sm whitespace-nowrap" aria-label={`View details for ${task.task_id}`}
                onClick={() => openTask(task.task_id)}>View details</button></td>
            </tr>
          ))}
        </SettingsTable></BoundedTable>
      </SettingsPanel>}
      {showDecisions && openDecisions.length > 0 && <Drawer title="Open decisions"
        description={`${openDecisions.length} ${openDecisions.length === 1 ? "decision" : "decisions"}`} onClose={() => setShowDecisions(false)}>
        <ol className="divide-y divide-line overflow-hidden rounded-card border border-line bg-surface">
          {openDecisions.map((decision, index) => <li key={index} className="flex items-start gap-3 px-4 py-4">
            <span aria-hidden="true" className="flex h-6 min-w-6 shrink-0 items-center justify-center rounded-ctl border border-line bg-n-25 px-1 text-xs font-medium tabular-nums text-ink-3">{index + 1}</span>
            <p className="min-w-0 whitespace-pre-wrap break-words text-[13px] leading-6 text-ink-2">{decision}</p>
          </li>)}
        </ol>
      </Drawer>}
      {selected && !showDecisions && <Drawer title="Task details" description={selected.task_id} onClose={close}
        besidePanel={linkedTaskId === selected.task_id}
        footer={editing ? <>
          <button type="button" className="btn btn--secondary" disabled={saving} onClick={() => setDraft(null)}>Cancel</button>
          <button type="submit" form="implementation-task-edit" className="btn btn--primary"
            disabled={!validDraft || saving || editDisabled}>{saving ? "Saving…" : "Save task"}</button>
        </> : <>
          {onEdit && !linkedTaskId && <button type="button" className="btn btn--secondary" disabled={saving || editDisabled}
            onClick={() => {
              setError("");
              setNotice("");
              setDraft({ taskId: selectedId, title: selected.title, description: selected.description });
            }}>Edit task</button>}
          {onRequestChanges && !linkedTaskId && <button type="button" className="btn btn--secondary" disabled={saving}
            onClick={() => onRequestChanges(selected)}>Request changes</button>}
        </>}>
        {editing ? <form id="implementation-task-edit" className="space-y-4" onSubmit={save}>
          <label className="block text-sm font-semibold">Task title
            <input className="field mt-1 w-full" required maxLength={240} value={draft.title} disabled={saving}
              onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
          </label>
          <label className="block text-sm font-semibold">Description
            <textarea className="field mt-1 min-h-32 w-full" required maxLength={10000} value={draft.description} disabled={saving}
              onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
          </label>
          <p className="hint">Saving creates a plan version for review.</p>
          {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
        </form> : <>
          <h3 className="text-lg font-semibold">{selected.title}</h3>
          <p className="mt-3 whitespace-pre-wrap text-sm leading-6 text-ink-2">{selected.description ?? selected.explanation}</p>
          {notice && <p className="mt-3 text-sm text-success-700" role="status">{notice}</p>}
        </>}
        {[...(selected.blockers ?? []), ...(selected.open_decisions ?? [])].length > 0 && <>
          <h4 className="mt-5 font-semibold">Open decisions and blockers</h4>
          <ul className="mt-2 list-disc space-y-2 pl-5 text-sm text-ink-2">
            {[...new Set([...(selected.blockers ?? []), ...(selected.open_decisions ?? [])])].map((decision) => (
              <li key={decision}>{decision}</li>
            ))}
          </ul>
        </>}
        {selected.acceptance_criteria?.length > 0 && <>
          <h4 className="mt-5 font-semibold">Acceptance criteria</h4>
          <ul className="mt-2 list-disc space-y-2 pl-5 text-sm text-ink-2">
            {selected.acceptance_criteria.map((criterion, index) => <li key={index}>{criterion}</li>)}
          </ul>
        </>}
        {selected.paths?.length > 0 && <>
          <h4 className="mt-5 font-semibold">Source files</h4>
          <ul className="mt-2 space-y-2 font-mono text-sm text-ink-2">
            {selected.paths.map((path) => <li key={path}>{path}</li>)}
          </ul>
        </>}
      </Drawer>}
    </section>
  );
}

export function FinalTestReview({ value }) {
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const selectedResult = selected?.automated_result ?? selected?.status;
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
    <section className="space-y-4">
      <section className="overflow-hidden rounded-card border border-line bg-surface" aria-label="Testing summary">
        <header className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
          <div>
            <h3 className="text-[15px] font-semibold leading-5 text-ink">{value.passed ? "Application tests passed" : "Application tests need attention"}</h3>
            <p className="mt-1 text-[13px] leading-5 text-ink-3">{value.passed_cases} of {value.cases.length} checks passed.</p>
          </div>
          <StatusIndicator status={value.passed ? "passed" : "needs-attention"}
            label={value.passed ? "Passed" : "Needs attention"} />
        </header>
        <dl className="grid divide-y divide-line border-t border-line sm:grid-cols-3 sm:divide-x sm:divide-y-0" aria-label="Test result totals">
          {totals.map(([count, label, Icon, tone]) => <div key={label} className="flex items-center gap-3 px-5 py-4">
            <Icon className={`h-4 w-4 shrink-0 ${tone}`} aria-hidden="true" />
            <dt className="order-last text-[13px] leading-5 text-ink-2">{label}</dt>
            <dd className="text-xl font-semibold leading-6 tabular-nums text-ink">{count}</dd>
          </div>)}
        </dl>
      </section>
      <SettingsPanel title="Test results"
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
          <SettingsTable ariaLabel="Application testing results" head={["Test case", "Requirements", "Result", "Actions"]}>
            {cases.map((item) => <tr key={item.test_id} className="border-b border-line last:border-0 hover:bg-blue-25">
              <th scope="row" className="px-5 py-3 text-left font-mono text-[13px] font-medium leading-5 text-ink">{item.test_id}</th>
              <td className="px-5 py-3 text-[13px] leading-5 text-ink-2">{item.requirement_ids?.join(", ") || "—"}</td>
              <td className="px-5 py-3">
                <StatusIndicator status={item.automated_result ?? item.status} label={titleizeKey(item.automated_result ?? item.status ?? "")}
                  tone={item.automated_result === "passed" ? "success" : item.automated_result === "failed" ? "danger" : undefined} />
              </td>
              <td className="px-5 py-3 text-right"><button type="button" className="btn btn--secondary btn--sm whitespace-nowrap"
                aria-label={`View details for ${item.test_id}`} onClick={() => setSelected(item)}>View details</button></td>
            </tr>)}
          </SettingsTable>
        </BoundedTable> : <p className="hint p-5" role="status">No results match these filters.</p>}
      </SettingsPanel>
      {selected && <Drawer title={`${selected.test_id} · Test details`} onClose={() => setSelected(null)}>
        <section className="overflow-hidden rounded-card border border-line bg-surface" aria-label="Test result">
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
          {selected.diagnostics?.length ? <div className="divide-y divide-line">
            {selected.diagnostics.map((detail, index) => <pre key={index}
              className="overflow-auto whitespace-pre-wrap break-words bg-n-25 px-4 py-4 font-mono text-xs leading-6 text-ink-2"><code>{detail.message}</code></pre>)}
          </div> : <p className="px-4 py-4 text-[13px] leading-5 text-ink-3">No diagnostics were recorded.</p>}
        </section>
      </Drawer>}
    </section>
  );
}
