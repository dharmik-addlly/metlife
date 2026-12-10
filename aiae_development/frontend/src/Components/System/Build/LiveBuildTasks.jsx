import PreviewButton from "../../../util/PreviewButton";
import EmptyState from "../../../util/EmptyState";
import NumberedTable from "../../../util/NumberedTable";
import LifecycleActions from "../Lifecycle/LifecycleActions";
import BoundedTable from "../Lifecycle/BoundedTable";
import { useEffect, useId, useRef, useState } from "react";
import { CheckCircleIcon, ClockIcon, CodeBracketIcon, ExclamationCircleIcon, XCircleIcon } from "@heroicons/react/24/outline";
import { buildActivity, buildRunStatus, buildTaskPercent, logSeverity, taskPresentation } from "./buildPresentation";
import "./LiveBuildTasks.css";
import { useGetBuildTaskActivityQuery, useGetBuildTaskEvidenceQuery } from "../../../features/context/contextApi";
import Drawer from "../../../util/Drawer";
import StatusIndicator from "../../../util/StatusIndicator";
import { LoaderStatus, Spinner } from "../../../util/Loader";
import { CodeReview } from "./BuildTasks";
import { isActiveRun } from "../Lifecycle/stages";

const statuses = {
  not_started: { label: "Not started" },
  in_progress: { label: "In progress", tone: "info" },
  completed: { label: "Complete", tone: "success" },
  needs_attention: { label: "Blocked", tone: "warning" },
  waiting_for_answer: { label: "Waiting for an answer", tone: "warning" },
  stopped: { label: "Stopped", tone: "warning" },
};
const timeFormat = new Intl.DateTimeFormat(undefined, { timeStyle: "medium" });
const activityDateFormat = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });

const severityLabels = { error: "Error", warning: "Warning", success: "Success", neutral: "" };
const severityIcons = { error: XCircleIcon, warning: ExclamationCircleIcon, success: CheckCircleIcon, neutral: ClockIcon };

function LogLabel({ severity }) {
  if (severity === "neutral") return null;
  const Icon = severityIcons[severity];
  return <span className="build-log-label" data-severity={severity}><Icon aria-hidden="true" />{severityLabels[severity]}</span>;
}

function ActivityLog({ logs, empty }) {
  return logs.length ? <ol className="divide-y divide-line">
    {logs.map(({ at, message, sequence }) => {
      const severity = logSeverity(message);
      return <li key={`${at}:${sequence}`} className="flex items-baseline gap-3 py-2 text-sm">
        <time className="shrink-0 text-xs tabular-nums text-ink-3" dateTime={at}>{timeFormat.format(new Date(at))}</time>
        <div className="min-w-0 break-words build-log-message" data-severity={severity}>
          <LogLabel severity={severity} />
          <p>{message}</p>
        </div>
      </li>;
    })}
  </ol> : <p className="hint">{empty}</p>;
}

export function CheckLogOutput({ check }) {
  const lines = (check.log || "No output was recorded.").split("\n");
  const expectedFailure = check.purpose === "negative_control" && check.exit_code === 1 && check.failures > 0 && !check.errors && !check.timed_out;
  return <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-50 p-3 text-xs">
    {lines.map((line, index) => {
      const severity = logSeverity(line, { expectedFailure });
      return <span className="build-check-line" data-severity={severity} title={severityLabels[severity] || undefined} key={index}>{line}{index < lines.length - 1 ? "\n" : ""}</span>;
    })}
  </pre>;
}

function BuildTaskDetail({ systemId, task, onClose }) {
  const evidence = useGetBuildTaskEvidenceQuery({ systemId, artifactId: task.artifact_id }, {
    skip: !task.artifact_id,
  });
  const checks = evidence.currentData?.checks ?? [];
  const state = statuses[task.status];
  return <Drawer title={task.title} description={`${task.task_id} · ${state.label}`} onClose={onClose}>
    <p className="type-paragraph whitespace-pre-wrap">{task.description}</p>
    <h3 className="mt-5 text-sm font-semibold">Task activity</h3>
    <div className="mt-2">
      <ActivityLog logs={task.logs} empty="Activity will appear when this task starts." />
    </div>
    <h3 className="mt-5 text-sm font-semibold">Check logs</h3>
    {!task.artifact_id && <p className="hint mt-2">Logs appear after the task saves its first check result.</p>}
    {evidence.isFetching && !evidence.currentData && <div className="mt-3"><LoaderStatus title="Loading check logs…" /></div>}
    {evidence.isError && <p className="hint mt-2 text-danger-700" role="alert">
      Could not load check logs. <button type="button" className="link" onClick={evidence.refetch}>Retry</button>
    </p>}
    {checks.map((check, index) => {
      const passed = check.purpose === "baseline" && check.exit_code === 0 &&
        !check.timed_out && check.tests_run > 0 && !check.failures && !check.errors && !check.skipped &&
        (!["python-browser", "react-fastapi"].includes(check.runtime_id) || check.acceptance_boundary === "isolated_http");
      return <details key={check.attempt} className="mt-2 rounded-ctl border border-line p-3" open={index === checks.length - 1}>
        <summary className="build-check-summary cursor-pointer text-sm font-semibold" data-severity={check.purpose === "negative_control" ? "neutral" : passed ? "success" : "error"}>
          <span className="build-check-summary__status">
            {check.purpose === "negative_control" ? <ClockIcon aria-hidden="true" /> : passed ? <CheckCircleIcon aria-hidden="true" /> : <XCircleIcon aria-hidden="true" />}
            {check.purpose === "negative_control" ? "Negative control" : passed ? "Passed" : "Failed"}
          </span> · Attempt {check.attempt + 1} · {check.tests_run} {check.tests_run === 1 ? "test" : "tests"}
        </summary>
        <CheckLogOutput check={check} />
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
    {snapshot.isError || project ? <p className="hint" role={snapshot.isError ? "alert" : "status"}>
      {snapshot.isError ? "Could not load the saved source." : "This snapshot has no text files to preview."}
    </p> : <LoaderStatus title="Opening code editor…" subtitle="Loading the saved source files." />}
  </Drawer>;
}

function BuildActivityTimeline({ events, onViewTasks }) {
  const viewport = useRef(null);
  const [viewingOlder, setViewingOlder] = useState(false);
  const last = events.at(-1);
  function showLatest() {
    viewport.current?.scrollTo({ top: 0, behavior: "instant" });
    setViewingOlder(false);
  }
  if (!events.length) return <div className="flex min-h-0 flex-1 items-center justify-center py-6">
    <EmptyState icon={ClockIcon} tone="primary" size="sm" className="w-full max-w-xl"
      title="No build activity yet"
      description="Activity will appear here when a build starts. Follow task progress, check results, and delivery updates as they happen."
      action={{ label: "View tasks", onClick: onViewTasks }} />
  </div>;
  return <section className="card build-timeline flex min-h-0 flex-1 flex-col" aria-label="Build activity">
    <header className="build-timeline__header">
      <ClockIcon className="h-5 w-5 shrink-0 text-ink-3" aria-hidden="true" />
      <div className="build-timeline__heading">
        <h3 className="type-section-title">Build activity</h3>
        <p>Latest first{last ? ` · Last recorded ${activityDateFormat.format(new Date(last.at))}, ${timeFormat.format(new Date(last.at))}` : " · Events appear when the build starts."}</p>
      </div>
      <span className="build-timeline__count">{events.length} events</span>
    </header>
    <div className="build-timeline__tools" hidden={!viewingOlder}>
      <span>Viewing older activity</span>
      <button type="button" className="link" onClick={showLatest}>Jump to latest</button>
    </div>
    <div ref={viewport} className="build-timeline__body" tabIndex={0} aria-label="Build activity timeline"
      onScroll={(event) => setViewingOlder(event.currentTarget.scrollTop > 24)}>
      <ol>
        {events.toReversed().map((event) => {
          const severity = logSeverity(event.message);
          const Icon = severityIcons[severity];
          return <li className="build-timeline__event" key={`${event.at}:${event.sequence}:${event.message}`}>
            <time className="build-timeline__time" dateTime={event.at}><span>{activityDateFormat.format(new Date(event.at))}</span><span>{timeFormat.format(new Date(event.at))}</span></time>
            <Icon className="build-timeline__marker" data-severity={severity} aria-hidden="true" />
            <div>
              <span className="build-timeline__context">{event.taskId ?? "Build"}</span>
              <LogLabel severity={severity} />
              <p className="build-timeline__message build-log-message" data-severity={severity}>{event.message}</p>
            </div>
          </li>;
        })}
      </ol>
    </div>
  </section>;
}

export default function LiveBuildTasks({ systemId, run, candidate, showActivity = false, onViewChange, failureMessage, retryAction }) {
  const tabId = useId();
  const [taskId, setTaskId] = useState(null);
  const [source, setSource] = useState(null);
  const runId = run?.id;
  const runStatus = run?.status;
  const running = Boolean(run && isActiveRun(run));
  const activity = useGetBuildTaskActivityQuery(systemId, {
    pollingInterval: running ? 2500 : 0,
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  });
  const { refetch } = activity;
  useEffect(() => {
    if (runId && !running) void refetch();
  }, [refetch, runId, runStatus, running]);
  if (!activity.currentData) {
    return <>{failureMessage && <p role="alert" className="type-subtitle mb-3 text-danger-700">{failureMessage}</p>}<div className="mb-4 flex min-w-0 flex-wrap items-center justify-between gap-3"><h3 className="type-section-title">Implementation tasks</h3><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions />{retryAction}</div></div>{activity.isError ? <p role="alert" className="card p-5 text-sm">
      Could not load task activity. <button type="button" className="link" onClick={activity.refetch}>Retry</button>
    </p> : <LoaderStatus title="Loading build tasks…" />}</>;
  }
  const currentCandidate = running || ["failed", "cancelled"].includes(runStatus) ||
    run?.error_code === "build_decision_required" ? null : candidate;
  const results = new Map((currentCandidate?.task_results ?? []).map((row) => [row.task_id, row]));
  const tasks = activity.currentData.tasks.map((task) => {
    const result = results.get(task.task_id);
    return task.status === "not_started" && (result || currentCandidate?.status === "checks_passed")
      ? { ...task, status: "completed", artifact_id: result?.artifact_id ?? task.artifact_id }
      : task;
  });
  const completed = tasks.filter((task) => task.status === "completed").length;
  const percent = buildTaskPercent(tasks);
  const selected = tasks.find((task) => task.task_id === taskId);
  const latestSnapshot = tasks.findLast((task) => task.artifact_id)?.artifact_id;
  const hasSource = Boolean(candidate?.project?.files?.length || latestSnapshot);
  const attention = !running && tasks.find((task) => ["needs_attention", "stopped"].includes(task.status));
  const attentionState = attention && taskPresentation(attention, results.get(attention.task_id));
  const allComplete = tasks.length > 0 && completed === tasks.length;
  const buildStatus = buildRunStatus(run, currentCandidate, attention, attentionState?.deliveryBlocked, allComplete);
  const events = buildActivity(tasks, activity.currentData.logs ?? []);
  return <section className={`build-workspace ${showActivity ? "flex min-h-0 flex-1 flex-col" : ""}`} aria-label="Code build">
    <div role="tablist" aria-label="Code build views"
      className="flex shrink-0 gap-1 overflow-x-auto border-b border-line [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      {[{ id: "tasks", label: "Tasks" }, { id: "activity", label: "Build activity" }].map(({ id, label }) => {
        const selected = (showActivity ? "activity" : "tasks") === id;
        return <button key={id} id={`${tabId}-tab-${id}`} type="button" role="tab" aria-selected={selected}
          aria-controls={`${tabId}-panel-${id}`} tabIndex={selected ? 0 : -1}
          onClick={() => onViewChange(id)}
          onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const tabs = [...event.currentTarget.parentElement.querySelectorAll('[role="tab"]')];
            const index = tabs.indexOf(event.currentTarget);
            const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1
              : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
            tabs[next].focus(); tabs[next].click();
          }}
          className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors duration-150 sm:py-2.5 ${selected
            ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
          {label}
        </button>;
      })}
    </div>
    {!attention && failureMessage && <p role="alert" className="card mt-4 px-4 py-3 text-ui text-danger-700 [overflow-wrap:anywhere]">{failureMessage}</p>}
    {!showActivity && <div id={`${tabId}-panel-tasks`} role="tabpanel" aria-labelledby={`${tabId}-tab-tasks`} tabIndex={-1} className="mt-4">
    <div className="card overflow-hidden">
      <header className={`build-workspace__overview${attention ? " build-workspace__overview--attention" : ""}`}>
        <div>
          <h3 id="live-build-title" className="build-workspace__eyebrow">Implementation tasks</h3>
          <p className="build-workspace__count"><strong>{completed} / {tasks.length}</strong><span>tasks completed</span></p>
          <div className="build-workspace__completion">
            <progress className="build-workspace__progress" max={tasks.length || 1} value={completed} aria-label="Completed build tasks" />
            <span className="build-workspace__percent">{percent}%</span>
          </div>
        </div>
        {attention && <div aria-label="Task requiring attention" className="build-workspace__attention">
          <div className="min-w-0 space-y-1">
            <p className="text-ui text-ink-2"><strong className="text-ink">{attention.task_id}</strong>{" "}
              {attentionState.deliveryBlocked ? "passed checks, but delivery did not finish."
                : attention.status === "stopped" ? "stopped before it finished."
                  : "did not complete."}</p>
            {failureMessage && <p role="alert" className="text-ui text-danger-700 [overflow-wrap:anywhere]">{failureMessage}</p>}
          </div>
          <button type="button" className="link shrink-0 text-ui" onClick={() => setTaskId(attention.task_id)}>View task details</button>
        </div>}
        <div className="build-workspace__actions">
          <span role="status"><StatusIndicator {...buildStatus} /></span>
          <div className="flex flex-wrap items-center justify-end gap-2">
          <LifecycleActions />
          {retryAction}
          <button type="button" className="btn btn--secondary" disabled={!hasSource}
            title={!hasSource ? "Source becomes available after Build saves its first snapshot." : undefined}
            onClick={(event) => setSource(candidate?.project
              ? { project: candidate.project, trigger: event.currentTarget }
              : { artifactId: latestSnapshot, trigger: event.currentTarget })}>
            <CodeBracketIcon className="h-4 w-4" aria-hidden="true" /> Browse all code
          </button>
          </div>
        </div>
      </header>
      {activity.isError && <p className="hint px-5 pb-4" role="status">Live updates are unavailable. Showing the last saved activity.</p>}
      {tasks.length ? <BoundedTable noun="tasks"><NumberedTable className="build-task-table" aria-label="Implementation tasks and delivery status">
        <thead><tr><th scope="col">Task</th><th scope="col">Status</th><th scope="col">Checks</th><th scope="col">Delivery</th><th scope="col">Actions</th></tr></thead>
        <tbody>{tasks.map((task) => {
          const presentation = taskPresentation(task, results.get(task.task_id));
          return <tr key={task.task_id} data-task-status={task.status}>
            <td>
              <span className="build-task-table__id">{task.task_id}</span>
              <h4 className="build-task-table__title">{task.title}</h4>
              <p className="build-task-table__meta">
                <span>{task.requirement_ids.join(" · ")}</span>
                {task.depends_on.length > 0 && <span>After {task.depends_on.join(", ")}</span>}
              </p>
            </td>
            <td><span className="build-task-table__label">Status</span><StatusIndicator status={task.status} {...statuses[task.status]}
              leading={task.status === "in_progress" ? <Spinner size={16} /> : undefined} /></td>
            <td><span className="build-task-table__label">Checks</span><StatusIndicator {...presentation.checks} /></td>
            <td><span className="build-task-table__label">Delivery</span><StatusIndicator {...presentation.delivery} /></td>
            <td><div className="build-task-table__actions">
              {task.artifact_id && <button type="button" className="icon-btn" aria-label={`View code for ${task.task_id}`} title={`View code for ${task.task_id}`}
                onClick={(event) => setSource({ artifactId: task.artifact_id, taskId: task.task_id, trigger: event.currentTarget })}>
                <CodeBracketIcon className="h-4 w-4" aria-hidden="true" />
              </button>}
              <PreviewButton label="View checks" name={task.task_id} onClick={() => setTaskId(task.task_id)} />
            </div></td>
          </tr>;
        })}</tbody>
      </NumberedTable></BoundedTable> : <p className="build-workspace__empty">Implementation tasks will appear after the plan is approved.</p>}
    </div>
    </div>}
    {showActivity && <div id={`${tabId}-panel-activity`} role="tabpanel" aria-labelledby={`${tabId}-tab-activity`} tabIndex={-1} className="mt-4 flex min-h-0 flex-1 flex-col">
      {activity.isError && <p className="hint mb-3" role="status">Live updates are unavailable. Showing the last saved activity.</p>}
      {retryAction && <div className="mb-3 flex shrink-0 justify-end">{retryAction}</div>}
      <BuildActivityTimeline events={events} onViewTasks={() => onViewChange("tasks")} />
    </div>}
    {selected && <BuildTaskDetail key={selected.task_id} systemId={systemId} task={selected} onClose={() => setTaskId(null)} />}
    {source && <SourceBrowser systemId={systemId} source={source} onClose={() => setSource(null)} />}
  </section>;
}
