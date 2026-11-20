/* eslint-disable react-refresh/only-export-components --
   The sandbox readiness store lives here with the view that writes it. The
   shared StepCard below is also reused by the synthetic-data view. */
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  CircleStackIcon,
  ClipboardDocumentCheckIcon,
  ClockIcon,
  CodeBracketIcon,
  InformationCircleIcon,
  LinkIcon,
  LockClosedIcon,
  MinusCircleIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import { Link } from "react-router-dom";

import {
  buildCandidateWorkspace,
  buildPlan,
  sandboxBuild,
  syntheticData,
  testScenarios,
} from "../../../data/mockData";
import { CandidateCard } from "../CandidateCard";
import { createSessionStore } from "../../../util/sessionStore";
import { Spinner } from "../../../util/Loader";
import { prototypeProgress } from "../../Design/designProgress";
import { syntheticProgress } from "../Data/dataProgress";
import { testCasesProgress } from "../Requirement/testCasesProgress";
import { buildCandidateProgress } from "./BuildCandidate";

const ICON = { strokeWidth: 1.75 };

/**
 * Completing this Build screen means the readiness review was seen. It does not
 * mean an environment was created: no runner, database or deployment is
 * connected in this prototype.
 */
export const sandboxProgress = createSessionStore(() => ({
  reviewed: false,
  reviewedAt: null,
}));

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

/** The task table both build runs share: one row per step. */
function StepTable({ steps, step, done }) {
  const status = (index) => {
    if (done || (step > 0 && index < step)) return "done";
    if (step > 0 && index === step) return "running";

    return "waiting";
  };

  return (
    <div className="overflow-x-auto border-t border-line">
      <table className="w-full border-collapse text-left sm:min-w-[480px]">
        <thead>
          <tr className="bg-n-25">
            <th scope="col" className="hidden w-[120px] px-5 py-2.5 sm:table-cell">
              <span className="eyebrow">Task ID</span>
            </th>
            <th scope="col" className="px-4 py-2.5 sm:px-3">
              <span className="eyebrow">Task</span>
            </th>
            <th scope="col" className="px-4 py-2.5 text-right sm:w-[150px] sm:px-5">
              <span className="eyebrow">Status</span>
            </th>
          </tr>
        </thead>

        <tbody>
          {steps.map((task, index) => {
            const state = status(index);

            return (
              <tr
                key={task.id}
                className={`border-t border-line ${
                  state === "running" ? "bg-blue-50" : ""
                }`}
              >
                <td className="hidden px-5 py-3 sm:table-cell">
                  <code className="font-mono text-[12px] text-ink-3">
                    TASK-{String(index + 1).padStart(2, "0")}
                  </code>
                </td>
                <td
                  className={`px-4 py-3 sm:px-3 ${
                    state === "running" ? "border-l-2 border-blue-600 pl-3.5 sm:pl-3" : ""
                  }`}
                >
                  <strong
                    className={`text-[13px] leading-5 ${
                      state === "running" ? "text-blue-900" : "text-ink"
                    }`}
                  >
                    {task.label}
                  </strong>
                  {/* The ID column has no room on a phone, so the ID sits under the name. */}
                  <code className="mt-0.5 block font-mono text-[11px] leading-4 text-ink-3 sm:hidden">
                    TASK-{String(index + 1).padStart(2, "0")}
                  </code>
                </td>
                <td className="px-4 py-3 text-right sm:px-5">
                  {state === "done" && (
                    <span className="tag" data-tone="success">
                      <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      Done
                    </span>
                  )}
                  {state === "running" && (
                    <span className="tag" data-tone="ai">
                      <Spinner size={12} />
                      In progress
                    </span>
                  )}
                  {state === "waiting" && (
                    <span className="tag">
                      <MinusCircleIcon
                        className="h-2.5 w-2.5"
                        aria-hidden="true"
                        {...ICON}
                      />
                      Not started
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The agent working through those steps, with how far it has got. */
export function StepCard({ agent, steps, step, done }) {
  const finished = done
    ? steps.length
    : steps.filter((_, index) => step > 0 && index < step).length;
  const running = done || step === 0 ? 0 : 1;
  const waiting = steps.length - finished - running;

  return (
    <article className="card card--flush mx-4 overflow-hidden px-0 py-0 sm:mx-5">
      <header className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700">
            <CodeBracketIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </span>
          <span className="min-w-0">
            <span className="block text-[14px] leading-5 font-semibold text-ink">
              {agent.title}
            </span>
            <span className="block text-[12px] leading-4 text-ink-3">
              {agent.sub}
            </span>
          </span>
        </span>

        <div
          className="flex flex-wrap items-center gap-2"
          role="status"
          aria-label={`${agent.title} progress`}
        >
          <span className="tag" data-tone="success">
            <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            {finished} Done
          </span>
          {running > 0 && (
            <span className="tag" data-tone="ai">
              <Spinner size={12} />
              {running} In progress
            </span>
          )}
          {waiting > 0 && (
            <span className="tag">
              <MinusCircleIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
              {waiting} Not started
            </span>
          )}
        </div>
      </header>

      <StepTable steps={steps} step={step} done={done} />
    </article>
  );
}

function FlowStep({ icon: Icon, title, detail, status, tone }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-3">
      <div className="flex items-start gap-2">
        <span
          className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${
            tone === "done"
              ? "bg-success-50 text-success-700"
              : "bg-n-100 text-ink-3"
          }`}
        >
          <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
        </span>
        <div className="min-w-0">
          <p className="text-[13px] leading-5 font-medium text-ink">{title}</p>
          <p className="mt-0.5 text-[11px] leading-4 text-ink-3">{detail}</p>
        </div>
      </div>
      <span
        className="tag mt-2"
        data-tone={tone === "done" ? "success" : tone === "pending" ? "warning" : undefined}
      >
        {status}
      </span>
    </div>
  );
}

export default function BuildSandbox({ system, onContinue }) {
  const candidate = buildCandidateWorkspace;
  const sandbox = sandboxProgress.use(system.id);
  const approval = buildCandidateProgress.use(system.id);
  const prototype = prototypeProgress.use(system.id);
  const synthetic = syntheticProgress.use(system.id);
  const testCases = testCasesProgress.use(system.id);

  const g9Approved =
    approval.version === candidate.version && Boolean(approval.approved);
  const plannedSteps = sandboxBuild.steps.slice(0, 2);

  const scenarioById = new Map(
    testScenarios.scenarios.map((scenario) => [scenario.id, scenario]),
  );
  const caseRows = buildPlan.tasks.flatMap((task) =>
    task.scenarios.map((caseId) => {
      const scenario = scenarioById.get(caseId);
      return {
        taskId: task.id,
        taskTitle: task.title,
        caseId,
        requirement: scenario?.req ?? task.reqs[0] ?? "—",
        condition: scenario?.data ?? "No data condition recorded",
      };
    }),
  );
  const distinctCases = new Set(caseRows.map((row) => row.caseId)).size;

  const reviewLink = `/systems/${system.id}/build/review`;
  const prototypeLink = `/systems/${system.id}/design/prototype`;
  const accessLink = `/systems/${system.id}/design/architecture?support=access`;
  const dataLink = `/systems/${system.id}/data/model`;
  const casesLink = `/systems/${system.id}/data/cases`;

  const gates = [
    {
      id: "plan",
      label: `Approved Plan v${candidate.planVersion}`,
      detail: `${buildPlan.tasks.length} tasks · order and owners fixed`,
      state: "done",
    },
    {
      id: "candidate",
      label: `Candidate v${candidate.version} frozen`,
      detail: `${candidate.files.length} files with baseline hashes`,
      state: "done",
    },
    {
      id: "g9",
      label: "G9 Build Review",
      detail: g9Approved
        ? "Approved in What Changed"
        : "Awaiting Technical Owner + QA Lead",
      state: g9Approved ? "done" : "pending",
      to: reviewLink,
      linkLabel: g9Approved ? "View approval" : "Open review",
    },
    {
      id: "prototype",
      label: "Prototype sign-off",
      detail: prototype.approved ? "Approved in Design" : "Awaiting Design approval",
      state: prototype.approved ? "done" : "pending",
      to: prototypeLink,
      linkLabel: "Open prototype",
    },
    {
      id: "access",
      label: "Approved access",
      detail: "MetLife confirms identity, scope and permission references",
      state: "pending",
      to: accessLink,
      linkLabel: "Review access notes",
    },
    {
      id: "data",
      label: "Synthetic data accepted",
      detail: synthetic.accepted ? "Accepted in Data" : "Awaiting Data acceptance",
      state: synthetic.accepted ? "done" : "pending",
      to: dataLink,
      linkLabel: "Open Data contracts",
    },
    {
      id: "adapter",
      label: "Isolated execution adapter",
      detail: "No runner is connected; nothing can be executed",
      state: "blocked",
    },
  ];

  const holds = [
    {
      icon: CodeBracketIcon,
      title: "No isolated execution adapter is connected",
      body: "Build, tests, scans, migrations and deployment remain unrun. No production access or environment action is performed.",
    },
    {
      icon: ShieldCheckIcon,
      title: "Preview and access must be confirmed",
      body: "The prototype sign-off and the MetLife access scope are reviewed before a runtime is requested.",
      links: [
        { to: prototypeLink, label: "Prototype" },
        { to: accessLink, label: "Access notes" },
      ],
    },
    {
      icon: CircleStackIcon,
      title: "Database verification needs actual execution",
      body: "Migrations, fresh/upgrade equivalence, constraints and recovery cannot be proven from a local review.",
      links: [{ to: dataLink, label: "Data contracts" }],
    },
  ];

  const continueToTest = () => {
    sandboxProgress.write(system.id, (current) => ({
      ...current,
      reviewed: true,
      reviewedAt: current.reviewedAt ?? Date.now(),
    }));
    onContinue?.();
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4 pb-8">
      <div className="flex items-start gap-2.5 rounded-card border border-blue-200 bg-blue-50 px-5 py-3.5">
        <InformationCircleIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-blue-700"
          aria-hidden="true"
          {...ICON}
        />
        <p className="text-[13px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">Readiness review only.</strong>{" "}
          No runtime, database, deployment or external call is created in this
          prototype. The plan below describes what an isolated adapter would do
          once it is connected.
        </p>
      </div>

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="eyebrow">BUILD / DEV ENVIRONMENT</p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Development environment readiness
            </h2>
            <p className="mt-1.5 max-w-[720px] text-[13px] leading-5 text-ink-2">
              Review the contract an isolated runner would use. Candidate files
              stay local, and no environment exists yet.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <span className="tag" data-tone="warning">
                Not connected
              </span>
              <span className="tag" data-tone="warning">
                Execution unrun
              </span>
              {sandbox.reviewed && (
                <span className="tag" data-tone="success">
                  Readiness reviewed
                </span>
              )}
            </div>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 lg:flex">
            <Stat label="Plan" value={`v${candidate.planVersion}`} />
            <Stat label="Candidate" value={`v${candidate.version}`} />
            <Stat
              label="G9"
              value={g9Approved ? "Approved" : "Awaiting"}
              tone={g9Approved ? "approved" : true}
            />
            <Stat label="Execution" value="Unrun" tone />
          </dl>
        </header>

        <section className="px-5 py-5 sm:px-6" aria-label="Planned isolated execution flow">
          <div className="grid items-stretch gap-2 md:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)_auto_minmax(0,1fr)]">
            <FlowStep
              icon={CodeBracketIcon}
              title="Reviewed candidate"
              detail="Exact files and hashes"
              status="Ready"
              tone="done"
            />
            <ArrowRightIcon
              className="mx-auto h-4 w-4 self-center text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
            <FlowStep
              icon={LockClosedIcon}
              title="Isolated runtime"
              detail="Approved application boundary"
              status="Pending"
              tone="pending"
            />
            <ArrowRightIcon
              className="mx-auto h-4 w-4 self-center text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
            <FlowStep
              icon={ClipboardDocumentCheckIcon}
              title="Actual results"
              detail="Passed, failed or unrun"
              status="Unrun"
            />
          </div>
        </section>
      </article>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <section className="card overflow-hidden" aria-labelledby="planned-steps-title">
          <header className="border-b border-line bg-n-25 px-5 py-3.5 sm:px-6">
            <p className="eyebrow">PLANNED EXECUTION</p>
            <h3 id="planned-steps-title" className="mt-1 text-[15px] leading-5 font-semibold text-ink">
              Runtime and schema steps only
            </h3>
            <p className="mt-1 text-[12px] leading-5 text-ink-3">
              These are the steps an isolated adapter would perform. Nothing has
              started.
            </p>
          </header>

          <table className="w-full min-w-[520px] border-collapse text-left text-[12px]">
            <thead>
              <tr className="bg-n-25">
                {["Step", "Contract", "Status"].map((label) => (
                  <th key={label} scope="col" className="eyebrow px-5 py-2">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[
                { ...plannedSteps[0], contract: "Isolated runtime only · no production access" },
                { ...plannedSteps[1], contract: "Migrations and constraints on a temporary schema" },
              ].map((step, index) => (
                <tr key={step.id} className="border-t border-line align-top">
                  <td className="px-5 py-3">
                    <code className="font-mono text-[11px] text-ink-3">
                      {String(index + 1).padStart(2, "0")}
                    </code>
                    <span className="mt-0.5 block text-[13px] leading-5 font-medium text-ink">
                      {step.label}
                    </span>
                  </td>
                  <td className="px-5 py-3 text-ink-2">{step.contract}</td>
                  <td className="px-5 py-3">
                    <span className="tag">Not run</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-n-25 px-5 py-3 sm:px-6">
            <p className="flex items-start gap-2 text-[12px] leading-5 text-ink-3">
              <InformationCircleIcon
                className="mt-0.5 h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Synthetic data loading and validation are kept separate from this
              readiness review.
            </p>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              disabled
              title="No isolated execution adapter is connected"
            >
              <LockClosedIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
              Start isolated execution
            </button>
          </footer>
        </section>

        <aside className="card px-4 py-4 sm:px-5" aria-labelledby="readiness-gates-title">
          <p className="eyebrow">READINESS GATES</p>
          <h3 id="readiness-gates-title" className="mt-1 text-[15px] leading-5 font-semibold text-ink">
            What must be true
          </h3>
          <ol className="mt-3 space-y-3">
            {gates.map((gate) => (
              <li key={gate.id} className="flex gap-2.5">
                <span
                  className={`mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full ${
                    gate.state === "done"
                      ? "bg-success-50 text-success-700"
                      : gate.state === "blocked"
                        ? "bg-danger-50 text-danger-700"
                        : "bg-warning-50 text-warning-700"
                  }`}
                >
                  {gate.state === "done" ? (
                    <CheckCircleIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  ) : gate.state === "blocked" ? (
                    <LockClosedIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                  ) : (
                    <ClockIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                  )}
                </span>
                <div className="min-w-0">
                  <p className="text-[12px] leading-5 font-medium text-ink">
                    {gate.label}
                  </p>
                  <p className="text-[11px] leading-4 text-ink-3">{gate.detail}</p>
                  {gate.to && (
                    <Link
                      to={gate.to}
                      className="mt-0.5 inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                    >
                      {gate.linkLabel}
                      <ArrowRightIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    </Link>
                  )}
                </div>
              </li>
            ))}
          </ol>
        </aside>
      </div>

      <section className="card px-4 py-4 sm:px-5" aria-labelledby="execution-hold-title">
        <p className="flex items-center gap-2 text-[13px] leading-5 font-semibold text-ink">
          <ShieldCheckIcon
            className="h-4 w-4 shrink-0 text-warning-700"
            aria-hidden="true"
            {...ICON}
          />
          <span id="execution-hold-title">Execution remains on hold</span>
        </p>
        <div className="mt-3 grid gap-2 md:grid-cols-3">
          {holds.map((hold) => (
            <article
              key={hold.title}
              className="rounded-ctl border border-line bg-n-25 px-3 py-3"
            >
              <p className="flex items-start gap-2 text-[12px] leading-5 font-medium text-ink">
                <hold.icon
                  className="mt-0.5 h-4 w-4 shrink-0 text-ink-3"
                  aria-hidden="true"
                  {...ICON}
                />
                {hold.title}
              </p>
              <p className="mt-1.5 text-[11px] leading-4 text-ink-3">{hold.body}</p>
              {hold.links && (
                <p className="mt-2 flex flex-wrap gap-x-3 gap-y-1 border-t border-line pt-2">
                  {hold.links.map((link) => (
                    <Link
                      key={link.to}
                      to={link.to}
                      className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline"
                    >
                      <LinkIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                      {link.label}
                    </Link>
                  ))}
                </p>
              )}
            </article>
          ))}
        </div>
      </section>

      <section className="card px-4 py-4 sm:px-5" aria-labelledby="case-data-title">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="eyebrow">BUILD → TEST HANDOFF</p>
            <h3 id="case-data-title" className="mt-1 text-[15px] leading-5 font-semibold text-ink">
              Case data readiness
            </h3>
            <p className="mt-1 max-w-[720px] text-[12px] leading-5 text-ink-3">
              Task-to-case links from the approved Plan. Expected results stay
              protected; no sample rows are generated or validated here.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <span className="tag" data-tone={testCases.locked ? "success" : undefined}>
              {testCases.locked ? "Cases locked" : "Cases draft"}
            </span>
            <span className="tag" data-tone={synthetic.accepted ? "success" : undefined}>
              {synthetic.accepted ? `Data ${syntheticData.version} accepted` : "Data not accepted"}
            </span>
            <span className="tag">Preparation unrun</span>
          </div>
        </div>

        <div className="mt-3 max-h-64 overflow-auto rounded-ctl border border-line">
          <table className="w-full min-w-[640px] border-collapse text-left text-[12px]">
            <thead className="sticky top-0 z-10 bg-n-25">
              <tr>
                {["Task", "Case", "Required condition", "Preparation"].map((label) => (
                  <th key={label} scope="col" className="eyebrow px-4 py-2 whitespace-nowrap">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {caseRows.map((row) => (
                <tr key={`${row.taskId}-${row.caseId}`} className="border-t border-line align-top">
                  <td className="px-4 py-2.5">
                    <code className="font-mono text-[11px] font-semibold text-ink-2">{row.taskId}</code>
                    <span className="mt-0.5 block max-w-[220px] truncate text-[12px] leading-4 text-ink" title={row.taskTitle}>
                      {row.taskTitle}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">
                    <code className="font-mono text-[11px] font-semibold text-ink-2">{row.caseId}</code>
                    <span className="mt-0.5 block text-[11px] leading-4 text-ink-3">{row.requirement}</span>
                  </td>
                  <td className="px-4 py-2.5 text-ink-2">{row.condition}</td>
                  <td className="px-4 py-2.5">
                    <span className="tag">Not run</span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <footer className="mt-3 flex flex-wrap items-start justify-between gap-2 border-t border-line pt-3 text-[11px] leading-4 text-ink-3">
          <p className="flex items-start gap-1.5">
            <LinkIcon className="mt-0.5 h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
            {caseRows.length} task-to-case links · {distinctCases} distinct cases. An
            isolated data adapter would prepare these later.
          </p>
          <Link
            to={casesLink}
            className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
          >
            Review test cases
            <ArrowRightIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
          </Link>
        </footer>
      </section>

      <CandidateCard
        running={false}
        note="No runtime has started. The commit and branch fields identify the planned source snapshot, not a live deployment."
      />

      <section className="card overflow-hidden" aria-label="Candidate files supplied to execution">
        <header className="border-b border-line px-5 py-3 sm:px-6">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">
            Candidate files supplied to execution
          </h3>
          <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
            These are the exact files and hashes an isolated adapter would
            receive. Nothing is running.
          </p>
        </header>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[560px] border-collapse text-left text-[12px]">
            <thead>
              <tr className="bg-n-25">
                {["File", "Hash", "Tasks"].map((label) => (
                  <th key={label} scope="col" className="eyebrow px-5 py-2">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {candidate.files.map((file) => (
                <tr key={file.path} className="border-t border-line">
                  <td className="px-5 py-2 font-mono text-ink">{file.path}</td>
                  <td className="px-5 py-2 font-mono text-ink-2">{file.hash}</td>
                  <td className="px-5 py-2 text-ink-2">
                    {file.taskIds.join(", ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-5">
        <p className="text-[12px] leading-5 text-ink-2">
          Readiness reviewed. Execution evidence and the development environment
          remain separate steps.
        </p>
        <button
          type="button"
          className="btn btn--primary btn--sm"
          onClick={continueToTest}
        >
          Continue to testing
          <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        </button>
      </section>
    </div>
  );
}
