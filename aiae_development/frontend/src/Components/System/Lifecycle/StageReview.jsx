import PreviewButton from "../../../util/PreviewButton";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ProjectFileUpload from "../ProjectFileUpload";
import Dropdown from "../../../util/Dropdown";
import { ArrowUpTrayIcon, DocumentIcon, TableCellsIcon, ArrowUpRightIcon, CheckCircleIcon, ClockIcon, XCircleIcon } from "@heroicons/react/24/outline";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import RequestChangesButton, { RequestChangesIcon } from "./RequestChangesButton";
import StatusIndicator from "../../../util/StatusIndicator";
import Drawer from "../../../util/Drawer";
import InfoButton from "../../../util/InfoButton";
import { LoaderStatus } from "../../../util/Loader";
import { titleizeKey } from "../../../features/systems/systemMappers";
import { getErrorMessage } from "../../../features/auth/authUtils";
import { SettingsPanel, SettingsTable } from "../../settings/SettingsPanel";

function Table({ label, resetKey = label, columns, rows, noun = "rows", fillViewport = false, footer, primaryColumn, rowActions }) {
  return (
    <BoundedTable resetKey={resetKey} noun={noun} fillViewport={fillViewport} footer={footer}>
      <SettingsTable ariaLabel={label} head={rowActions ? [...columns, "Changes"] : columns}>
          {rows.map((row, index) => (
            <tr key={index} className="border-b border-line align-top last:border-0 hover:bg-blue-25">
              {row.map((value, column) => {
                const primary = column === primaryColumn;
                const identifier = /^(id|.*_id)$/i.test(columns[column]);
                const Cell = primary ? "th" : "td";
                const typography = primary ? "text-[14px] leading-5 font-semibold text-ink"
                  : identifier ? "font-mono text-[12px] leading-4 font-normal text-ink-3" : "text-ui font-normal text-ink-2";
                return <Cell key={column} scope={primary ? "row" : undefined}
                  className={`px-5 py-3 text-left ${typography} ${/^(id|.*_id|email|.*_at)$/i.test(columns[column]) ? "whitespace-nowrap" : ""}`}>
                  {typeof value === "boolean" ? (value ? "Yes" : "No") : value ?? "—"}
                </Cell>;
              })}
              {rowActions && <td className="px-3 py-2">{rowActions(index)}</td>}
            </tr>
          ))}
      </SettingsTable>
    </BoundedTable>
  );
}

export function SourceSelection({ system, files, loading, initialIds, historical, canUpload, editable, busy, onOpenFile, onStartMapping, mappingUrl }) {
  const picker = useRef(null);
  const [selection, setSelection] = useState(null);
  const [queue, setQueue] = useState({ count: 0, uploading: false });
  const reportQueue = useCallback((count, uploading) => setQueue({ count, uploading }), []);
  const currentFiles = historical ? files : files.filter((file) => !file.superseded);
  const ready = currentFiles.filter((file) => file.guardrail === "passed");
  const chosen = selection ?? initialIds ?? ready.map((file) => file.id);
  const shown = historical && initialIds ? files.filter((file) => initialIds.includes(file.id)) : currentFiles;
  const selectedIds = ready.filter((file) => chosen.includes(file.id)).map((file) => file.id);
  const waitingForFiles = selection?.some((id) => !files.some((file) => file.id === id));
  const includeUploaded = (file) => {
    if (editable && file?.id) setSelection((current) => [...new Set([...(current ?? selectedIds), file.id])]);
  };
  const allReady = shown.length > 0 && shown.every((file) => file.guardrail === "passed");
  const SummaryIcon = allReady ? CheckCircleIcon : DocumentIcon;
  return (
    <div className="flex min-h-0 min-w-0 flex-1 flex-col">
      <div data-lifecycle-scroll className="flex min-h-0 flex-1 flex-col overflow-y-auto px-4 py-3">
        <section className="flex min-w-0 grow shrink-0 flex-col overflow-hidden border border-line bg-panel" aria-labelledby="source-files-title">
          <div className="shrink-0 border-b border-line px-4 py-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 id="source-files-title" className="type-section-title">Sources and inputs</h3>
              {canUpload && <button type="button" className="btn btn--secondary btn--sm min-h-9"
                disabled={busy || queue.uploading} onClick={() => picker.current?.click()}>
                <ArrowUpTrayIcon className="h-4 w-4" aria-hidden="true" /> Add files
              </button>}
            </div>
            {canUpload && <ProjectFileUpload systemId={system.id} systemVersionId={system.workingVersionId}
              pickerRef={picker} onUploaded={includeUploaded} onQueueChange={reportQueue} />}
          </div>
          <div className="flex grow shrink-0 flex-col">
          {loading ? <div className="p-5"><LoaderStatus title="Loading source files…" /></div> : <>
            <SettingsTable ariaLabel="Source files" head={[...(editable ? ["Include"] : []), "Document name", "Category", "Size", ""]} minWidth={520}>
              {shown.map((file) => {
                const FileIcon = ["CSV", "XLSX", "XLS"].includes(file.type?.toUpperCase()) ? TableCellsIcon : DocumentIcon;
                const label = <>
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-line bg-n-25 text-ink-3" aria-hidden="true"><FileIcon className="h-4 w-4" /></span>
                  <span className="min-w-0"><span className="block text-[13px] font-medium leading-5 text-ink [overflow-wrap:anywhere]">{file.name}</span>
                    <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{file.type ? `${file.type} file` : "Document"}{file.guardrail !== "passed" && " · Unavailable"}{!editable && initialIds && !initialIds.includes(file.id) && " · Outside this mapping"}</span></span>
                </>;
                return <tr key={file.id} className="border-b border-line last:border-0 hover:bg-n-25">
                  {editable && <td className="px-4 py-3"><input type="checkbox" className="check" checked={chosen.includes(file.id)}
                    aria-label={`Include ${file.name}`} disabled={busy || queue.uploading || file.guardrail !== "passed"}
                    onChange={(event) => setSelection(event.target.checked ? [...selectedIds, file.id] : selectedIds.filter((id) => id !== file.id))} /></td>}
                  <td className="min-w-[200px]">{onOpenFile ? <button type="button" onClick={() => onOpenFile(file)}
                    className="flex w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-n-25" title={`Open ${file.name}`}>{label}</button>
                    : <span className="flex items-center gap-3 px-4 py-3">{label}</span>}</td>
                  <td className="px-4 py-3 text-[13px] leading-5 text-ink-2">{file.sourceType || "—"}</td>
                  <td className="px-4 py-3 whitespace-nowrap text-[12px] text-ink-3">{file.size || "—"}</td>
                  <td className="px-3 py-2">{onOpenFile && <PreviewButton name={file.name} onClick={() => onOpenFile(file)} />}</td>
                </tr>;
              })}
            </SettingsTable>
            <p className="type-caption mt-auto shrink-0 border-t border-line bg-n-25 px-4 py-2.5">{shown.length
              ? `Showing ${shown.length} of ${shown.length} ${shown.length === 1 ? "document" : "documents"}` : "Add a source file to start field mapping."}</p>
          </>}
          </div>
        </section>
      </div>
      <footer className="z-10 flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-surface px-4 py-3">
        <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-ui text-ink-2">
          <span className="inline-flex items-center gap-1.5">
            <SummaryIcon className={`h-4 w-4 shrink-0 ${allReady ? "text-success-600" : "text-primary-ink"}`} aria-hidden="true" />
            {editable ? "Choose files for field mapping" : "Source files for field mapping"}
          </span>
          <p className="type-caption" aria-live="polite">{loading ? "Loading source files…" : editable
            ? `${selectedIds.length} ${selectedIds.length === 1 ? "file" : "files"} selected. Only available files can be used for field mapping.`
            : "Review the input documents used for field mapping."}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {editable ? <button type="button" className="btn btn--primary"
            disabled={loading || busy || queue.count > 0 || waitingForFiles || !selectedIds.length}
            onClick={() => onStartMapping(selectedIds)}>{busy ? "Starting…" : "Start field mapping"}</button>
            : mappingUrl && <Link className="btn btn--primary" to={mappingUrl}>Open field mapping</Link>}
          <LifecycleActions />
        </div>
      </footer>
    </div>
  );
}

export function DatasetReview({ value, entities = [], onRequest }) {
  const [tableId, setTableId] = useState(value.tables[0]?.entity_id ?? "");
  const names = new Map(entities.map((entity) => [entity.entity_id, entity.name]));
  const tables = value.tables.map((item, index) => ({
    ...item,
    name: names.get(item.entity_id)?.trim() || `Table ${index + 1}`,
    recordLabel: `${item.rows.length} ${item.rows.length === 1 ? "record" : "records"}`,
  }));
  const table = tables.find((item) => item.entity_id === tableId) ?? tables[0];
  if (!table) return (
    <SettingsPanel title={value.title} description="No stored tables required" actions={<LifecycleActions />}>
      <p className="px-5 py-4 text-sm text-ink-2">The approved data design does not require stored records. Tests may still provide inputs when they run.</p>
    </SettingsPanel>
  );
  const recordCount = value.tables.reduce((total, item) => total + item.rows.length, 0);
  return (
    <SettingsPanel title={value.title}
      description={`${recordCount} ${recordCount === 1 ? "record" : "records"} · ${titleizeKey(value.origin)}`}
      className="[&>div:first-child>div:last-child]:max-w-full"
      actions={<div className="flex min-w-0 flex-wrap items-center gap-2">
          <div className="min-w-0 max-w-full">
            <Dropdown field align="end" width={360} ariaLabel={`Dataset table: ${table.name}, ${table.recordLabel}`}
              className="h-auto min-h-9 py-1.5 [&>span]:[overflow-wrap:anywhere] [&>span]:whitespace-normal"
              panelClassName="min-w-0! [&_.truncate]:[overflow-wrap:anywhere] [&_.truncate]:whitespace-normal"
              selected={table.entity_id} label={`${table.name} · ${table.recordLabel}`}
              items={tables.map((item) => ({ id: item.entity_id, label: `${item.name} · ${item.recordLabel}`,
                onSelect: () => setTableId(item.entity_id) }))} />
          </div>
        <LifecycleActions /></div>}>
      {value.scenario_coverage?.some((item) => item.seed_mode === "isolated") && <p className="border-b border-line px-5 py-3 text-ui text-ink-3">These records support separate test scenarios. Each scenario starts with its assigned records in a clean test environment.</p>}
      <Table label={table.name} resetKey={table.entity_id} columns={table.columns} rows={table.rows} noun="records" fillViewport
        rowActions={onRequest && ((index) => {
          const row = index + 1;
          const target = table.entity_id + "/" + row;
          const choose = (column) => onRequest({ id: column ? target + "/" + column : target,
            name: [table.name, "Row " + row, column].filter(Boolean).join(" · ") });
          return <Dropdown iconOnly label="Request changes" ariaLabel={"Request changes to row " + row}
            icon={RequestChangesIcon} align="end" width={240}
            items={[{ id: "whole-row", label: "Entire row", onSelect: () => choose() },
              ...table.columns.filter((name) => name && !name.includes("/")).map((name) =>
                ({ id: "column-" + name, label: name, onSelect: () => choose(name) }))]} />;
        })}
        primaryColumn={table.columns.findIndex((column) => /^(full_name|name|title|label|display_name)$/i.test(column))}
        footer={table.record_count_rationale && <p className="border-t border-line px-5 py-3.5 text-ui text-ink-3">{table.record_count_rationale}</p>} />
    </SettingsPanel>
  );
}

function taskDescriptionParts(task, build) {
  const description = task?.description ?? task?.explanation ?? "";
  return build ? [description] : description.split(/\n\s*\n/);
}

export function TaskReview({ tasks, summary, testDependencies = [], testCasesHref, build = false, linkedTaskId, onRequestChanges, initialTaskId, onEdit, editDisabled }) {
  const [selectedId, setSelectedId] = useState(initialTaskId);
  const [draft, setDraft] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const selected = tasks.find((task) => task.task_id === selectedId);
  const [overview, ...details] = taskDescriptionParts(selected, build);
  const editing = draft?.taskId === selectedId && draft;
  const validDraft = editing && draft.title.trim() && draft.title.length <= 240 && draft.description.trim() && draft.description.length <= 2000 &&
    (draft.title.trim() !== selected?.title || draft.description.trim() !== selected?.description);
  useEffect(() => {
    if (!initialTaskId) return;
    const timer = setTimeout(() => {
      setSelectedId(initialTaskId);
    }, 0);
    return () => clearTimeout(timer);
  }, [initialTaskId]);
  const needsReview = tasks.filter((task) =>
    task.readiness === "blocked" || task.blockers?.length,
  );
  const blockedIds = new Set(needsReview.map((task) => task.task_id));
  const close = () => {
    setDraft(null);
    setSelectedId(null);
  };
  const openTask = (taskId) => {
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
  return (
    <section>
      {build && <div className="flex min-w-0 flex-wrap items-center justify-between gap-3"><div className="flex flex-wrap items-center gap-3"><p className="hint">{tasks.length} build tasks</p>{reviewStatus}</div><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions /></div></div>}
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
            {task.description && <p className="type-paragraph mt-2 line-clamp-2">{task.description}</p>}
            <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-line pt-3">
              {task.requirement_ids.map((id) => <span className="tag" key={id}>{id}</span>)}
              {task.depends_on && <p className="hint ml-auto">{task.depends_on.length ? `After ${task.depends_on.join(", ")}` : "No dependencies"}</p>}
              {task.status && <span className="tag ml-auto">{titleizeKey(task.status)}</span>}
            </div>
          </button>
        ))}
      </div> : <SettingsPanel title="Implementation plan" className="[&_thead_th:last-child]:text-right [&>div:first-child>div:last-child]:max-w-full [&>div:first-child>div:last-child]:flex-wrap"
        description={<span className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="inline-flex items-center gap-1.5">{tasks.length} implementation {tasks.length === 1 ? "task" : "tasks"}{summary && <InfoButton title="Implementation plan summary" what={summary} />}</span>{reviewStatus}</span>}
        actions={<><LifecycleActions /></>}>
        <BoundedTable noun="tasks"><SettingsTable head={["Task", "Readiness", "Requirements", "Dependencies", "Actions"]}>
          {tasks.map((task) => {
            const lacksTaskTests = blockedIds.has(task.task_id) && !task.test_ids?.length;
            const relatedTestIds = new Set(lacksTaskTests ? testDependencies
              .filter((item) => item.status === "mapped" && item.required_task_ids.includes(task.task_id))
              .map((item) => item.test_id) : []);
            const scheduledTasks = relatedTestIds.size ? tasks.filter((item) => item.task_id !== task.task_id &&
              item.test_ids?.some((id) => relatedTestIds.has(id))).map((item) => item.task_id) : [];
            const blockedDependencies = task.depends_on?.filter((id) => blockedIds.has(id)) ?? [];

            return <tr key={task.task_id} className="border-b border-line last:border-0 hover:bg-blue-25">
              <th scope="row" className="px-5 py-3 text-left">
                <p className="text-[14px] leading-5 font-semibold text-ink">{task.title}</p>
                <span className="mt-1 block font-mono text-[12px] leading-4 font-normal text-ink-3">{task.task_id}</span>
                {task.blockers?.length > 0 && <div className="mt-2 max-w-prose space-y-1.5 text-[13px] font-normal leading-5 text-ink-2">
                  {task.blockers.map((blocker) => <p key={blocker}>{blocker}</p>)}
                  {scheduledTasks.length > 0 && <p>Tests that need this task are scheduled under {scheduledTasks.join(", ")}.</p>}
                  {lacksTaskTests && testCasesHref && <Link className="link" to={testCasesHref}>Review test cases</Link>}
                </div>}
              </th>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.readiness ? <StatusIndicator status={task.readiness} label={titleizeKey(task.readiness)}
                tone={task.readiness === "ready" ? "success" : task.readiness === "blocked" ? "warning" : "info"} /> : "—"}
                {blockedDependencies.length > 0 && <p className="mt-1">Waiting for {blockedDependencies.join(", ")}.</p>}
              </td>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.requirement_ids.length ? <div className="flex flex-wrap gap-1">
                {task.requirement_ids.map((id) => <span className="tag" key={id}>{id}</span>)}
              </div> : "—"}</td>
              <td className="px-5 py-3 text-[13px] text-ink-2">{task.depends_on?.length ? <div className="flex flex-wrap gap-1">{task.depends_on.map((id) => <span key={id} className="tag font-mono">{id}</span>)}</div> : "—"}</td>
              <td className="px-5 py-3 text-right"><PreviewButton label="View details" name={task.task_id} ariaLabel={`View details for ${task.task_id}`} onClick={() => openTask(task.task_id)} /></td>
            </tr>;
          })}
        </SettingsTable></BoundedTable>
      </SettingsPanel>}
      {selected && <Drawer reviewDetails title="Task details" description={selected.task_id} onClose={close}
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
          {onRequestChanges && !linkedTaskId && <RequestChangesButton disabled={saving} onClick={() => onRequestChanges(selected)} />}
        </>}>
        {editing ? <form id="implementation-task-edit" className="space-y-4" onSubmit={save}>
          {(draft.title.length > 240 || draft.description.length > 2000) && <p role="status" className="text-ui text-danger-700">Use up to 240 characters for the title and 2,000 for the description.</p>}
          <label className="block text-sm font-semibold">Task title
            <input className="field mt-1 w-full" required maxLength={240} value={draft.title} disabled={saving}
              onChange={(event) => setDraft({ ...draft, title: event.target.value })} />
          </label>
          <label className="block text-sm font-semibold">Description
            <textarea className="field mt-1 min-h-32 w-full" required maxLength={2000} value={draft.description} disabled={saving}
              onChange={(event) => setDraft({ ...draft, description: event.target.value })} />
          </label>
          <p className="hint">Saving creates a plan version for review.</p>
          {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
        </form> : <>
          <h3 className="type-section-title">{selected.title}</h3>
          <p className="type-paragraph mt-3 whitespace-pre-wrap">{overview}</p>
          {details.length > 0 && <details key={selected.task_id} className="mt-3">
            <summary className="cursor-pointer text-sm font-semibold text-primary">Implementation details</summary>
            <p className="type-paragraph mt-2 whitespace-pre-wrap">{details.join("\n\n")}</p>
          </details>}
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
