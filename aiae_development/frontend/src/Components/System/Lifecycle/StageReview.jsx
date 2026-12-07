import { useEffect, useState } from "react";
import Dropdown from "../../../util/Dropdown";
import { ArrowUpRightIcon, CheckCircleIcon, ClockIcon, XCircleIcon } from "@heroicons/react/24/outline";
import ReviewTableFrame from "./ReviewTableFrame";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import StatusIndicator from "../../../util/StatusIndicator";
import Drawer from "../../../util/Drawer";
import { titleizeKey } from "../../../features/systems/systemMappers";
import { getErrorMessage } from "../../../features/auth/authUtils";

function Table({ label, columns, rows }) {
  return (
    <BoundedTable resetKey={label}>
      <table aria-label={label} className="w-full min-w-[760px] border-collapse text-left text-[13px]">
        <thead className="border-b border-line bg-n-25">
          <tr>{columns.map((title) => <th key={title} scope="col" className="eyebrow px-5 py-2.5 whitespace-nowrap">{title}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-line align-top last:border-0">
              {row.map((value, column) => (
                <td key={column} className="px-5 py-3">{typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </BoundedTable>
  );
}

export function SourceSelection({ files, loading, initialIds, editable, busy, onFiles, onStart }) {
  const [selection, setSelection] = useState(null);
  const ready = files.filter((file) => file.guardrail === "passed");
  const chosen = selection ?? initialIds ?? ready.map((file) => file.id);
  const selected = ready.filter((file) => chosen.includes(file.id));
  const shown = editable ? files : initialIds ? files.filter((file) => initialIds.includes(file.id)) : files;
  return (
    <section className="card overflow-hidden" aria-label="Source files">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-4">
        <h3 className="text-sm font-semibold">Source files</h3>
        <div className="flex min-w-0 flex-wrap items-center gap-2"><button type="button" className="btn btn--secondary" onClick={onFiles}>Open files</button><LifecycleActions /></div>
      </header>
      {loading ? <p className="hint px-5 py-4" role="status">Loading source files…</p>
        : shown.length === 0 ? <p className="hint px-5 py-4">Add a source file to start field mapping.</p>
          : <ul className="divide-y divide-line">
            {shown.map((file) => (
              <li key={file.id}>
                <label className="flex items-center gap-3 px-5 py-3">
                  {editable && <input type="checkbox" checked={chosen.includes(file.id)}
                    disabled={busy || file.guardrail !== "passed"}
                    onChange={(event) => setSelection(event.target.checked
                      ? [...chosen, file.id] : chosen.filter((id) => id !== file.id))} />}
                  <span className="min-w-0">
                    <span className="block break-words text-sm font-medium">{file.name}</span>
                    <span className="hint">{file.sourceType} · {file.size}{file.guardrail !== "passed" && " · Unavailable"}</span>
                  </span>
                </label>
              </li>
            ))}
          </ul>}
      {editable && <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4">
        <p className="hint" aria-live="polite">{selected.length} selected</p>
        <button type="button" className="btn btn--primary" disabled={loading || busy || selected.length === 0}
          onClick={() => onStart(selected.map((file) => file.id))}>{busy ? "Starting…" : "Start field mapping"}</button>
      </footer>}
    </section>
  );
}

export function DatasetReview({ value }) {
  const [tableId, setTableId] = useState(value.tables[0]?.entity_id ?? "");
  const table = value.tables.find((item) => item.entity_id === tableId) ?? value.tables[0];
  if (!table) return null;
  const recordCount = value.tables.reduce((total, item) => total + item.rows.length, 0);
  return (
    <section className="card">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-5">
        <div>
          <h3 className="font-semibold">{value.title}</h3>
          <p className="hint mt-1">{value.tables.length} tables · {recordCount} records · {titleizeKey(value.origin)}</p>
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-2"><label className="flex items-center gap-2 text-[13px]">
          Table
          <Dropdown field ariaLabel="Table" selected={table.entity_id}
            label={`${table.entity_id} · ${table.rows.length} rows`}
            items={value.tables.map((item) => ({ id: item.entity_id, label: `${item.entity_id} · ${item.rows.length} rows`,
              onSelect: () => setTableId(item.entity_id) }))} />
        </label><LifecycleActions /></div>
      </div>
      <Table label={table.entity_id} columns={table.columns} rows={table.rows} />
      {table.record_count_rationale && <p className="hint border-t border-line p-4">{table.record_count_rationale}</p>}
    </section>
  );
}

export function TaskReview({ tasks, summary, openDecisions = [], build = false, linkedTaskId, onRequestChanges, initialTaskId, onEdit, editDisabled }) {
  const [selectedId, setSelectedId] = useState(initialTaskId);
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
    const timer = setTimeout(() => setSelectedId(initialTaskId), 0);
    return () => clearTimeout(timer);
  }, [initialTaskId]);
  const needsReview = tasks.filter((task) =>
    task.readiness === "blocked" || task.blockers?.length,
  );
  const close = () => {
    setDraft(null);
    setSelectedId(null);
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
  return (
    <section>
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-3"><p className="hint">{tasks.length} {build ? "build" : "implementation"} tasks</p><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions /></div></div>
      {notice && !selected && <p className="banner mt-3" data-tone="success" role="status">{notice}</p>}
      {summary && <p className="hint mt-2">{summary}</p>}
      {(openDecisions.length > 0 || needsReview.length > 0) && (
        <section className="banner mt-4" data-tone={needsReview.length > 0 ? "warning" : "info"} aria-labelledby="implementation-decisions">
          <h3 id="implementation-decisions" className="text-sm font-semibold">
            {needsReview.length > 0 ? "Tasks with blockers" : "Open decisions"}
          </h3>
          {needsReview.length > 0 && <p className="mt-1 text-[13px] text-ink-2">
            {needsReview.length} {needsReview.length === 1 ? "task needs" : "tasks need"} review.
          </p>}
          <ul className="mt-2 list-disc space-y-1 pl-5 text-[13px] leading-5 text-ink-2">
            {openDecisions.map((decision, index) => <li key={index}>{decision}</li>)}
          </ul>
        </section>
      )}
      {build ? <div className="mt-4 grid gap-4 xl:grid-cols-2">
        {tasks.map((task) => (
          <button type="button" className="card p-5 text-left hover:border-primary" key={task.task_id}
            onClick={() => setSelectedId(task.task_id)}>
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
      </div> : <div className="mt-4">
        <ReviewTableFrame columns={["Task", "Readiness", "Requirements", "Dependencies", "Actions"]}>
          {tasks.map((task) => (
            <tr key={task.task_id} className="border-b border-line last:border-0">
              <th scope="row" className="text-left">
                <span className="tag font-mono">{task.task_id}</span>
                <p className="mt-1 text-[13px] font-semibold text-ink">{task.title}</p>
              </th>
              <td>{task.readiness ? <StatusIndicator status={task.readiness} label={titleizeKey(task.readiness)}
                tone={task.readiness === "ready" ? "success" : task.readiness === "blocked" ? "warning" : "info"} /> : "—"}</td>
              <td>{task.requirement_ids.length ? <div className="flex flex-wrap gap-1">
                {task.requirement_ids.map((id) => <span className="tag" key={id}>{id}</span>)}
              </div> : "—"}</td>
              <td>{task.depends_on?.length ? task.depends_on.join(", ") : "—"}</td>
              <td><button type="button" className="btn btn--secondary btn--sm whitespace-nowrap"
                onClick={() => setSelectedId(task.task_id)}>View details<span className="sr-only"> for {task.task_id}</span></button></td>
            </tr>
          ))}
        </ReviewTableFrame>
      </div>}
      {selected && <Drawer title="Task details" description={selected.task_id} onClose={close}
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
      <div className="banner" data-tone={value.passed ? "success" : "danger"}>
        <h3 className="text-base font-semibold">{value.passed ? "Application tests passed" : "Application tests need attention"}</h3>
        <p className="hint mt-1">{value.passed_cases} of {value.cases.length} checks passed.</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3" aria-label="Test result totals">
        {totals.map(([count, label, Icon, tone]) => <div key={label} className="card flex items-center gap-3 p-4">
          <Icon className={`h-5 w-5 shrink-0 ${tone}`} aria-hidden="true" />
          <strong className="text-xl tabular-nums">{count}</strong><span className="hint">{label}</span>
        </div>)}
      </div>
      <div className="card overflow-hidden">
        <header className="flex flex-wrap items-end justify-between gap-3 p-5">
          <h3 className="text-base font-semibold">Test results</h3>
          <div className="flex min-w-0 flex-wrap items-end gap-3">
            <label className="text-xs font-medium">Search
              <input type="search" className="field mt-1 block" placeholder="Test or requirement" value={search} onChange={(event) => setSearch(event.target.value)} />
            </label>
            <label className="text-xs font-medium">Status
              <div className="mt-1"><Dropdown field ariaLabel="Status" selected={status}
                label={status ? titleizeKey(status) : "All results"}
                items={[["", "All results"], ["passed", "Passed"], ["failed", "Failed"], ["not_run", "Not run"], ["skipped", "Skipped"]]
                  .map(([id, label]) => ({ id, label, onSelect: () => setStatus(id) }))} /></div>
            </label>
            <LifecycleActions />
          </div>
        </header>
        {cases.length ? <Table label="Application testing results" columns={["Test case", "Requirements", "Result", "Details"]}
          rows={cases.map((item) => [
            item.test_id,
            item.requirement_ids?.join(", "),
            <StatusIndicator status={item.automated_result ?? item.status} label={titleizeKey(item.automated_result ?? item.status ?? "")}
              tone={item.automated_result === "passed" ? "success" : item.automated_result === "failed" ? "danger" : undefined} />,
            <button type="button" className="link" onClick={() => setSelected(item)}>View<span className="sr-only"> {item.test_id}</span></button>,
          ])} /> : <p className="hint border-t border-line p-5" role="status">No results match these filters.</p>}
      </div>
      {selected && <Drawer title={`${selected.test_id} · Test details`} onClose={() => setSelected(null)}>
        <p className="text-sm font-medium">{titleizeKey(selected.automated_result)}</p>
        <p className="hint mt-2 break-words">{selected.test_name}</p>
        {(selected.diagnostics ?? []).map((detail, index) => <pre key={index}
          className="mt-3 whitespace-pre-wrap break-words rounded-ctl bg-n-25 p-4 text-xs">{detail.message}</pre>)}
      </Drawer>}
    </section>
  );
}
