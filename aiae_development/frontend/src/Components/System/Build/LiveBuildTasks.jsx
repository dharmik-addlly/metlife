import { useEffect, useState } from "react";
import { CheckCircleIcon, CodeBracketIcon } from "@heroicons/react/24/outline";
import { useGetBuildTaskActivityQuery, useGetBuildTaskEvidenceQuery } from "../../../features/context/contextApi";
import Drawer from "../../../util/Drawer";
import { LoaderStatus, Spinner } from "../../../util/Loader";
import { CodeReview } from "./BuildTasks";
import { describeRun, isActiveRun } from "../Lifecycle/stages";

const statuses = {
  not_started: { label: "Not started" },
  in_progress: { label: "In progress", tone: "info" },
  completed: { label: "Completed", tone: "success" },
  needs_attention: { label: "Needs attention", tone: "danger" },
  stopped: { label: "Stopped", tone: "warning" },
};
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });

function ActivityLog({ logs, empty }) {
  return logs.length ? <ol className="divide-y divide-line">
    {logs.map(({ at, message, sequence }) => <li key={`${at}:${sequence}`} className="flex items-baseline gap-3 py-2 text-sm">
      <time className="shrink-0 text-xs tabular-nums text-ink-3" dateTime={at}>{timeFormat.format(new Date(at))}</time>
      <span className="min-w-0 break-words">{describeRun({ message })}</span>
    </li>)}
  </ol> : <p className="hint">{empty}</p>;
}

function BuildTaskDetail({ systemId, task, onClose }) {
  const evidence = useGetBuildTaskEvidenceQuery({ systemId, artifactId: task.artifact_id }, {
    skip: !task.artifact_id,
  });
  const checks = evidence.currentData?.checks ?? [];
  const state = statuses[task.status];
  return <Drawer title={task.title} description={`${task.task_id} · ${state.label}`} onClose={onClose}>
    <p className="whitespace-pre-wrap text-sm leading-6 text-ink-2">{task.description}</p>
    <h3 className="mt-5 text-sm font-semibold">Task activity</h3>
    <div className="mt-2">
      <ActivityLog logs={task.logs} empty="Activity will appear when this task starts." />
    </div>
    <h3 className="mt-5 text-sm font-semibold">Check logs</h3>
    {!task.artifact_id && <p className="hint mt-2">Logs appear after the task saves its first check result.</p>}
    {evidence.isFetching && !evidence.currentData && <p className="hint mt-2" role="status">Loading check logs…</p>}
    {evidence.isError && <p className="hint mt-2" role="alert">
      Could not load check logs. <button type="button" className="link" onClick={evidence.refetch}>Retry</button>
    </p>}
    {checks.map((check, index) => {
      const passed = check.purpose === "baseline" && check.exit_code === 0 &&
        !check.timed_out && check.tests_run > 0 && !check.failures && !check.errors && !check.skipped &&
        (!["python-browser", "react-fastapi"].includes(check.runtime_id) || check.acceptance_boundary === "isolated_http");
      return <details key={check.attempt} className="mt-2 rounded-ctl border border-line p-3" open={index === checks.length - 1}>
        <summary className="cursor-pointer text-sm font-semibold">
          {passed ? "Passed" : "Failed"} · Attempt {check.attempt + 1} · {check.tests_run} tests
        </summary>
        <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-50 p-3 text-xs">
          {check.log || "No output was recorded."}
        </pre>
      </details>;
    })}
  </Drawer>;
}

function SourceBrowser({ systemId, source, onClose }) {
  const snapshot = useGetBuildTaskEvidenceQuery({ systemId, artifactId: source.artifactId }, {
    skip: !source.artifactId,
  });
  const project = source.project ?? snapshot.currentData?.project;
  const taskFiles = project?.tasks?.find((task) => task.task_id === source.taskId)?.paths;
  const files = (project?.files ?? [])
    .filter((file) => !taskFiles || taskFiles.includes(file.path))
    .map((file) => {
      const split = file.path.lastIndexOf("/") + 1;
      return { id: file.path, dir: file.path.slice(0, split), name: file.path.slice(split), after: file.content };
    });
  if (files.length) return <CodeReview files={files} onClose={onClose} returnFocus={source.trigger} />;
  return <Drawer title="Build source" onClose={onClose}>
    <p className="hint" role={snapshot.isError ? "alert" : "status"}>
      {snapshot.isError ? "Could not load the saved source." : project ? "This snapshot has no text files to preview." : "Loading saved source…"}
    </p>
  </Drawer>;
}

export default function LiveBuildTasks({ systemId, run, candidate }) {
  const [taskId, setTaskId] = useState(null);
  const [source, setSource] = useState(null);
  const runId = run?.id;
  const runStatus = run?.status;
  const running = isActiveRun({ status: runStatus });
  const activity = useGetBuildTaskActivityQuery(systemId, {
    pollingInterval: running ? 2500 : 0,
    refetchOnMountOrArgChange: true,
  });
  const { refetch } = activity;
  useEffect(() => {
    if (runId && !running) void refetch();
  }, [refetch, runId, runStatus, running]);
  if (!activity.currentData) {
    return activity.isError ? <p role="alert" className="card p-5 text-sm">
      Could not load task activity. <button type="button" className="link" onClick={activity.refetch}>Retry</button>
    </p> : <LoaderStatus title="Loading build tasks…" />;
  }
  const results = new Map((candidate?.task_results ?? []).map((row) => [row.task_id, row]));
  const tasks = activity.currentData.tasks.map((task) => {
    const result = results.get(task.task_id);
    return task.status === "not_started" && (result || candidate?.status === "checks_passed")
      ? { ...task, status: "completed", artifact_id: result?.artifact_id ?? task.artifact_id }
      : task;
  });
  const completed = tasks.filter((task) => task.status === "completed").length;
  const selected = tasks.find((task) => task.task_id === taskId);
  const latestSnapshot = tasks.findLast((task) => task.artifact_id)?.artifact_id;
  const hasSource = Boolean(candidate?.project?.files?.length || latestSnapshot);
  return <section className="min-w-0 space-y-4" aria-labelledby="live-build-title">
    <div className="card px-5 py-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="live-build-title" className="sr-only">Implementation tasks</h3>
        <p className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1 text-sm text-ink-2">
          <strong className="text-2xl font-semibold tabular-nums text-ink">{completed} / {tasks.length}</strong> tasks completed
        </p>
        <button type="button" className="btn btn--secondary" disabled={!hasSource}
          title={!hasSource ? "Source becomes available after Build saves its first snapshot." : undefined}
          onClick={(event) => setSource(candidate?.project
            ? { project: candidate.project, trigger: event.currentTarget }
            : { artifactId: latestSnapshot, trigger: event.currentTarget })}>
          <CodeBracketIcon className="h-4 w-4" aria-hidden="true" /> Browse all code
        </button>
      </div>
      <progress className="mt-3 block h-2 w-full overflow-hidden rounded-full [&::-webkit-progress-bar]:bg-n-100 [&::-webkit-progress-value]:bg-primary [&::-moz-progress-bar]:bg-primary"
        max={tasks.length || 1} value={completed} aria-label="Completed build tasks" />
      {activity.isError && <p className="hint mt-2" role="status">Live updates are unavailable. Showing the last saved activity.</p>}
    </div>
    <ul className="space-y-2.5">
      {tasks.map((task) => {
        const state = statuses[task.status];
        const latest = task.status !== "completed" ? task.logs.at(-1) : null;
        return <li key={task.task_id} className="card grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-3 px-5 py-4 lg:grid-cols-[minmax(0,1fr)_12rem_auto]">
          <div className="col-span-full min-w-0 lg:col-span-1">
            <span className="tag font-mono" data-tone="info">{task.task_id}</span>
            <h4 className="mt-1.5 break-words text-sm font-semibold">{task.title}</h4>
            <p className="hint mt-1">{[task.requirement_ids.join(" · "), task.depends_on.length && `After ${task.depends_on.join(", ")}`].filter(Boolean).join(" · ")}</p>
          </div>
          <div className="min-w-0 space-y-1">
            <span className="tag" data-tone={state.tone}>
              {task.status === "completed" && <CheckCircleIcon className="h-3.5 w-3.5" aria-hidden="true" />}
              {task.status === "in_progress" && <Spinner size={12} />}
              {state.label}
            </span>
            {latest && <p className="hint break-words">{describeRun(latest)}</p>}
          </div>
          <div className="flex items-center gap-1.5">
            {task.artifact_id && <button type="button" className="icon-btn" aria-label={`View code for ${task.task_id}`}
              onClick={(event) => setSource({ artifactId: task.artifact_id, taskId: task.task_id, trigger: event.currentTarget })}>
              <CodeBracketIcon className="h-4 w-4" aria-hidden="true" />
            </button>}
            <button type="button" className="btn btn--secondary btn--sm" onClick={() => setTaskId(task.task_id)}>
              View checks<span className="sr-only"> and logs for {task.task_id}</span>
            </button>
          </div>
        </li>;
      })}
    </ul>
    {activity.currentData.logs.length > 0 && <details className="card px-5 py-3">
      <summary className="cursor-pointer text-sm font-semibold">Build activity</summary>
      <ActivityLog logs={activity.currentData.logs} />
    </details>}
    {selected && <BuildTaskDetail key={selected.task_id} systemId={systemId} task={selected} onClose={() => setTaskId(null)} />}
    {source && <SourceBrowser systemId={systemId} source={source} onClose={() => setSource(null)} />}
  </section>;
}
