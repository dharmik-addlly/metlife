import { useMemo, useState } from "react";
import { createSessionStore } from "../../../util/sessionStore";
import {
  ArrowDownTrayIcon, ArrowPathIcon, ArrowRightIcon, CheckCircleIcon,
  ChevronRightIcon, ClockIcon, CodeBracketIcon,
  InformationCircleIcon, MagnifyingGlassIcon, PlayIcon, ShieldCheckIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";

import { pipelineChecks, pipelineTasks } from "../../../data/mockData";
import Dropdown from "../../../util/Dropdown";

const ICON = { strokeWidth: 1.75 };

/** Tasks whose failing pull request was repaired on its feature branch. */
const repairedTasks = createSessionStore(() => []);

function Status({ value }) {
  const styles = {
    failed: ["danger", "Failed", XMarkIcon],
    blocked: ["warning", "Blocked", ClockIcon],
    passed: ["success", "Passed", CheckCircleIcon],
    merged: ["success", "Merged", CheckCircleIcon],
    waiting: [null, "Waiting", ClockIcon],
    running: ["info", "Running", ArrowPathIcon],
    ready: ["success", "Ready", CheckCircleIcon],
    progress: ["info", "In progress", ClockIcon],
  };
  const [tone, label, Icon] = styles[value] || styles.waiting;
  return <span className="tag" {...(tone ? { "data-tone": tone } : {})}><Icon className={`h-3 w-3 ${value === "running" ? "animate-spin" : ""}`} {...ICON} />{label}</span>;
}

function Stat({ label, value, caption, Icon }) {
  return <div className="min-w-0 rounded-ctl border border-line bg-n-25 p-4">
    <div className="flex items-center justify-between gap-2"><span className="text-[12px] font-medium text-ink-3">{label}</span><Icon className="h-4 w-4 text-ink-3" {...ICON} /></div>
    <div className="mt-2 text-[23px] font-semibold tracking-[-0.02em] text-ink tabular-nums">{value}</div>
    <div className="mt-1 text-[12px] text-ink-3">{caption}</div>
  </div>;
}

function ChecksCard({ title, subtitle, checks, done }) {
  return <section className="card min-w-0 overflow-hidden">
    <div className="border-b border-line px-4 py-3 sm:px-5">
      <div className="flex items-center justify-between gap-2"><h3 className="text-[13px] font-semibold text-ink">{title}</h3><Status value={done ? "passed" : "waiting"} /></div>
      <p className="mt-1 text-[12px] text-ink-3">{subtitle}</p>
    </div>
    <div className="flex flex-wrap gap-1.5 p-4 sm:p-5">{checks.map((name) => <span key={name} className={`rounded-ctl border px-2 py-1 text-[11px] font-medium ${done ? "border-success-200 bg-success-50 text-success-700" : "border-line bg-n-25 text-ink-2"}`}>{name}</span>)}</div>
  </section>;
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
  const groups = useMemo(() => ["All tasks", ...new Set(tasks.map(t => t.group).filter(Boolean))], [tasks]);
  const shown = useMemo(() => tasks.filter(t =>
    (filter === "All tasks" || t.group === filter) &&
    `${t.id} ${t.title} ${t.branch} ${t.group}`.toLowerCase().includes(search.trim().toLowerCase())
  ), [tasks, filter, search]);
  const toggle = id => setOpened(prev => prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]);
  const exportCsv = () => {
    const rows = [["ID", "Task", "Workstream", "Branch", "PR", "Merge", "Post-merge CI", "Registry", "Ticket"], ...shown.map(t => [t.id, t.title, t.group, t.branch, "Passed", "Merged", demoCiDone ? "Passed" : "Waiting", demoCiDone ? "Ready" : "Waiting", demoCiDone ? "Ready for review" : "In progress"])];
    const csv = rows.map(row => row.map(cell => `"${String(cell ?? "").replaceAll('"', '""')}"`).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = "task-pipeline-mock.csv"; a.click(); URL.revokeObjectURL(url);
  };
  return <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
    <article className="card overflow-hidden">
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-line px-5 py-5 sm:px-6">
        <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><h1 className="text-[22px] font-semibold leading-8 tracking-[-0.02em] text-ink">Task pipeline</h1><span className="tag" data-tone="info">Mock preview</span></div>
          <p className="mt-1.5 max-w-[650px] text-[13px] leading-5 text-ink-2">Track automated PR checks, merges and post-merge CI for every coding task. This demo uses sample results only.</p></div>
        <div className="flex flex-wrap items-center gap-2">{onReturnToWork && <button type="button" className="btn btn--ghost btn--sm" onClick={onReturnToWork}>Return to saved work</button>}<button type="button" className="btn btn--secondary btn--sm" onClick={exportCsv}><ArrowDownTrayIcon className="h-4 w-4" {...ICON}/>Export CSV</button></div>
      </header>

      <div className="space-y-4 px-5 py-5 sm:px-6">
        <div className="banner" data-tone={failing.length ? "warning" : "success"}><div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-start gap-2"><CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-700" {...ICON} /><div><p className="text-[13px] font-semibold text-ink">{failing.length ? `${failing.length} of ${tasks.length} pull request failed its checks and is not merged. Repair it on its feature branch.` : `All ${tasks.length} tasks passed PR checks and merged into development`}</p><p className="mt-1 text-[12px] leading-5 text-ink-2">Merging is automatic once checks pass. Post-merge CI {demoCiDone ? "has passed in this mock simulation." : "is the next step before environment review."}</p></div></div>
          <button type="button" className="btn btn--primary btn--sm" disabled={failing.length > 0} title={failing.length ? "Repair the failing pull request first" : undefined} onClick={() => onContinueToDev ? onContinueToDev() : setNotice("Continue to dev environment is a demo action. Connect onContinueToDev to enable navigation.")}>Continue to dev environment <ArrowRightIcon className="h-4 w-4" {...ICON}/></button>
        </div></div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <Stat label="Coding tasks" value={tasks.length} caption="Included in this pipeline" Icon={CodeBracketIcon}/>
          <Stat label="PR checks" value={`${tasks.length - failing.length}/${tasks.length}`} caption={failing.length ? `${failing.length} failed` : "Passed before merge"} Icon={ShieldCheckIcon}/>
          <Stat label="Merged" value={`${tasks.length - failing.length}/${tasks.length}`} caption="Into development branch" Icon={CheckCircleIcon}/>
          <Stat label="Post-merge CI" value={demoCiDone ? `${tasks.length}/${tasks.length}` : `0/${tasks.length}`} caption={demoCiDone ? "Mock checks passed" : "Awaiting execution"} Icon={ClockIcon}/>
        </div>

        <div className="grid gap-3 lg:grid-cols-2">
          <ChecksCard title="Pull request checks" subtitle="Completed before automatic merge" checks={pipelineChecks.pr} done />
          <ChecksCard title="Post-merge CI" subtitle="Build, security checks and container publishing" checks={pipelineChecks.ci} done={demoCiDone}/>
        </div>
      </div>

      <section className="border-t border-line">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 sm:px-6">
          <div><h2 className="text-[14px] font-semibold text-ink">Coding tasks</h2><p className="mt-1 text-[12px] text-ink-3">View individual branches and their pipeline checkpoints.</p></div>
          <div className="flex flex-wrap items-center gap-2"><button type="button" className="btn btn--secondary btn--sm" onClick={() => {setDemoCiDone(v => !v); setNotice("");}}><PlayIcon className="h-4 w-4" {...ICON}/>{demoCiDone ? "Reset CI simulation" : "Simulate CI success"}</button><span className="tag">{shown.length} of {tasks.length} tasks</span></div>
        </div>
        <div className="flex flex-wrap items-center gap-2 border-y border-line bg-n-25 px-5 py-3 sm:px-6">
          <div className="relative min-w-[200px] flex-1 sm:max-w-[340px]"><MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-ink-3"/><input className="field pl-9" aria-label="Search pipeline tasks" placeholder="Search tasks or branches..." value={search} onChange={e => setSearch(e.target.value)}/></div>
          <div className="w-[170px]"><Dropdown field full ariaLabel="Filter by workstream" label={filter} selected={filter} items={groups.map(group => ({ id: group, label: group, onSelect: () => setFilter(group) }))} /></div>
          {(search || filter !== "All tasks") && <button type="button" className="btn btn--ghost btn--sm" onClick={() => {setSearch(""); setFilter("All tasks");}}><XMarkIcon className="h-4 w-4"/>Clear</button>}
        </div>
        <div className="overflow-x-auto"><table className="w-full min-w-[930px] border-collapse text-left">
          <thead className="bg-n-25 text-[11px] text-ink-3"><tr><th className="px-5 py-3 font-medium sm:px-6">Task / branch</th><th className="px-3 py-3 font-medium">PR checks</th><th className="px-3 py-3 font-medium">Merge</th><th className="px-3 py-3 font-medium">Post-merge CI</th><th className="px-3 py-3 font-medium">Registry</th><th className="px-3 py-3 font-medium">Ticket</th><th className="w-10 px-3 py-3"><span className="sr-only">Details</span></th></tr></thead>
          <tbody className="divide-y divide-line">{shown.map(t => <FragmentRow key={t.id} task={t} expanded={opened.includes(t.id)} toggle={() => toggle(t.id)} ciDone={demoCiDone} failing={isFailing(t)} onRepair={() => repair(t.id)} />)}
            {!shown.length && <tr><td colSpan={7} className="px-5 py-12 text-center text-[13px] text-ink-3">No tasks match your search.</td></tr>}
          </tbody>
        </table></div>
        <div className="flex items-start gap-2 border-t border-line bg-n-25 px-5 py-3 text-[12px] leading-5 text-ink-3 sm:px-6"><InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" {...ICON}/><p>Branches merge into development, not main. Ticket closure and production deployment remain separate steps. No real repositories or pipelines are changed in this mock preview.</p></div>
      </section>
    </article>
    {notice && <div role="status" className="banner" data-tone="info"><p className="text-[12px] text-ink-2">{notice}</p></div>}
  </main>;
}

function FragmentRow({ task, expanded, toggle, ciDone, failing, onRepair }) {
  return <><tr className="hover:bg-n-25">
    <td className="px-5 py-3 sm:px-6"><button type="button" className="w-full text-left" onClick={toggle} aria-expanded={expanded} aria-label={`${expanded ? "Hide" : "Show"} details for ${task.id}`}><span className="font-mono text-[11px] text-ink-3">{task.id}</span><span className="mt-0.5 block text-[12px] font-semibold leading-5 text-ink">{task.title}</span><span className="mt-1 block max-w-[300px] truncate font-mono text-[11px] text-ink-3" title={task.branch}>{task.branch}</span></button></td>
    <td className="px-3 py-3"><Status value={failing ? "failed" : "passed"}/></td><td className="px-3 py-3"><Status value={failing ? "blocked" : "merged"}/></td><td className="px-3 py-3"><Status value={failing ? "waiting" : ciDone ? "passed" : "waiting"}/></td><td className="px-3 py-3"><Status value={failing ? "waiting" : ciDone ? "ready" : "waiting"}/></td><td className="px-3 py-3"><Status value={failing ? "waiting" : ciDone ? "ready" : "progress"}/></td>
    <td className="px-3 py-3"><button type="button" className="icon-btn" onClick={toggle} aria-label={`${expanded ? "Collapse" : "Expand"} ${task.id}`} aria-expanded={expanded}><ChevronRightIcon className={`h-4 w-4 transition-transform ${expanded ? "rotate-90" : ""}`}/></button></td>
  </tr>{expanded && <tr><td colSpan={7} className="bg-n-25 px-5 py-4 sm:px-6"><div className="grid gap-3 rounded-ctl border border-line bg-surface p-4 md:grid-cols-3"><div><p className="text-[11px] font-semibold uppercase tracking-wide text-ink-3">Workstream</p><p className="mt-1 text-[12px] text-ink">{task.group}</p></div><div><p className="text-[11px] font-semibold uppercase tracking-wide text-ink-3">Pull request</p>{failing ? <div className="mt-1 text-[12px] text-ink-2"><p><strong className="font-semibold text-danger-700">{task.failure.check} failed.</strong> {task.failure.detail}</p><p className="mt-1 text-ink-3">Repair path: fix on {task.branch} → push → PR checks run again → merges into development only when they pass.</p><button type="button" className="btn btn--secondary btn--sm mt-2" onClick={onRepair}>Repair on feature branch and re-run</button></div> : task.failure ? <p className="mt-1 text-[12px] text-ink-2">Repaired on {task.branch}. The re-run passed, so the branch was merged into development.</p> : <p className="mt-1 text-[12px] text-ink-2">All required checks passed. Branch automatically merged.</p>}</div><div><p className="text-[11px] font-semibold uppercase tracking-wide text-ink-3">Next step</p><p className="mt-1 text-[12px] text-ink-2">{ciDone ? "Mock CI complete. Ready for environment review." : "Await post-merge CI and container registry checks."}</p></div></div></td></tr>}</>;
}
