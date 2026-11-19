import {
  ArrowRightIcon,
  CheckCircleIcon,
  ClockIcon,
  InformationCircleIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";
import { buildCandidateWorkspace, buildPlan } from "../../../data/mockData";
import { buildCandidateProgress } from "./BuildCandidate";

const ICON = { strokeWidth: 1.75 };

/**
 * The Build task pipeline is a read-only traceability view. Tasks are grouped by
 * the approved Plan's phases so the screen reads as a delivery sequence, not a
 * flat list. No branch, pull request, merge or CI image is created here; those
 * capabilities are still pending.
 */
export default function TaskPipeline({ system, onContinueToDev, onReturnToWork }) {
  const candidate = buildCandidateWorkspace;
  const approval = buildCandidateProgress.use(system.id);
  const g9Approved =
    approval.version === candidate.version && Boolean(approval.approved);

  const tasks = buildPlan.tasks.map((task) => {
    const files = candidate.files.filter((file) => file.taskIds.includes(task.id));
    return { ...task, files, proposed: files.length };
  });

  const phases = buildPlan.phases.map((phase) => ({
    ...phase,
    tasks: tasks.filter((task) => task.phase === phase.n),
  }));

  const reviewLink = `/systems/${system.id}/build/review`;

  return (
    <main className="mx-auto flex w-full max-w-[1500px] flex-col gap-4 pb-8 text-ink">
      <section className="card px-4 py-5 sm:px-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="eyebrow">BUILD / TASK PIPELINE</p>
            <h1 className="mt-2 text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink">
              Task pipeline
            </h1>
            <p className="mt-1.5 max-w-[720px] text-[13px] leading-5 text-ink-2">
              Follow the approved Plan phase by phase. Dependency ordering and
              proposed patches stay linked to their task contracts; no branch,
              merge or CI image is created here.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="tag" data-tone="info">
              Plan v{candidate.planVersion}
            </span>
            <span className="tag" data-tone="info">
              Candidate v{candidate.version}
            </span>
            <span className="tag" data-tone="warning">
              Execution unrun
            </span>
          </div>
        </header>

        <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {[
            { label: "Plan phases", value: phases.length },
            { label: "Plan tasks", value: tasks.length },
            { label: "Proposed changes", value: candidate.files.length },
            { label: "Execution", value: "Not run", word: true },
          ].map((stat) => (
            <div
              key={stat.label}
              className="min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-2.5"
            >
              <dt className="text-[10px] font-semibold uppercase tracking-[0.06em] text-ink-3">
                {stat.label}
              </dt>
              <dd
                className={`mt-0.5 font-semibold text-ink tabular-nums ${
                  stat.word ? "text-[14px] leading-6" : "text-[18px] leading-6"
                }`}
              >
                {stat.value}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="flex min-w-0 flex-col gap-3">
          {phases.map((phase) => (
            <section
              key={phase.n}
              className="card overflow-hidden"
              aria-label={`Plan phase ${phase.n}: ${phase.label}`}
            >
              <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line bg-n-25 px-4 py-3 sm:px-5">
                <div className="flex min-w-0 items-center gap-2">
                  <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-primary text-[11px] font-semibold text-white tabular-nums">
                    {phase.n}
                  </span>
                  <div className="min-w-0">
                    <h2 className="truncate text-[14px] leading-5 font-semibold text-ink">
                      {phase.label}
                    </h2>
                    <p className="text-[11px] leading-4 text-ink-3">
                      {phase.tasks.length} tasks · {phase.days} days · {phase.owner}
                    </p>
                  </div>
                </div>
                <span className="tag" data-tone="info">
                  Planned
                </span>
              </header>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[640px] border-collapse text-left text-[12px]">
                  <thead>
                    <tr className="bg-n-25">
                      {["Task", "Depends on", "Patch", "Checks"].map((label) => (
                        <th
                          key={label}
                          scope="col"
                          className="eyebrow px-4 py-2 whitespace-nowrap"
                        >
                          {label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {phase.tasks.map((task) => (
                      <tr key={task.id} className="border-t border-line align-top">
                        <td className="px-4 py-3">
                          <code className="font-mono text-[11px] font-semibold text-ink-2">
                            {task.id}
                          </code>
                          <span className="mt-0.5 block text-[13px] leading-5 font-medium text-ink">
                            {task.title}
                          </span>
                          <span className="mt-0.5 block text-[11px] leading-4 text-ink-3">
                            {task.reqs.join(", ") || "No requirement link"}
                            {task.scenarios.length
                              ? ` · ${task.scenarios.join(", ")}`
                              : ""}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-ink-2">
                          {task.deps.length
                            ? `After ${task.deps.join(", ")}`
                            : "Starts here"}
                        </td>
                        <td className="px-4 py-3">
                          <span
                            className="tag"
                            data-tone={task.proposed ? "info" : undefined}
                          >
                            {task.proposed ? `${task.proposed} proposed` : "Needed"}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <span className="tag">Unrun</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ))}
        </div>

        <aside className="flex flex-col gap-3">
          <section className="card px-4 py-4" aria-label="Where this sits">
            <p className="eyebrow">WHERE THIS SITS</p>
            <h2 className="mt-1 text-[15px] leading-5 font-semibold text-ink">
              From Plan to environment
            </h2>
            <ol className="mt-3 space-y-1">
              {[
                {
                  label: `Plan v${candidate.planVersion}`,
                  detail: "Approved · task order fixed",
                  done: true,
                },
                {
                  label: `Candidate v${candidate.version}`,
                  detail: `${candidate.files.length} proposed files bound to tasks`,
                  done: true,
                },
                {
                  label: "Development checks",
                  detail: "Fixtures attached · nothing executed",
                  state: "waiting",
                },
                {
                  label: "G9 Build Review",
                  detail: g9Approved
                    ? "Approved in What Changed"
                    : "Awaiting approval in What Changed",
                  done: g9Approved,
                  link: reviewLink,
                  linkLabel: "Open review",
                },
                {
                  label: "Development environment",
                  detail: "Next step · no code has run",
                  state: "next",
                },
              ].map((step, index) => (
                <li key={step.label} className="flex gap-2.5">
                  <div className="flex flex-col items-center">
                    <span
                      className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${
                        step.done
                          ? "bg-success-50 text-success-700"
                          : step.state === "next"
                            ? "bg-blue-25 text-blue-700"
                            : "bg-n-100 text-ink-3"
                      }`}
                    >
                      {step.done ? (
                        <CheckCircleIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                      ) : step.state === "next" ? (
                        <ArrowRightIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      ) : (
                        <ClockIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      )}
                    </span>
                    {index < 4 && <span className="w-px flex-1 bg-line" aria-hidden="true" />}
                  </div>
                  <div className="min-w-0 pb-2">
                    <p className="text-[12px] leading-5 font-medium text-ink">
                      {step.label}
                    </p>
                    <p className="text-[11px] leading-4 text-ink-3">{step.detail}</p>
                    {step.link && (
                      <Link
                        to={step.link}
                        className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                      >
                        {step.linkLabel}
                        <ArrowRightIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      </Link>
                    )}
                  </div>
                </li>
              ))}
            </ol>
          </section>

          <section className="card px-4 py-4" aria-label="Human changes stay protected">
            <p className="flex items-center gap-2 text-[13px] leading-5 font-semibold text-ink">
              <ShieldCheckIcon
                className="h-4 w-4 shrink-0 text-success-700"
                aria-hidden="true"
                {...ICON}
              />
              Human changes stay protected
            </p>
            <p className="mt-1.5 text-[12px] leading-5 text-ink-2">
              A patch must match its captured baseline hash. If source bytes or
              approved inputs change, refresh and review the proposal again.
            </p>
          </section>
        </aside>
      </div>

      <section
        className="card px-4 py-4 sm:px-5"
        aria-label="Planned development checks"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <p className="text-[13px] leading-5 font-semibold text-ink">
              Planned development checks
            </p>
            <p className="mt-0.5 text-[11px] leading-4 text-ink-3">
              Fixtures from the Plan-bound candidate. No scan, test or build
              result is produced here.
            </p>
          </div>
          <span className="tag" data-tone="warning">
            No runner
          </span>
        </div>
        <div className="mt-3 grid gap-2 md:grid-cols-3">
          {candidate.checks.map((check) => (
            <div
              key={check.id}
              className="flex items-start gap-2 rounded-ctl border border-line bg-n-25 px-3 py-2.5"
            >
              <ClockIcon
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning-700"
                aria-hidden="true"
                {...ICON}
              />
              <span className="min-w-0">
                <span className="block text-[12px] leading-4 font-medium text-ink">
                  {check.label}
                </span>
                <span className="mt-0.5 block text-[11px] leading-4 text-ink-3">
                  {check.detail}
                </span>
              </span>
            </div>
          ))}
        </div>
      </section>

      <section className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-5">
        <p className="flex items-start gap-2 text-[12px] leading-5 text-ink-2">
          <InformationCircleIcon
            className="mt-0.5 h-4 w-4 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
          <span>
            Task ordering is ready to review. Execution evidence and the
            development environment remain separate steps.
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {onReturnToWork && (
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={onReturnToWork}
            >
              Return to saved work
            </button>
          )}
          <button
            type="button"
            className="btn btn--primary btn--sm"
            onClick={onContinueToDev}
          >
            Continue to dev environment
            <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          </button>
        </div>
      </section>
    </main>
  );
}
