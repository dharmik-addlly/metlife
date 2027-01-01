import { runInterval } from "../Shared/state/streamHealth.js";
import useConnectedRun from "../Shared/state/useConnectedRun.js";
import PreviewButton from "../../../../util/PreviewButton.jsx";
import EmptyState from "../../../../util/EmptyState.jsx";
import NumberedTable from "../../../../util/NumberedTable.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import BoundedTable from "../Shared/BoundedTable.jsx";
import { useEffect, useRef, useState } from "react";
import { CheckCircleIcon, ClockIcon, CodeBracketIcon, ExclamationCircleIcon, XCircleIcon } from "@heroicons/react/24/outline";
import { acceptanceRepairHistory, buildActivity, buildPauseDetail, buildPauseEvidence, isTechnicalBuildPause, buildRunStatus, buildTaskProgress, buildTaskTimings, checkOutcome, duration, latestBaseline, logSeverity, pausedBuildTasks, pausedTaskStage, reviewForCheck, taskPresentation, taskStageDurations } from "./buildPresentation.js";
import "../../../../assets/css/LiveBuildTasks.css";
import { useGetBuildTaskActivityQuery, useGetBuildTaskEvidenceQuery } from "../Shared/state/contextApi.js";
import Drawer from "../../../../util/Drawer.jsx";
import StatusIndicator from "../../../../util/StatusIndicator.jsx";
import { LoaderStatus, Spinner } from "../../../../util/Loader.jsx";
import CodeReview from "./CodeReview.jsx";
import { describeRun, isActiveRun } from "../Shared/stages.js";

const statuses = {
  not_started: { label: "Not started" },
  pending: { label: "Pending" },
  in_progress: { label: "In progress", tone: "info" },
  completed: { label: "Complete", tone: "success" },
  awaiting_repair: { label: "Awaiting repair", tone: "warning" },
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
  const durations = taskStageDurations(logs);
  return logs.length ? <ol className="divide-y divide-line">
    {logs.map(event => {
      const { at, message, sequence, run_id: runId, earlier_attempt: earlierAttempt } = event;
      const severity = logSeverity(message, { earlierAttempt });
      return <li key={`${runId ?? at}:${sequence}`} className="flex items-baseline gap-3 py-2 text-sm">
        <time className="shrink-0 text-xs tabular-nums text-ink-3" dateTime={at}>{timeFormat.format(new Date(at))}</time>
        <div className="min-w-0 break-words build-log-message" data-severity={severity}>
          {earlierAttempt && <span className="text-xs text-ink-3">Earlier build attempt</span>}
          <LogLabel severity={severity} />
          <p>{message}{durations.has(event) && <span className="ml-2 text-xs text-ink-3 tabular-nums">{duration(durations.get(event))}</span>}</p>
        </div>
      </li>;
    })}
  </ol> : <p className="hint">{empty}</p>;
}

export function CheckLogOutput({ check }) {
  const lines = (check.log || "No output was recorded.").split("\n");
  const phases = Object.entries(check.phase_timings_ms ?? {});
  const expectedFailure = check.purpose === "negative_control" && check.exit_code === 1 && check.failures > 0 && !check.errors && !check.timed_out;
  return <>
    {phases.length > 0 && <dl className="mt-3 grid grid-cols-2 gap-2 text-xs">
      {phases.map(([name, ms]) => <div key={name}>
        <dt className="capitalize text-ink-3">{name === "checks" ? "Developer checks" : name}</dt>
        <dd className="tabular-nums">{duration(ms)}</dd>
      </div>)}
    </dl>}
    <pre className="mt-3 max-h-72 overflow-auto whitespace-pre-wrap break-words rounded-ctl bg-n-50 p-3 text-xs">
    {lines.map((line, index) => {
      const severity = logSeverity(line, { expectedFailure });
      return <span className="build-check-line" data-severity={severity} title={severityLabels[severity] || undefined} key={index}>{line}{index < lines.length - 1 ? "\n" : ""}</span>;
    })}
    </pre>
  </>;
}

const diagnosisLabels = {
  environment: "Environment",
  verification: "Acceptance tests",
  application: "Application",
};

export function BuildDiagnosisSummary({ value }) {
  const diagnosis = value?.status === "checks_failed" ? value.diagnoses?.at(-1) : null;
  if (!diagnosis) return null;
  const reason = value.blocking_reason?.replace(/^verification: /, "");
  const repairs = acceptanceRepairHistory(value);
  return <section className="mt-4 rounded-ctl border border-line bg-surface p-5" aria-label="Saved failure diagnosis">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h3 className="type-section-title">Why validation stopped</h3>
      <StatusIndicator status="needs-attention" label={diagnosisLabels[diagnosis.category] ?? "Execution"} />
    </div>
    <p className="mt-3 whitespace-pre-line break-words text-sm leading-6 text-ink-2">{diagnosis.explanation}</p>
    {reason && reason !== diagnosis.explanation && reason !== `${diagnosis.category}: ${diagnosis.explanation}` &&
      <p className="mt-2 text-sm leading-6 text-ink-2">{reason}</p>}
    {diagnosis.affected_paths?.length > 0 && <p className="mt-3 break-words font-mono text-xs text-ink-3">{diagnosis.affected_paths.join(", ")}</p>}
    {repairs.length > 0 && <details className="mt-4 border-t border-line pt-3">
      <summary className="cursor-pointer text-sm font-medium text-ink">Acceptance-test repairs ({repairs.length})</summary>
      <ol className="mt-2 space-y-3 text-sm text-ink-2">
        {repairs.map(({ revision, check, outcome }, index) => <li key={`${revision.revised_sha256}:${index}`}>
          <p className="break-words font-mono text-xs text-ink-3">{revision.changed_paths.join(", ")}</p>
          <p className="break-words">{revision.explanation}</p>
          <p>{check ? `Rerun ${check.attempt + 1} · ${outcome}` : outcome}</p>
          {check?.failed_test_names?.length > 0 &&
            <p className="break-words font-mono text-xs text-ink-3">{check.failed_test_names.join(", ")}</p>}
        </li>)}
      </ol>
    </details>}
    {diagnosis.evidence && <details className="mt-4 border-t border-line pt-3">
      <summary className="cursor-pointer text-sm font-medium text-ink">Diagnostic evidence</summary>
      <p className="mt-2 whitespace-pre-line break-words text-sm leading-6 text-ink-2">{diagnosis.evidence}</p>
    </details>}
  </section>;
}

function BuildTaskDetail({ systemId, task, artifactId = task.artifact_id, onClose }) {
  const evidence = useGetBuildTaskEvidenceQuery({ systemId, artifactId }, {
    skip: !artifactId,
  });
  const checks = evidence.currentData?.checks ?? [];
  const timings = evidence.currentData && buildTaskTimings(
    evidence.currentData, artifactId === task.artifact_id ? task.logs : []
  );
  const review = reviewForCheck(evidence.currentData?.reviews, latestBaseline(checks));
  const openCorrections = review?.correction_checks?.filter((item) => item.status === "open") ?? [];
  const state = statuses[task.status];
  const priorDelivery = task.revision_selected != null && artifactId === task.last_merged_artifact_id &&
    (task.status !== "completed" || !task.revision_selected);
  return <Drawer reviewDetails title={task.title} description={`${task.task_id} · ${state.label}`} onClose={onClose}>
    <p className="type-paragraph whitespace-pre-wrap">{task.description}</p>
    {timings?.length > 0 && <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
      {timings.map(([label, ms]) => <div key={label} className={label === "Elapsed" ? "col-span-2" : undefined}>
        <dt className="text-ink-3">{label}</dt>
        <dd className="font-semibold tabular-nums">{duration(ms)}</dd>
      </div>)}
    </dl>}
    <BuildDiagnosisSummary value={evidence.currentData} />
    {review && <details className="mt-4 rounded-ctl border border-line p-3 text-sm">
      <summary className="cursor-pointer font-semibold">
        {priorDelivery ? "Previously delivered code review" : "Saved code review"} · {review.assessment.verdict === "ready" ? "Passed" :
          openCorrections.length ? `${openCorrections.length} open ${openCorrections.length === 1 ? "correction" : "corrections"}` : "Changes required"}
      </summary>
      {openCorrections.length ? <ul className="mt-2 list-disc space-y-1 pl-5">
        {openCorrections.map((item) => <li key={item.criterion_id}>{item.rationale}</li>)}
      </ul> : <p className="mt-2">{review.assessment.summary}</p>}
    </details>}
    <h3 className="mt-5 text-sm font-semibold">Task activity</h3>
    <div className="mt-2">
      <ActivityLog logs={task.logs} empty="Activity will appear when this task starts." />
    </div>
    <h3 className="mt-5 text-sm font-semibold">Automated test runs</h3>
    {!task.artifact_id && <p className="hint mt-2">Logs appear after the task saves its first check result.</p>}
    {evidence.isFetching && !evidence.currentData && <div className="mt-3"><LoaderStatus title="Loading check logs…" /></div>}
    {evidence.isError && <p className="hint mt-2 text-danger-700" role="alert">
      Could not load check logs. <button type="button" className="link" onClick={evidence.refetch}>Retry</button>
    </p>}
    {checks.map((check, index) => {
      const outcome = checkOutcome(check);
      const severity = { danger: "error", success: "success", warning: "warning" }[outcome.tone] ?? "neutral";
      const Icon = severityIcons[severity];
      return <details key={`${index}:${check.project_sha256}:${check.attempt}`} className="mt-2 rounded-ctl border border-line p-3">
        <summary className="build-check-summary cursor-pointer text-sm font-semibold" data-severity={severity}>
          <span className="build-check-summary__status">
            <Icon aria-hidden="true" />{outcome.label}
          </span> · Attempt {check.attempt + 1} · {check.tests_run} {check.tests_run === 1 ? "test" : "tests"}
          {Number.isFinite(check.latency_ms) && ` · ${duration(check.latency_ms)}`}
          {check.project_sha256 && <span className="ml-2 font-mono text-xs text-ink-3" title={check.project_sha256}>Source {check.project_sha256.slice(0, 8)}</span>}
        </summary>
        <CheckLogOutput check={check} />
      </details>;
    })}
  </Drawer>;
}

function SourceBrowser({ systemId, source, onClose, repositoryAccess }) {
  const snapshot = useGetBuildTaskEvidenceQuery({ systemId, artifactId: source.artifactId }, {
    skip: !source.artifactId,
  });
  const project = source.project ?? snapshot.currentData?.project;
  const taskFiles = project?.tasks?.find((task) => task.task_id === source.taskId)?.paths;
  const files = (project?.files ?? [])
    .filter((file) => !source.taskId || taskFiles?.includes(file.path))
    .map((file) => {
      const split = file.path.lastIndexOf("/") + 1;
      return { id: file.path, dir: file.path.slice(0, split), name: file.path.slice(split), after: file.content };
    });
  if (files.length || source.repositoryOnly) {
    return <CodeReview systemId={repositoryAccess ? systemId : undefined} files={files}
      onClose={onClose} returnFocus={source.trigger} />;
  }
  return <Drawer title="Build source" onClose={onClose}>
    {snapshot.isError || project ? <p className="hint" role={snapshot.isError ? "alert" : "status"}>
      {snapshot.isError ? "Could not load the saved source."
        : source.taskId ? `This snapshot has no source files linked to ${source.taskId}.`
          : "This snapshot has no text files to preview."}
    </p> : <LoaderStatus title="Opening code editor…" subtitle="Loading the saved source files." />}
  </Drawer>;
}

function BuildActivityTimeline({ events, onViewTasks, onInspect }) {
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
          const severity = logSeverity(event.message, { earlierAttempt: event.earlier_attempt, severity: event.severity });
          const Icon = severityIcons[severity];
          return <li className="build-timeline__event" key={`${event.run_id ?? event.at}:${event.sequence}:${event.message}`}>
            <time className="build-timeline__time" dateTime={event.at}><span>{activityDateFormat.format(new Date(event.at))}</span><span>{timeFormat.format(new Date(event.at))}</span></time>
            <Icon className="build-timeline__marker" data-severity={severity} aria-hidden="true" />
            <div>
              <span className="build-timeline__context">{event.taskId ?? "Build"}{event.earlier_attempt && " · Earlier attempt"}</span>
              <LogLabel severity={severity} />
              <p className="build-timeline__message build-log-message" data-severity={severity}>{event.message}</p>
              {onInspect && event.taskId && event.artifact_id && <button type="button" className="link text-sm" onClick={() => onInspect(event.taskId, event.artifact_id)}>View saved checks</button>}
            </div>
          </li>;
        })}
      </ol>
    </div>
  </section>;
}

function buildAttention(tasks, run, running, technicalPause, mayInspectBuild) {
  const blocked = technicalPause ? pausedBuildTasks(run, tasks)
    : tasks.filter((task) => task.status === "needs_attention");
  const attention = !running && (technicalPause
    ? blocked.length === 1 && blocked[0]
    : blocked[0] ?? tasks.find((task) => task.status === "stopped"));
  const showAttention = attention && (!technicalPause || mayInspectBuild);
  return { blocked, attention, showAttention };
}

function PausedBuildDetail({ systemId, run, blocked, candidate }) {
  const failure = buildPauseEvidence(run, blocked);
  const { currentData } = useGetBuildTaskEvidenceQuery(
    { systemId, artifactId: failure?.artifactId },
    { skip: !failure?.artifactId }
  );
  const value = failure ? currentData : candidate;
  const detail = buildPauseDetail(value, failure?.taskId ?? blocked[0]?.task_id);
  return detail && <p className="whitespace-pre-line text-ink-2">{detail}</p>;
}

function BuildFailureNotice({ systemId, run, failureMessage, mayInspectBuild, onActivity,
  blocked = [], attention, candidate, canRetry }) {
  if (!failureMessage) return null;
  if (!isTechnicalBuildPause(run)) {
    return attention ? null : <p role="alert" className="card mt-4 px-4 py-3 text-ui text-danger-700 [overflow-wrap:anywhere]">{failureMessage}</p>;
  }
  return <div role="status" className="card mb-4 shrink-0 space-y-1 px-4 py-3 text-ui text-ink-2 [overflow-wrap:anywhere]">
    <p className="font-semibold text-ink">{failureMessage}</p>
    {blocked.length > 0 && <ul className="max-h-28 overflow-y-auto">
      {blocked.map((task) => <li key={task.task_id}>{[task.task_id, task.title, pausedTaskStage(run, task)].filter(Boolean).join(" · ")}</li>)}
    </ul>}
    {mayInspectBuild && run.error_code === "build_checks_failed" && onActivity &&
      <PausedBuildDetail systemId={systemId} run={run} blocked={blocked} candidate={candidate} />}
    <p>No project decision is needed. AIAE attempts automatic repairs when possible. {canRetry
      ? "Retry Build continues from the saved work."
      : "A workspace administrator can review the build activity and retry from saved work."}</p>
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
      {onActivity && <button type="button" className="link" onClick={onActivity}>View build activity</button>}
      <span className="text-xs text-ink-3">Run ID <code>{run.id}</code></span>
    </div>
  </div>;
}

export default function LiveBuildTasks({ systemId, run, candidate, showActivity = false, onViewChange, failureMessage, retryAction, mayInspectBuild, repositoryAccess }) {
  const [detail, setDetail] = useState(null);
  const showTask = (id, artifactId) => setDetail({ id, artifactId });
  const [source, setSource] = useState(null);
  const runId = run?.id;
  const runStatus = run?.status;
  const running = Boolean(run && isActiveRun(run));
  const technicalPause = isTechnicalBuildPause(run);
  const connectedId = useConnectedRun(systemId);
  const activity = useGetBuildTaskActivityQuery(systemId, {
    pollingInterval: running ? runInterval(connectedId, run, 2500) : 0,
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  });
  const { refetch } = activity;
  useEffect(() => {
    if (runId && !running) void refetch();
  }, [refetch, runId, runStatus, running]);
  const noticeProps = { systemId, run, failureMessage, mayInspectBuild, candidate, canRetry: Boolean(retryAction),
    onActivity: showActivity ? null : () => onViewChange("activity") };
  if (!activity.currentData) {
    return <><BuildFailureNotice {...noticeProps} /><div className="mb-4 flex min-w-0 flex-wrap items-center justify-between gap-3"><h3 className="type-section-title">Implementation tasks</h3><div className="flex min-w-0 flex-wrap items-center gap-2"><LifecycleActions />{retryAction}</div></div>{activity.isError ? <p role="alert" className="card p-5 text-sm">
      Could not load task activity. <button type="button" className="link" onClick={activity.refetch}>Retry</button>
    </p> : <LoaderStatus title="Loading build tasks…" />}</>;
  }
  const currentCandidate = running || ["failed", "cancelled"].includes(runStatus) ||
    run?.error_code === "build_decision_required" ? null : candidate;
  const results = new Map((currentCandidate?.task_results ?? []).map((row) => [row.task_id, row]));
  const assumptions = currentCandidate?.readiness_assessment?.decisions?.filter(
    (decision) => decision.disposition === "review_assumption",
  ) ?? [];
  const tasks = activity.currentData.tasks.map((task) => {
    const result = results.get(task.task_id);
    return task.status === "not_started" && (result || currentCandidate?.status === "checks_passed")
      ? { ...task, status: "completed", artifact_id: result?.artifact_id ?? task.artifact_id }
      : task;
  });
  const progress = buildTaskProgress(tasks);
  const selected = tasks.find((task) => task.task_id === detail?.id);
  const latestSnapshot = activity.currentData.latest_snapshot_id;
  const hasSource = Boolean(currentCandidate?.project?.files?.length || latestSnapshot);
  const { blocked, attention, showAttention } = buildAttention(tasks, run, running, technicalPause, mayInspectBuild);
  const attentionState = attention && taskPresentation(attention, results.get(attention.task_id));
  const allComplete = progress.total > 0 && progress.completed === progress.total;
  const buildStatus = buildRunStatus(run, currentCandidate, attention, attentionState?.deliveryBlocked, allComplete, attentionState?.deliveryPending);
  const events = buildActivity(tasks, activity.currentData.logs ?? []);
  return <section className={`build-workspace ${showActivity ? "flex min-h-0 flex-1 flex-col" : ""}`} aria-label="Code build">
    <BuildFailureNotice {...noticeProps} blocked={blocked} attention={attention} />
    {!showActivity && <div className="min-w-0">
    <div className="card overflow-hidden">
      <header className={`build-workspace__overview${showAttention ? " build-workspace__overview--attention" : ""}`}>
        <div>
          <h3 id="live-build-title" className="build-workspace__eyebrow">Implementation tasks</h3>
          <p className="build-workspace__count"><strong>{progress.implemented} / {tasks.length}</strong><span>tasks implemented</span></p>
          {progress.revision && <p className="text-ui text-ink-2">Current revision · {progress.completed} / {progress.total} selected tasks revalidated</p>}
          <div className="build-workspace__completion">
            <progress className="build-workspace__progress" max={progress.total || 1} value={progress.completed} aria-label={progress.revision ? "Current revision progress" : "Completed build tasks"} />
            <span className="build-workspace__percent">{progress.percent}%</span>
          </div>
        </div>
        {showAttention && <div aria-label="Task requiring attention" className="build-workspace__attention">
          <div className="min-w-0 space-y-1">
            <p className="text-ui text-ink-2"><strong className="text-ink">{attention.task_id}</strong>{" "}
              {attentionState.deliveryBlocked ? "passed checks, but delivery did not finish."
                : attention.status === "stopped" ? "stopped before it finished."
                  : "did not complete."}</p>
            {failureMessage && !technicalPause && <p role="alert" className="text-ui text-danger-700 [overflow-wrap:anywhere]">{failureMessage}</p>}
          </div>
          <button type="button" className="link shrink-0 text-ui"
            onClick={() => showTask(attention.task_id, technicalPause ? buildPauseEvidence(run, [attention])?.artifactId : undefined)}>View task details</button>
        </div>}
        <div className="build-workspace__actions">
          <span role="status"><StatusIndicator {...buildStatus} /></span>
          {runStatus === "queued" && run?.current_step === "build_retry_scheduled" && run.retry_eligible_at &&
            <p className="text-xs text-ink-3">{describeRun(run)}</p>}
          <div className="flex flex-wrap items-center justify-end gap-2">
          <LifecycleActions />
          {retryAction}
          <button type="button" className="btn btn--secondary" disabled={!hasSource && !repositoryAccess}
            title={!hasSource && !repositoryAccess ? "Source becomes available after Build saves its first snapshot." : undefined}
            onClick={(event) => setSource(currentCandidate?.project?.files?.length
              ? { project: currentCandidate.project, trigger: event.currentTarget }
              : { artifactId: latestSnapshot, repositoryOnly: !hasSource, trigger: event.currentTarget })}>
            <CodeBracketIcon className="h-4 w-4" aria-hidden="true" /> {hasSource || !repositoryAccess ? "Browse all code" : "Browse branches"}
          </button>
          </div>
        </div>
      </header>
      {assumptions.length > 0 && <section className="border-y border-line px-5 py-4" aria-label="Build assumptions">
        <h4 className="font-semibold text-ink">Assumptions for Build approval</h4>
        <ul className="mt-2 space-y-2 text-ui text-ink-2">
          {assumptions.map((item) => <li key={item.decision_id}>
            <p>{item.implementation_choice}</p>
            <p className="text-ink-3">{item.rationale}</p>
          </li>)}
        </ul>
      </section>}
      {activity.isError && <p className="hint px-5 pb-4" role="status">Live updates are unavailable. Showing the last saved activity.</p>}
      {tasks.length ? <BoundedTable noun="tasks" fillViewport><NumberedTable className="build-task-table" aria-label="Implementation tasks and delivery status">
        <thead><tr><th scope="col">Task</th><th scope="col">Status</th><th scope="col">Checks</th><th scope="col">Delivery</th><th scope="col">Actions</th></tr></thead>
        <tbody>{tasks.map((task) => {
          const presentation = taskPresentation(task, results.get(task.task_id));
          const rowArtifact = task.revision_selected === false && task.status === "completed"
            ? task.last_merged_artifact_id ?? task.artifact_id : task.artifact_id;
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
            <td><span className="build-task-table__label">Checks</span>
              <div className="flex flex-wrap gap-2">
                <StatusIndicator {...presentation.checks} />
                {presentation.review && <StatusIndicator {...presentation.review} />}
              </div>
            </td>
            <td><span className="build-task-table__label">Delivery</span><StatusIndicator {...presentation.delivery} /></td>
            <td><div className="build-task-table__actions">
              {rowArtifact && <button type="button" className="icon-btn" aria-label={`View code for ${task.task_id}`} title={`View code for ${task.task_id}`}
                onClick={(event) => setSource({ artifactId: rowArtifact, taskId: task.task_id, trigger: event.currentTarget })}>
                <CodeBracketIcon className="h-4 w-4" aria-hidden="true" />
              </button>}
              <PreviewButton label="View checks" name={task.task_id} onClick={() => showTask(task.task_id, rowArtifact)} />
            </div></td>
          </tr>;
        })}</tbody>
      </NumberedTable></BoundedTable> : <p className="build-workspace__empty">Implementation tasks will appear after the plan is approved.</p>}
    </div>
    </div>}
    {showActivity && <div className="flex min-h-0 flex-1 flex-col">
      {activity.isError && <p className="hint mb-3" role="status">Live updates are unavailable. Showing the last saved activity.</p>}
      {retryAction && <div className="mb-3 flex shrink-0 justify-end">{retryAction}</div>}
      <BuildActivityTimeline events={events} onInspect={mayInspectBuild ? showTask : undefined} onViewTasks={() => onViewChange("tasks")} />
    </div>}
    {selected && <BuildTaskDetail key={selected.task_id} systemId={systemId} task={selected} artifactId={detail.artifactId} onClose={() => setDetail(null)} />}
    {source && <SourceBrowser systemId={systemId} repositoryAccess={repositoryAccess} source={source} onClose={() => setSource(null)} />}
  </section>;
}
