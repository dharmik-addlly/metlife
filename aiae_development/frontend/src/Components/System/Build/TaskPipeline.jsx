import { useMemo, useState } from "react";
import { createSessionStore } from "../../../util/sessionStore";
import {
  ArrowDownTrayIcon,
  ArrowRightIcon,
  CheckCircleIcon,
  ChevronRightIcon,
  ClockIcon,
  CodeBracketIcon,
  CubeIcon,
  InformationCircleIcon,
  MagnifyingGlassIcon,
  PlayIcon,
  ShieldCheckIcon,
  TicketIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";

import { pipelineChecks, pipelineTasks } from "../../../data/mockData";
import Dropdown from "../../../util/Dropdown";

const ICON = { strokeWidth: 1.75 };

/** Tasks whose failing pull request was repaired on its feature branch. */
const repairedTasks = createSessionStore(() => []);

const STAGE_TONE = {
  passed: "border-success-200 bg-success-50 text-success-700",
  merged: "border-success-200 bg-success-50 text-success-700",
  ready: "border-success-200 bg-success-50 text-success-700",
  failed: "border-danger-200 bg-danger-50 text-danger-700",
  blocked: "border-warning-200 bg-warning-50 text-warning-700",
  waiting: "border-line bg-n-25 text-ink-3",
  progress: "border-blue-100 bg-blue-25 text-blue-800",
  review: "border-blue-100 bg-blue-25 text-blue-800",
};

function Status({ value }) {
  const styles = {
    failed: ["danger", "Failed", XMarkIcon],
    blocked: ["warning", "Blocked", ClockIcon],
    passed: ["success", "Passed", CheckCircleIcon],
    merged: ["success", "Merged", CheckCircleIcon],
    waiting: [null, "Waiting", ClockIcon],
    running: ["info", "Running", ClockIcon],
    ready: ["success", "Ready", CheckCircleIcon],
    progress: ["info", "In progress", ClockIcon],
    review: ["info", "Ready for review", TicketIcon],
  };
  const [tone, label, Icon] = styles[value] || styles.waiting;
  return (
    <span className="tag" {...(tone ? { "data-tone": tone } : {})}>
      <Icon className="h-3 w-3" {...ICON} />
      {label}
    </span>
  );
}

function PipelineGate({ icon: Icon, label, value, caption, state = "waiting" }) {
  const tone = {
    done: "border-success-200 bg-success-50 text-success-700",
    blocked: "border-danger-200 bg-danger-50 text-danger-700",
    waiting: "border-line bg-n-25 text-ink-3",
    info: "border-blue-100 bg-blue-25 text-blue-800",
  }[state];

  return (
    <li className={`flex min-w-0 items-center gap-2 rounded-ctl border px-2.5 py-2 ${tone}`}>
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0">
        <span className="block text-[10px] font-semibold uppercase leading-4 tracking-[0.06em] opacity-80">
          {label}
        </span>
        <span className="block truncate text-[12px] font-semibold leading-4">
          {value}
        </span>
        {caption && (
          <span className="block truncate text-[10px] leading-4 opacity-75">
            {caption}
          </span>
        )}
      </span>
    </li>
  );
}

function ChecklistPanel({ title, subtitle, checks, done }) {
  const passed = done ? checks.length : 0;
  const percent = checks.length ? Math.round((passed / checks.length) * 100) : 0;

  return (
    <section className="min-w-0 overflow-hidden rounded-card border border-line bg-surface">
      <div className="border-b border-line px-4 py-3 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-[13px] font-semibold text-ink">{title}</h3>
          <Status value={done ? "passed" : "waiting"} />
        </div>
        <p className="mt-1 text-[12px] leading-5 text-ink-3">{subtitle}</p>
        <div className="mt-3 flex items-center gap-2">
          <div
            className="h-1.5 flex-1 overflow-hidden rounded-full bg-n-100"
            role="progressbar"
            aria-label={`${title} completion`}
            aria-valuenow={passed}
            aria-valuemin={0}
            aria-valuemax={checks.length}
          >
            <div
              className="h-full rounded-full bg-primary transition-[width] duration-500"
              style={{ width: `${percent}%` }}
            />
          </div>
          <span className="text-[11px] leading-4 font-semibold text-ink-3 tabular-nums">
            {passed}/{checks.length}
          </span>
        </div>
      </div>
      <ul className="grid grid-cols-1 gap-1.5 p-4 sm:grid-cols-2 sm:p-5">
        {checks.map((name) => (
          <li
            key={name}
            className={`flex items-center gap-2 rounded-ctl border px-2.5 py-2 text-[11px] leading-4 font-medium ${
              done
                ? "border-success-200 bg-success-50 text-success-700"
                : "border-line bg-n-25 text-ink-2"
            }`}
          >
            {done ? (
              <CheckCircleIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
            ) : (
              <ClockIcon className="h-3.5 w-3.5 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
            )}
            {name}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ReadinessDial({ total, merged, failing, ciDone }) {
  const percent = total ? Math.round((merged / total) * 100) : 0;
  const radius = 34;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (percent / 100) * circumference;
  const ready = failing === 0 && ciDone;

  return (
    <aside className="rounded-card border border-line bg-n-25 p-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="eyebrow">Next gate</p>
          <p className="mt-1 text-[15px] leading-5 font-semibold text-ink">
            Environment review
          </p>
        </div>
        <Status value={ready ? "ready" : failing ? "blocked" : "waiting"} />
      </div>

      <div className="mt-4 grid grid-cols-[auto_minmax(0,1fr)] items-center gap-4">
        <svg viewBox="0 0 96 96" className="h-24 w-24" role="img" aria-label={`${percent}% of branches merged`}>
          <circle cx="48" cy="48" r={radius} fill="none" stroke="var(--n-100)" strokeWidth="9" />
          <circle
            cx="48"
            cy="48"
            r={radius}
            fill="none"
            stroke={failing ? "var(--warning-500)" : "var(--primary)"}
            strokeWidth="9"
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={offset}
            transform="rotate(-90 48 48)"
            className="transition-[stroke-dashoffset] duration-500"
          />
          <text x="48" y="44" textAnchor="middle" className="fill-ink text-[17px] font-semibold tabular-nums">
            {percent}%
          </text>
          <text x="48" y="60" textAnchor="middle" className="fill-ink-3 text-[8px] font-semibold uppercase">
            merged
          </text>
        </svg>
        <dl className="grid grid-cols-2 gap-2 text-[12px] leading-4">
          <div>
            <dt className="text-ink-3">Merged</dt>
            <dd className="mt-0.5 font-semibold text-ink tabular-nums">{merged}/{total}</dd>
          </div>
          <div>
            <dt className="text-ink-3">Blocked</dt>
            <dd className="mt-0.5 font-semibold text-ink tabular-nums">{failing}</dd>
          </div>
          <div>
            <dt className="text-ink-3">Post-merge CI</dt>
            <dd className="mt-0.5 font-semibold text-ink tabular-nums">{ciDone ? `${total}/${total}` : `0/${total}`}</dd>
          </div>
          <div>
            <dt className="text-ink-3">Ticket</dt>
            <dd className="mt-0.5 font-semibold text-ink">{ciDone ? "Review" : "Open"}</dd>
          </div>
        </dl>
      </div>
    </aside>
  );
}

function Signal({ label, value, caption, Icon }) {
  return (
    <div className="rounded-ctl border border-line bg-surface px-3 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-semibold uppercase leading-4 tracking-[0.06em] text-ink-3">
          {label}
        </span>
        <Icon className="h-4 w-4 text-ink-3" aria-hidden="true" {...ICON} />
      </div>
      <p className="mt-1.5 text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink tabular-nums">
        {value}
      </p>
      <p className="mt-0.5 text-[11px] leading-4 text-ink-3">{caption}</p>
    </div>
  );
}

export default function TaskPipeline({ system, tasks = pipelineTasks, onContinueToDev, onReturnToWork }) {
  const repaired = repairedTasks.use(system.id);
  const isFailing = (t) => Boolean(t.failure) && !repaired.includes(t.id);
  const failing = tasks.filter(isFailing);
  const repair = (id) => repairedTasks.write(system.id, (current) => [...current, id]);
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState("All tasks");
  const [opened, setOpened] = useState([]);
  const [demoCiDone, setDemoCiDone] = useState(false);
  const [notice, setNotice] = useState("");
  const groups = useMemo(() => ["All tasks", ...new Set(tasks.map((t) => t.group).filter(Boolean))], [tasks]);
  const shown = useMemo(
    () =>
      tasks.filter(
        (t) =>
          (filter === "All tasks" || t.group === filter) &&
          `${t.id} ${t.title} ${t.branch} ${t.group}`.toLowerCase().includes(search.trim().toLowerCase()),
      ),
    [tasks, filter, search],
  );
  const toggle = (id) =>
    setOpened((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  const mergedCount = tasks.length - failing.length;
  const prSignal = failing.length ? "Blocked" : "Passed";

  const exportCsv = () => {
    const rows = [
      ["ID", "Task", "Workstream", "Branch", "PR", "Merge", "Post-merge CI", "Registry", "Ticket"],
      ...shown.map((t) => [
        t.id,
        t.title,
        t.group,
        t.branch,
        failing.includes(t) ? "Failed" : "Passed",
        failing.includes(t) ? "Blocked" : "Merged",
        demoCiDone ? "Passed" : "Waiting",
        demoCiDone ? "Ready" : "Waiting",
        demoCiDone ? "Ready for review" : "In progress",
      ]),
    ];
    const csv = rows
      .map((row) => row.map((cell) => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(","))
      .join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "task-pipeline-mock.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
      <section className="card overflow-hidden">
        <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line px-5 py-5 sm:px-6">
          <div className="min-w-0">
            <p className="eyebrow">Build · Automated delivery</p>
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <h1 className="text-[26px] font-semibold leading-8 tracking-[-0.02em] text-ink">
                Task pipeline
              </h1>
              <span className="tag" data-tone="info">Mock preview</span>
            </div>
            <p className="mt-1.5 max-w-[660px] text-[13px] leading-5 text-ink-2">
              Track automated PR checks, merges and post-merge CI for every coding task.
              This demo uses sample results only.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {onReturnToWork && (
              <button type="button" className="btn btn--ghost btn--sm" onClick={onReturnToWork}>
                Return to saved work
              </button>
            )}
            <button type="button" className="btn btn--secondary btn--sm" onClick={exportCsv}>
              <ArrowDownTrayIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              Export CSV
            </button>
          </div>
        </header>

        <div className="grid gap-4 px-5 py-5 sm:px-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <div className="min-w-0">
            <div
              className={`rounded-ctl border px-4 py-3 ${
                failing.length
                  ? "border-warning-200 bg-warning-50"
                  : "border-success-200 bg-success-50"
              }`}
              role="status"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex min-w-0 items-start gap-2">
                  {failing.length ? (
                    <XMarkIcon className="mt-0.5 h-5 w-5 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                  ) : (
                    <CheckCircleIcon className="mt-0.5 h-5 w-5 shrink-0 text-success-700" aria-hidden="true" {...ICON} />
                  )}
                  <div>
                    <p className="text-[13px] font-semibold leading-5 text-ink">
                      {failing.length
                        ? `${failing.length} of ${tasks.length} pull request failed its checks and is not merged. Repair it on its feature branch.`
                        : `All ${tasks.length} tasks passed PR checks and merged into development`}
                    </p>
                    <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                      Merging is automatic once checks pass. Post-merge CI {demoCiDone ? "has passed in this mock simulation." : "is the next step before environment review."}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn--primary btn--sm shrink-0 max-sm:w-full"
                  disabled={failing.length > 0}
                  title={failing.length ? "Repair the failing pull request first" : undefined}
                  onClick={() =>
                    onContinueToDev
                      ? onContinueToDev()
                      : setNotice("Continue to dev environment is a demo action. Connect onContinueToDev to enable navigation.")
                  }
                >
                  Continue to dev environment
                  <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                </button>
              </div>
            </div>

            <ol className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 2xl:grid-cols-6" aria-label="Pipeline gates">
              <PipelineGate icon={CodeBracketIcon} label="Code" value={`${tasks.length} branches`} caption="Generated" state="done" />
              <PipelineGate icon={ShieldCheckIcon} label="PR checks" value={`${mergedCount}/${tasks.length}`} caption={prSignal} state={failing.length ? "blocked" : "done"} />
              <PipelineGate icon={CheckCircleIcon} label="Merge" value={`${mergedCount}/${tasks.length}`} caption="development" state={failing.length ? "blocked" : "done"} />
              <PipelineGate icon={ClockIcon} label="CI" value={demoCiDone ? `${tasks.length}/${tasks.length}` : `0/${tasks.length}`} caption={demoCiDone ? "Passed" : "Awaiting"} state={demoCiDone ? "done" : "waiting"} />
              <PipelineGate icon={CubeIcon} label="Registry" value={demoCiDone ? "Ready" : "Waiting"} caption="ACR image" state={demoCiDone ? "done" : "waiting"} />
              <PipelineGate icon={TicketIcon} label="Ticket" value={demoCiDone ? "Review" : "Open"} caption="Closure stays separate" state="info" />
            </ol>

            <div className="mt-4 grid grid-cols-2 gap-2 lg:grid-cols-4">
              <Signal label="Coding tasks" value={tasks.length} caption="Included in this pipeline" Icon={CodeBracketIcon} />
              <Signal label="PR checks" value={`${mergedCount}/${tasks.length}`} caption={failing.length ? `${failing.length} failed` : "Passed before merge"} Icon={ShieldCheckIcon} />
              <Signal label="Merged" value={`${mergedCount}/${tasks.length}`} caption="Into development branch" Icon={CheckCircleIcon} />
              <Signal label="Post-merge CI" value={demoCiDone ? `${tasks.length}/${tasks.length}` : `0/${tasks.length}`} caption={demoCiDone ? "Mock checks passed" : "Awaiting execution"} Icon={ClockIcon} />
            </div>
          </div>

          <ReadinessDial
            total={tasks.length}
            merged={mergedCount}
            failing={failing.length}
            ciDone={demoCiDone}
          />
        </div>

        <div className="grid gap-3 border-t border-line px-5 py-5 sm:px-6 lg:grid-cols-2">
          <ChecklistPanel
            title="Pull request checks"
            subtitle="Completed before automatic merge"
            checks={pipelineChecks.pr}
            done
          />
          <ChecklistPanel
            title="Post-merge CI"
            subtitle="Build, security checks and container publishing"
            checks={pipelineChecks.ci}
            done={demoCiDone}
          />
        </div>
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
          <div>
            <p className="eyebrow">Dispatch board</p>
            <h2 className="mt-1 text-[17px] leading-6 font-semibold text-ink">
              Coding tasks
            </h2>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
              View individual branches and their pipeline checkpoints.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => {
                setDemoCiDone((value) => !value);
                setNotice("");
              }}
            >
              <PlayIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              {demoCiDone ? "Reset CI simulation" : "Simulate CI success"}
            </button>
            <span className="tag">{shown.length} of {tasks.length} tasks</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 border-y border-line bg-n-25 px-5 py-3 sm:px-6">
          <div className="relative min-w-[200px] flex-1 sm:max-w-[340px]">
            <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-3" aria-hidden="true" {...ICON} />
            <input
              className="field pl-9"
              aria-label="Search pipeline tasks"
              placeholder="Search tasks or branches..."
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <div className="w-[180px]">
            <Dropdown
              field
              full
              ariaLabel="Filter by workstream"
              label={filter}
              selected={filter}
              items={groups.map((group) => ({ id: group, label: group, onSelect: () => setFilter(group) }))}
            />
          </div>
          {(search || filter !== "All tasks") && (
            <button type="button" className="btn btn--ghost btn--sm" onClick={() => { setSearch(""); setFilter("All tasks"); }}>
              <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              Clear
            </button>
          )}
        </div>

        <div className="grid gap-3 p-4 sm:p-5">
          {shown.map((task) => (
            <TaskCard
              key={task.id}
              task={task}
              expanded={opened.includes(task.id)}
              toggle={() => toggle(task.id)}
              ciDone={demoCiDone}
              failing={isFailing(task)}
              onRepair={() => repair(task.id)}
            />
          ))}
          {!shown.length && (
            <div className="rounded-card border border-dashed border-line-strong bg-n-25 px-6 py-10 text-center">
              <p className="text-[15px] font-semibold text-ink">No tasks match your search.</p>
              <p className="mt-1 text-[13px] text-ink-3">Clear the filters to see the full dispatch board.</p>
              <button type="button" className="btn btn--secondary btn--sm mt-4" onClick={() => { setSearch(""); setFilter("All tasks"); }}>
                Clear filters
              </button>
            </div>
          )}
        </div>

        <div className="flex items-start gap-2 border-t border-line bg-n-25 px-5 py-3 text-[12px] leading-5 text-ink-3 sm:px-6">
          <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <p>Branches merge into development, not main. Ticket closure and production deployment remain separate steps. No real repositories or pipelines are changed in this mock preview.</p>
        </div>
      </section>

      {notice && (
        <div role="status" className="banner" data-tone="info">
          <p className="text-[12px] text-ink-2">{notice}</p>
        </div>
      )}
    </main>
  );
}

function PipelineTick({ label, value }) {
  const Icon = {
    failed: XMarkIcon,
    blocked: ClockIcon,
    passed: CheckCircleIcon,
    merged: CheckCircleIcon,
    ready: CheckCircleIcon,
    review: TicketIcon,
    waiting: ClockIcon,
    progress: TicketIcon,
  }[value] ?? ClockIcon;

  return (
    <li className={`flex items-center gap-2 rounded-ctl border px-2 py-2 ${STAGE_TONE[value] ?? STAGE_TONE.waiting}`}>
      <Icon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0">
        <span className="block text-[10px] font-semibold uppercase leading-4 tracking-[0.06em] opacity-80">
          {label}
        </span>
        <span className="block truncate text-[12px] font-semibold leading-4">
          {value === "progress" ? "Open" : value === "review" ? "Review" : value[0].toUpperCase() + value.slice(1)}
        </span>
      </span>
    </li>
  );
}

function TaskCard({ task, expanded, toggle, ciDone, failing, onRepair }) {
  const pr = failing ? "failed" : "passed";
  const merge = failing ? "blocked" : "merged";
  const ci = failing ? "waiting" : ciDone ? "passed" : "waiting";
  const registry = failing ? "waiting" : ciDone ? "ready" : "waiting";
  const ticket = failing ? "waiting" : ciDone ? "review" : "progress";

  return (
    <article className="relative overflow-hidden rounded-card border border-line bg-surface shadow-xs transition-all duration-150 hover:border-line-strong hover:shadow-md">
      <span
        aria-hidden="true"
        className={`absolute inset-y-0 left-0 w-1 ${failing ? "bg-danger-600" : "bg-success-600"}`}
      />

      <div className="grid gap-4 px-4 py-4 sm:px-5 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1.7fr)_auto] lg:items-center">
        <button
          type="button"
          className="min-w-0 text-left focus-visible:rounded-ctl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"
          onClick={toggle}
          aria-expanded={expanded}
          aria-label={`${expanded ? "Hide" : "Show"} details for ${task.id}`}
        >
          <span className="inline-flex items-center rounded-sm border border-line bg-n-25 px-2 py-0.5 font-mono text-[11px] font-semibold leading-4 text-ink-2 tabular-nums">
            {task.id}
          </span>
          <span className="mt-1.5 block text-[14px] font-semibold leading-5 text-ink">
            {task.title}
          </span>
          <span className="mt-1 block max-w-[320px] truncate font-mono text-[11px] leading-4 text-ink-3" title={task.branch}>
            {task.branch}
          </span>
          <span className="mt-2 inline-flex rounded-xs bg-n-100 px-2 py-1 text-[10px] font-semibold uppercase leading-4 tracking-[0.06em] text-ink-2">
            {task.group}
          </span>
        </button>

        <ol className="grid grid-cols-2 gap-1.5 sm:grid-cols-5" aria-label={`${task.id} pipeline checkpoints`}>
          <PipelineTick label="PR checks" value={pr} />
          <PipelineTick label="Merge" value={merge} />
          <PipelineTick label="CI" value={ci} />
          <PipelineTick label="Registry" value={registry} />
          <PipelineTick label="Ticket" value={ticket} />
        </ol>

        <button
          type="button"
          className="icon-btn justify-self-end"
          onClick={toggle}
          aria-label={`${expanded ? "Collapse" : "Expand"} ${task.id}`}
          aria-expanded={expanded}
        >
          <ChevronRightIcon className={`h-5 w-5 transition-transform duration-150 ${expanded ? "rotate-90" : ""}`} aria-hidden="true" {...ICON} />
        </button>
      </div>

      {expanded && (
        <div className="border-t border-line bg-n-25 px-4 py-4 sm:px-5">
          <div className="grid gap-3 md:grid-cols-[220px_minmax(0,1fr)_240px]">
            <div className="rounded-ctl border border-line bg-surface p-3">
              <p className="eyebrow">Workstream</p>
              <p className="mt-1.5 text-[13px] leading-5 font-semibold text-ink">{task.group}</p>
              <p className="mt-2 text-[11px] leading-4 text-ink-3">Owned by this branch and merged only after required checks pass.</p>
            </div>

            <div className="rounded-ctl border border-line bg-surface p-3">
              <p className="eyebrow">Pull request</p>
              {failing ? (
                <div className="mt-1.5 rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2.5">
                  <p className="text-[13px] leading-5 text-danger-700">
                    <strong className="font-semibold">{task.failure.check} failed.</strong> {task.failure.detail}
                  </p>
                  <p className="mt-1.5 text-[12px] leading-5 text-danger-700/90">
                    Repair path: fix on {task.branch} → push → PR checks run again → merges into development only when they pass.
                  </p>
                  <button type="button" className="btn btn--secondary btn--sm mt-3" onClick={onRepair}>
                    Repair on feature branch and re-run
                  </button>
                </div>
              ) : task.failure ? (
                <p className="mt-1.5 text-[13px] leading-6 text-ink-2">
                  Repaired on {task.branch}. The re-run passed, so the branch was merged into development.
                </p>
              ) : (
                <p className="mt-1.5 text-[13px] leading-6 text-ink-2">
                  All required checks passed. Branch automatically merged.
                </p>
              )}
            </div>

            <div className="rounded-ctl border border-line bg-surface p-3">
              <p className="eyebrow">Next step</p>
              <p className="mt-1.5 text-[13px] leading-6 text-ink-2">
                {ciDone ? "Mock CI complete. Ready for environment review." : "Await post-merge CI and container registry checks."}
              </p>
              {ciDone && (
                <p className="mt-2 inline-flex items-center gap-1.5 text-[12px] font-semibold text-success-700">
                  <CheckCircleIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  Ready for review
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </article>
  );
}
