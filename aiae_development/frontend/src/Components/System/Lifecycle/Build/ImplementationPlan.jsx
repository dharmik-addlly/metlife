import PreviewButton from "../../../../util/PreviewButton.jsx";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRightIcon } from "@heroicons/react/24/outline";
import BoundedTable from "../Shared/BoundedTable.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import RequestChangesButton from "../Shared/RequestChangesButton.jsx";
import StatusIndicator from "../../../../util/StatusIndicator.jsx";
import Drawer from "../../../../util/Drawer.jsx";
import InfoButton from "../../../../util/InfoButton.jsx";
import { titleizeKey } from "../../../../features/systems/systemMappers.js";
import { getErrorMessage } from "../../../../features/auth/authUtils.js";
import { SettingsPanel, SettingsTable } from "../../../settings/SettingsPanel.jsx";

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
