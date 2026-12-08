import NumberedTable from "../../../util/NumberedTable";
import { useMemo, useState } from "react";
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  ClockIcon,
  CurrencyRupeeIcon,
  InformationCircleIcon,
  ListBulletIcon,
  ShieldCheckIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../../util/Dropdown";
import { timeAndBudgetEstimate } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };
const money = (v, currency) => new Intl.NumberFormat("en-IN", {
  style: "currency", currency, maximumFractionDigits: 0,
}).format(v);
const hours = (v) => `${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 1 })} h`;

function Kpi({ label, value, note, Icon, featured = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 p-4">
      <div className="flex items-center justify-between gap-3">
        <span className="text-[12px] font-medium text-ink-3">{label}</span>
        <Icon className={`h-4 w-4 shrink-0 ${featured ? "text-primary-ink" : "text-ink-3"}`} {...ICON} aria-hidden="true" />
      </div>
      <p className="mt-2 text-[21px] font-semibold leading-7 tracking-[-0.02em] text-ink tabular-nums break-words">{value}</p>
      <p className="mt-1 text-[12px] leading-5 text-ink-3">{note}</p>
    </div>
  );
}

function SectionHeading({ icon: Icon, title, subtitle, right }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3 sm:px-6">
      <div className="flex min-w-0 items-start gap-3">
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl border border-blue-100 bg-blue-50 text-primary-ink">
          <Icon className="h-4 w-4" {...ICON} aria-hidden="true" />
        </span>
        <div>
          <h2 className="text-[14px] leading-5 font-semibold text-ink">{title}</h2>
          {subtitle && <p className="mt-1 text-[12px] leading-5 text-ink-3">{subtitle}</p>}
        </div>
      </div>
      {right}
    </div>
  );
}

export default function TimeAndBudget({
  estimate = timeAndBudgetEstimate,
  onApprove,
  onRequestChanges,
  onContinue,
  onReturnToWork,
}) {
  const [expandedAssumptions, setExpandedAssumptions] = useState(false);
  const [taskFilter, setTaskFilter] = useState("All tasks");
  const [query, setQuery] = useState("");
  const [showAllTasks, setShowAllTasks] = useState(true);

  const currency = estimate.currency || "INR";
  const tasks = useMemo(() => estimate.tasks || [], [estimate.tasks]);
  const costs = estimate.costs || [];
  const costMin = costs.reduce((sum, item) => sum + Number(item.min || 0), 0);
  const costMax = costs.reduce((sum, item) => sum + Number(item.max ?? item.min ?? 0), 0);
  const groups = useMemo(() => ["All tasks", ...new Set(tasks.map((task) => task.group).filter(Boolean))], [tasks]);
  const shownTasks = useMemo(() => tasks.filter((task) =>
    (taskFilter === "All tasks" || task.group === taskFilter) &&
    `${task.id} ${task.title} ${task.owner}`.toLowerCase().includes(query.trim().toLowerCase()),
  ), [tasks, taskFilter, query]);
  const visibleTasks = showAllTasks ? shownTasks : shownTasks.slice(0, 7);
  const complete = Math.min(Number(estimate.completedTasks || 0), tasks.length);
  const isApproved = estimate.status === "approved";

  const exportCsv = () => {
    const encode = (value) => `"${String(value ?? "").replaceAll('"', '""')}"`;
    const rows = [
      ["Task ID", "Task", "Group", "Owner", "Working hours", "Duration"],
      ...tasks.map((t) => [t.id, t.title, t.group, t.owner, t.hours, t.duration]),
      [],
      ["Cost item", "Basis", "Min cost", "Max cost"],
      ...costs.map((c) => [c.name, c.detail, c.min, c.max]),
      ["Estimated total", "", costMin, costMax],
    ];
    const csv = rows.map((r) => r.map(encode).join(",")).join("\r\n");
    const url = URL.createObjectURL(new Blob(["\uFEFF", csv], { type: "text/csv;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "time-and-budget-estimate.csv";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Time and budget
              <span className="tag" data-tone={isApproved ? "success" : "ai"}>
                {isApproved ? "Approved" : "AI Draft"}
              </span>
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              AI-generated estimates for project effort, delivery resources and costs. Review the assumptions before approving.
            </p>
          </div>
          <dl className="grid shrink-0 grid-cols-3 gap-2">
            {[
              { label: "Tasks", value: tasks.length },
              { label: "Cost items", value: costs.length },
              { label: "Completed", value: `${complete}/${tasks.length}` },
            ].map((stat) => (
              <div key={stat.label} className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3">
                <dt className="eyebrow max-sm:tracking-[0.02em]">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">{stat.value}</dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3 sm:px-6">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">Estimate overview</h3>
          <div className="flex flex-wrap items-center gap-2">
            {onReturnToWork && (
              <button type="button" className="link-btn text-[13px]" onClick={onReturnToWork}>Return to saved work</button>
            )}
            <button type="button" className="btn btn--secondary btn--sm" onClick={exportCsv}>
              <ArrowDownTrayIcon className="h-4 w-4" {...ICON} aria-hidden="true" />
              Export estimate
            </button>
          </div>
        </div>
        <div className="flex flex-col gap-4 px-5 py-5 sm:px-6">
          <div className="banner" data-tone="ai">
            <div className="flex items-start gap-2">
              <SparklesIcon className="mt-0.5 h-4 w-4 shrink-0 text-ai-600" {...ICON} aria-hidden="true" />
              <div className="min-w-0">
                <p className="text-[13px] font-semibold leading-5 text-ink">AIAE estimated {tasks.length} project tasks</p>
                <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                  Estimates are for planning, not guaranteed delivery dates or approved costs. Responsible owners must approve before execution.
                </p>
              </div>
            </div>
          </div>
          <section aria-label="Estimate metrics" className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Kpi label="Tasks in scope" value={tasks.length} note={`${complete} completed · ${Math.max(tasks.length - complete, 0)} remaining`} Icon={ListBulletIcon} />
            <Kpi label="Typical working time" value={hours(estimate.workingHours)} note="Estimated AIAE working effort" Icon={ClockIcon} />
            <Kpi label="Cautious working time" value={hours(estimate.cautiousHours)} note="Includes checks, fixes and retesting" Icon={ArrowPathIcon} />
            <Kpi label="Estimated project cost" value={`${money(costMin, currency)}–${money(costMax, currency)}`} note="Based on the itemized estimate" Icon={CurrencyRupeeIcon} />
          </section>
        </div>

        {/* All estimate details remain within the same white page card,
            matching the TestScenarios layout and header hierarchy. */}
        <div className="flex flex-col gap-4 border-t border-line px-5 py-5 sm:px-6">
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_310px]">
        <section className="card min-w-0 overflow-hidden">
          <SectionHeading icon={ListBulletIcon} title="Task-level effort" subtitle="AI-estimated working hours for individual tasks, plus human-owned activities." right={<span className="tag">{shownTasks.length} tasks</span>} />
          <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3 sm:px-5">
            <input aria-label="Search tasks" className="field min-w-[180px] max-w-[300px] flex-1" placeholder="Search tasks..." value={query} onChange={(e) => setQuery(e.target.value)} />
            <Dropdown
              label={taskFilter}
              ariaLabel="Filter tasks by workstream"
              field
              width={200}
              selected={taskFilter}
              items={groups.map((group) => ({
                id: group,
                label: group,
                onSelect: () => setTaskFilter(group),
              }))}
            />
          </div>
          <div className="overflow-x-auto">
            <NumberedTable className="w-full min-w-[560px] border-collapse text-left">
              <thead className="bg-n-25 text-[11px] font-semibold text-ink-3">
                <tr>
                  <th className="px-4 py-3 font-medium sm:px-5">Task</th>
                  <th className="px-3 py-3 font-medium">Workstream</th>
                  <th className="px-3 py-3 font-medium">Owner</th>
                  <th className="px-4 py-3 text-right font-medium sm:pr-5">Effort</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {visibleTasks.map((task) => <tr key={task.id} className="hover:bg-n-25">
                  <td className="px-4 py-3 sm:px-5"><div className="flex items-start gap-3"><span className="mt-0.5 shrink-0 font-mono text-[11px] text-ink-3">{task.id}</span><span className="text-[12px] font-medium leading-5 text-ink">{task.title}</span></div></td>
                  <td className="px-3 py-3"><span className="text-[12px] text-ink-2">{task.group || "—"}</span></td>
                  <td className="px-3 py-3"><span className="text-[12px] text-ink-2">{task.owner}</span></td>
                  <td className="whitespace-nowrap px-4 py-3 text-right text-[12px] font-semibold tabular-nums text-ink sm:pr-5">{task.hours == null ? task.duration || "—" : hours(task.hours)}</td>
                </tr>)}
                {shownTasks.length === 0 && <tr><td colSpan={4} className="px-5 py-10 text-center text-[13px] text-ink-3">No matching tasks.</td></tr>}
              </tbody>
            </NumberedTable>
          </div>
          {shownTasks.length > 7 && <button type="button" className="flex w-full items-center justify-center gap-2 border-t border-line bg-n-25 px-4 py-3 text-[12px] font-medium text-primary-ink hover:bg-blue-50" onClick={() => setShowAllTasks((v) => !v)}>
            {showAllTasks ? "Show fewer tasks" : `View all ${shownTasks.length} tasks`}
            <ChevronDownIcon className={`h-4 w-4 transition-transform ${showAllTasks ? "rotate-180" : ""}`} {...ICON}/>
          </button>}
        </section>

        <aside className="flex min-w-0 flex-col gap-4">
          <section className="card overflow-hidden">
            <SectionHeading icon={ClockIcon} title="Effort breakdown" />
            <div className="space-y-4 p-4 sm:p-5">
              <div><p className="text-[12px] text-ink-3">AI working-time range</p><p className="mt-1 text-[20px] font-semibold text-ink tabular-nums">{hours(estimate.workingHours)}–{hours(estimate.cautiousHours)}</p><div className="mt-3 h-2 overflow-hidden rounded-full bg-n-100"><div className="h-full rounded-full bg-primary" style={{ width: `${Math.min(100, (Number(estimate.workingHours) / Math.max(1, Number(estimate.cautiousHours))) * 100)}%` }}/></div><p className="mt-2 text-[11px] text-ink-3">Typical relative to cautious scenario</p></div>
              <div className="border-t border-line pt-3"><p className="text-[12px] text-ink-3">Dev-container usage</p><p className="mt-1 text-[18px] font-semibold text-ink tabular-nums">{hours(estimate.containerHours?.min || 0)}–{hours(estimate.containerHours?.max || 0)}</p><p className="mt-1 text-[11px] leading-4 text-ink-3">Infrastructure usage; not additional person-hours.</p></div>
              <div className="border-t border-line pt-3"><p className="text-[12px] text-ink-3">Human handover / testing</p><p className="mt-1 text-[13px] font-medium text-ink">Shown separately in the task plan</p></div>
            </div>
          </section>
          <section className="card p-4 sm:p-5">
            <div className="flex items-start gap-2"><ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" {...ICON}/><div><h3 className="text-[13px] font-semibold text-ink">Approval checkpoint</h3><p className="mt-1 text-[12px] leading-5 text-ink-2">AIAE estimates the work. The responsible owners approve scope, time and budget before execution.</p></div></div>
            <div className="mt-4 space-y-2">
              {isApproved ? <>
                <span className="inline-flex items-center gap-2 text-[12px] font-semibold text-success-700"><CheckCircleIcon className="h-4 w-4"/> Estimate approved</span>
                {onContinue && <button type="button" className="btn btn--primary btn--block" onClick={onContinue}>Continue to test scenarios</button>}
              </> : <>
                {onApprove && <button type="button" className="btn btn--primary btn--block" onClick={() => onApprove(estimate)}><CheckCircleIcon className="h-4 w-4" /> Approve estimate</button>}
                {onRequestChanges && <button type="button" className="btn btn--secondary btn--block" onClick={() => onRequestChanges()}><ChatBubbleLeftRightIcon className="h-4 w-4" /> Request changes</button>}
              </>}
              {!onApprove && !onRequestChanges && !isApproved && <p className="text-[11px] text-ink-3">Read-only preview. Connect approval handlers to enable actions.</p>}
            </div>
          </section>
        </aside>
      </div>

      <section className="card overflow-hidden">
        <SectionHeading icon={CurrencyRupeeIcon} title="Itemized cost estimate" subtitle="Transparent cost basis, grouped by expected infrastructure and delivery services." right={<span className="tag" data-tone="ai">Estimated · {currency}</span>} />
        <div className="overflow-x-auto"><NumberedTable className="w-full min-w-[620px] border-collapse text-left">
          <thead className="bg-n-25 text-[11px] text-ink-3"><tr><th className="px-4 py-3 font-medium sm:px-5">Cost item</th><th className="px-4 py-3 font-medium">Estimate basis</th><th className="px-4 py-3 text-right font-medium sm:pr-5">Range</th></tr></thead>
          <tbody className="divide-y divide-line">{costs.map((cost) => <tr key={cost.id || cost.name} className="hover:bg-n-25"><td className="px-4 py-3 text-[12px] font-medium text-ink sm:px-5">{cost.name}</td><td className="px-4 py-3 text-[12px] leading-5 text-ink-2">{cost.detail}</td><td className="whitespace-nowrap px-4 py-3 text-right text-[12px] font-medium tabular-nums text-ink sm:pr-5">{money(cost.min, currency)}{cost.min !== cost.max ? `–${money(cost.max, currency)}` : ""}</td></tr>)}</tbody>
          <tfoot><tr className="border-t border-line-strong bg-blue-25"><td colSpan={2} className="px-4 py-4 text-[13px] font-semibold text-ink sm:px-5">Estimated total</td><td className="whitespace-nowrap px-4 py-4 text-right text-[17px] font-semibold tabular-nums text-ink sm:pr-5">{money(costMin, currency)}–{money(costMax, currency)}</td></tr></tfoot>
        </NumberedTable></div>
        <button type="button" aria-expanded={expandedAssumptions} className="flex w-full items-center justify-between gap-3 border-t border-line px-4 py-3 text-left text-[12px] font-medium text-primary-ink hover:bg-n-25 sm:px-5" onClick={() => setExpandedAssumptions((v) => !v)}>
          <span className="inline-flex items-center gap-2"><InformationCircleIcon className="h-4 w-4" {...ICON}/> How this estimate was calculated &amp; assumptions</span>
          <ChevronRightIcon className={`h-4 w-4 shrink-0 transition-transform ${expandedAssumptions ? "rotate-90" : ""}`} {...ICON}/>
        </button>
        {expandedAssumptions && <div className="border-t border-line bg-n-25 px-5 py-4"><ul className="list-disc space-y-2 pl-4 text-[12px] leading-5 text-ink-2">{(estimate.assumptions || []).map((item, index) => <li key={index}>{item}</li>)}</ul></div>}
      </section>

      <section className="card overflow-hidden">
        <SectionHeading icon={ArrowPathIcon} title="Forecast vs. actuals" subtitle="Actual values should update from execution events and billing records, not from this estimate." right={<span className="tag">{complete} / {tasks.length} completed</span>}/>
        <div className="grid gap-4 p-4 sm:grid-cols-3 sm:p-5">
          <div><p className="text-[12px] text-ink-3">Tasks completed</p><p className="mt-1 text-[19px] font-semibold tabular-nums text-ink">{complete} <span className="text-[13px] font-medium text-ink-3">/ {tasks.length}</span></p><div className="mt-3 h-2 overflow-hidden rounded-full bg-n-100"><div className="h-full rounded-full bg-primary" style={{width: `${tasks.length ? (100 * complete / tasks.length) : 0}%`}} /></div></div>
          <div><p className="text-[12px] text-ink-3">Actual working time</p><p className="mt-1 text-[19px] font-semibold tabular-nums text-ink">{hours(estimate.actualHours || 0)}</p><p className="mt-1 text-[11px] text-ink-3">Tracked after work starts</p></div>
          <div><p className="text-[12px] text-ink-3">Actual cost so far</p><p className="mt-1 text-[19px] font-semibold tabular-nums text-ink">{money(estimate.actualCost || 0, currency)}</p><p className="mt-1 text-[11px] text-ink-3">Reconciled from usage records</p></div>
        </div>
      </section>
        </div>
      </article>
    </main>
  );
}
