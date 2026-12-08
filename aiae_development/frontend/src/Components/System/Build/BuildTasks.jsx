import { lazy, Suspense, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircleIcon, CodeBracketIcon } from "@heroicons/react/24/outline";
import PageHeader from "../../Layout/PageHeader";
import Drawer from "../../../util/Drawer";
import PageLoader from "../../../util/PageLoader";
import { buildProgress, runBuild, stopBuild, taskCompleted } from "./buildProgress";
import { buildService, buildTasksFor } from "./buildService";

const CodeEditor = lazy(() => import("../CodeEditor/CodeEditor"));

export function CodeReview({ files, onClose, returnFocus }) {
  useEffect(() => {
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event) => {
      if (event.key === "Escape" && !event.defaultPrevented) onClose();
      if (event.key !== "Tab") return;
      const panel = document.querySelector('[aria-label="Code review"][role="dialog"]');
      if (!panel) return;
      const controls = [...panel.querySelectorAll('button:not(:disabled), input, textarea, [tabindex="0"]')].filter((element) => element.getClientRects().length);
      const first = controls[0];
      const last = controls.at(-1);
      if (!panel.contains(document.activeElement) || (event.shiftKey && document.activeElement === first)) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = overflow;
      document.removeEventListener("keydown", onKey);
      returnFocus?.focus();
    };
  }, [onClose, returnFocus]);
  return <Suspense fallback={<PageLoader label="Opening code editor…" />}><CodeEditor files={files} onClose={onClose} readOnly enableDiff /></Suspense>;
}

export default function BuildTasks({ system }) {
  const { tasks: results, running } = buildProgress.use(system.id);
  const [checksId, setChecksId] = useState(null);
  const [code, setCode] = useState(null);
  const tasks = buildTasksFor(system);
  const completed = tasks.filter((task) => taskCompleted(results[task.id])).length;
  const checkedTask = tasks.find((task) => task.id === checksId);
  const checks = results[checksId]?.checks ?? [];
  const openCode = (taskId, trigger) => setCode({ taskId, trigger, files: taskId && results[taskId]?.files ? results[taskId].files : buildService.getFiles(tasks, taskId) });

  return <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-5">
    <section className="card min-w-0 overflow-hidden">
      <PageHeader eyebrow="Build · Tasks" title="Build" subtitle="Follow each implementation task and inspect all application code."
        stats={[{ label: "Tasks", value: tasks.length }, { label: "Completed", value: completed }]}
        extraActions={<>
          <button type="button" className="btn btn--secondary" onClick={(event) => openCode(null, event.currentTarget)}><CodeBracketIcon className="h-4 w-4 shrink-0" aria-hidden="true" />Browse all code</button>
          {(running || completed < tasks.length) && <button type="button" className="btn btn--primary" onClick={() => running ? stopBuild(system.id) : runBuild(system.id, tasks)}>{running ? "Stop" : "Build all tasks"}</button>}
        </>} />
    </section>

    <section className="card min-w-0 p-5 sm:p-6" aria-label="Build progress">
      <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1" role="status"><strong className="text-[18px] font-semibold tabular-nums text-ink">{completed} / {tasks.length}</strong><span className="text-[13px] text-ink-2">tasks completed</span><span className="tag ml-auto" data-tone="info">Simulation</span></div>
      <progress className="mt-3 h-2 w-full overflow-hidden rounded-full [&::-webkit-progress-bar]:bg-n-100 [&::-webkit-progress-value]:bg-primary [&::-moz-progress-bar]:bg-primary" max={tasks.length || 1} value={completed} aria-label="Completed build tasks" />
      <p className="mt-3 text-[12px] leading-5 text-ink-3">Sample build results for this walkthrough. Independent tasks run in parallel; dependent tasks wait for their prerequisites.</p>
    </section>

    <section className="flex min-w-0 flex-col gap-3" aria-label="Implementation tasks">
      {tasks.map((task) => {
        const result = results[task.id];
        const done = taskCompleted(result);
        const started = result?.status && result.status !== "not-started";
        const taskChecks = result?.checks ?? [];
        const passed = taskChecks.filter((check) => check.status === "passed").length;
        const dependenciesMet = (task.deps ?? []).every((id) => taskCompleted(results[id]));
        return <article key={task.id} className="card grid min-w-0 gap-4 p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:p-6 lg:grid-cols-[minmax(0,1fr)_180px_120px]" aria-labelledby={`build-${task.id}`}>
          <div className="min-w-0"><span className="rounded-xs bg-blue-50 px-1.5 py-1 font-mono text-[11px] text-blue-700">{task.id}</span><h3 id={`build-${task.id}`} className="mt-2 text-[14px] leading-6 font-semibold text-ink [overflow-wrap:anywhere]">{task.title}</h3><p className="mt-1 text-[12px] leading-5 text-ink-3">{(task.reqs ?? []).join(" · ")}{task.deps?.length ? ` · After ${task.deps.join(", ")}` : ""}</p></div>
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2 sm:col-start-1 lg:col-auto lg:flex-col lg:items-start">
            <span className="tag" data-tone={done ? "success" : started ? "info" : undefined}>{done && <CheckCircleIcon className="mr-1 h-3.5 w-3.5" aria-hidden="true" />}{done ? "Completed" : started ? "In progress" : "Not started"}</span>
            <button type="button" className="text-left text-[12px] leading-5 text-ink-2 underline decoration-line-strong underline-offset-4 hover:text-primary" onClick={() => setChecksId(task.id)} aria-label={`View checks for ${task.id}`}>{taskChecks.length ? `${passed} / ${taskChecks.length} checks passed` : "Checks not run"}</button>
            {result?.error && <p className="text-[12px] leading-5 text-danger-700">{result.error}</p>}
          </div>
          <div className="flex items-center gap-2 sm:col-start-2 sm:row-start-1 sm:row-span-2 sm:justify-end lg:col-auto lg:row-auto">
            <button type="button" className="icon-btn" aria-label={`View code and diff for ${task.id}`} title={`View code and diff for ${task.id}`} onClick={(event) => openCode(task.id, event.currentTarget)}><CodeBracketIcon className="h-4 w-4" aria-hidden="true" /></button>
            {!done && <button type="button" className="btn btn--secondary btn--sm" disabled={running || !dependenciesMet} title={!dependenciesMet ? "Complete the task dependencies first." : undefined} onClick={() => runBuild(system.id, tasks, task.id)}>{running && result?.status === "in-progress" && !result.error ? "Building…" : started ? "Retry" : "Build"}</button>}
          </div>
        </article>;
      })}
    </section>

    {tasks.length > 0 && completed === tasks.length && <footer className="card flex flex-wrap items-center justify-between gap-4 p-5"><div><p className="text-[14px] font-semibold text-ink">All simulated task checks passed</p><p className="mt-1 text-[13px] text-ink-2">Continue to application testing and handover.</p></div><Link className="btn btn--primary" to={`/systems/${system.id}/test/final`}>Application Testing &amp; Handover</Link></footer>}

    {checkedTask && <Drawer title={`${checkedTask.id} · Task checks`} description={`${checkedTask.title} · Simulation`} onClose={() => setChecksId(null)}>
      {checks.length ? <div className="space-y-3">{checks.map((check, index) => <div key={check.id ?? index} className="rounded-ctl border border-line p-4"><span className="tag" data-tone={check.status === "passed" ? "success" : "danger"}>{check.status === "passed" ? "Passed" : "Failed"}</span><h3 className="mt-2 text-[14px] font-semibold text-ink">{check.name}</h3>{check.message && <p className="mt-1 text-[13px] leading-5 text-ink-2">{check.message}</p>}</div>)}</div> : <p className="text-[14px] leading-6 text-ink-2">No checks have run for this task yet.</p>}
    </Drawer>}
    {code && <CodeReview files={code.files} returnFocus={code.trigger} onClose={() => setCode(null)} />}
  </div>;
}
