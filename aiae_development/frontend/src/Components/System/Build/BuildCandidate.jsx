/* eslint-disable react-refresh/only-export-components --
   The candidate view and its G9 sign-off store live together because the Build
   rail and this screen must read the same approval record. */
/* UI-only Build Candidate workspace.
   The mock fixture links an approved Plan to the exact files a reviewer is
   asked to inspect. No repository is read or written, no check is run and no
   approval is saved; the backend will own those records when it is connected. */
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDownTrayIcon,
  ArrowPathIcon,
  ArrowRightIcon,
  CheckIcon,
  ChevronDownIcon,
  ClockIcon,
  CodeBracketIcon,
  InformationCircleIcon,
  LockClosedIcon,
  ShieldCheckIcon,
  UserIcon,
} from "@heroicons/react/24/outline";
import { buildCandidateWorkspace, buildPlan } from "../../../data/mockData";
import Dialog from "../../../util/Dialog";
import { createSessionStore } from "../../../util/sessionStore";

const ICON = { strokeWidth: 1.75 };

/** A local walkthrough of how this mock candidate is assembled. It is not a
    coding run: nothing is compiled, executed or written to a repository. */
const PREPARATION_STEPS = [
  {
    label: "Bind the Plan",
    detail: "Lock the approved task contracts and permitted files.",
  },
  {
    label: "Record snapshots",
    detail: "Capture the exact baseline for every permitted file.",
  },
  {
    label: "Propose changes",
    detail: "Attach bounded add, modify or delete proposals.",
  },
  {
    label: "Attach check fixtures",
    detail: "Keep mock check results beside this version.",
  },
  {
    label: "Ready for review",
    detail: "Hand the exact version to the G9 reviewers.",
  },
];

/**
 * The G9 Build Review sign-off, kept outside the view so moving between Build
 * tabs does not lose the two approvals. Like every record on this screen, it is
 * session-only mock state; a backend will own the real decision later.
 */
export const buildCandidateProgress = createSessionStore(() => ({
  version: buildCandidateWorkspace.version,
  signoffs: {},
  approved: false,
}));

const tasks = buildPlan.tasks.map((task) => {
  const files = buildCandidateWorkspace.files.filter((file) =>
    file.taskIds.includes(task.id),
  );

  return {
    ...task,
    files,
    changes: files.length,
  };
});

function Stat({ label, value, word = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
      <dt className="eyebrow">{label}</dt>
      <dd
        className={`mt-1 text-[15px] leading-5 font-semibold tabular-nums ${
          word ? "text-[13px] text-success-700" : "text-ink"
        }`}
      >
        {value}
      </dd>
    </div>
  );
}

function TaskRow({ task, index, expanded, onToggle }) {
  return (
    <li className="border-t border-line first:border-t-0">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={onToggle}
        className="flex w-full items-start gap-3 px-4 py-3.5 text-left transition-colors duration-150 hover:bg-n-25 sm:px-5"
      >
        <span className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-n-100 text-[11px] font-semibold text-ink-2 tabular-nums">
          {String(index + 1).padStart(2, "0")}
        </span>

        <span className="min-w-0 flex-1">
          <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <code className="font-mono text-[11px] text-ink-3">{task.id}</code>
            <strong className="text-[13px] leading-5 font-semibold text-ink">
              {task.title}
            </strong>
          </span>
          <span className="mt-1 block text-[12px] leading-5 text-ink-2">
            {task.description}
          </span>
          <span className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] leading-4 text-ink-3">
            <span className="inline-flex items-center gap-1">
              <UserIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
              {task.owner}
            </span>
            <span className="inline-flex items-center gap-1">
              <CodeBracketIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
              {task.deps.length ? `After ${task.deps.join(", ")}` : "No dependency"}
            </span>
            <span>{task.files.length} permitted files</span>
            <span className={task.changes ? "text-blue-700" : ""}>
              {task.changes ? `${task.changes} proposed` : "No patch recorded"}
            </span>
          </span>
        </span>

        <ChevronDownIcon
          className={`mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 ${
            expanded ? "rotate-180" : ""
          }`}
          aria-hidden="true"
          {...ICON}
        />
      </button>

      {expanded && (
        <div className="border-t border-line bg-n-25 px-4 py-3 sm:px-5">
          <p className="text-[12px] leading-5 text-ink-2">{task.detail}</p>
          <div className="mt-3 grid gap-3 text-[11px] leading-4 sm:grid-cols-2 lg:grid-cols-4">
            <div>
              <span className="eyebrow">Estimate</span>
              <p className="mt-1 font-medium text-ink">{task.estimate}</p>
            </div>
            <div>
              <span className="eyebrow">Requirements</span>
              <p className="mt-1 font-mono text-ink">{task.reqs.join(", ")}</p>
            </div>
            <div>
              <span className="eyebrow">Cases</span>
              <p className="mt-1 font-mono text-ink">
                {task.scenarios.length ? task.scenarios.join(", ") : "None linked"}
              </p>
            </div>
            <div>
              <span className="eyebrow">Permitted files</span>
              <div className="mt-1 space-y-0.5">
                {task.files.length ? (
                  task.files.map((file) => (
                    <code key={file.path} className="block truncate font-mono text-ink">
                      {file.path}
                    </code>
                  ))
                ) : (
                  <p className="text-ink-3">No code file in this task</p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </li>
  );
}

export default function BuildCandidate({ system }) {
  const candidate = buildCandidateWorkspace;
  const [historyOpen, setHistoryOpen] = useState(false);
  const [expandedTask, setExpandedTask] = useState(null);
  const [notice, setNotice] = useState("");
  const [preparationStep, setPreparationStep] = useState(0);
  const approvalState = buildCandidateProgress.use(system.id);
  const currentVersion = approvalState.version === candidate.version;
  const signoffs = currentVersion ? approvalState.signoffs ?? {} : {};
  const approved = currentVersion && approvalState.approved;

  const preparationDone = preparationStep === PREPARATION_STEPS.length - 1;

  useEffect(() => {
    if (preparationStep >= PREPARATION_STEPS.length - 1) return undefined;

    const timer = window.setTimeout(
      () => setPreparationStep((step) => step + 1),
      850,
    );

    return () => window.clearTimeout(timer);
  }, [preparationStep]);

  const snapshotCount = candidate.files.length;
  const changeCount = candidate.files.length;

  const exportCandidate = () => {
    const payload = {
      kind: "aiae-build-candidate",
      schemaVersion: 1,
      systemId: system.id,
      candidateVersion: candidate.version,
      planVersion: candidate.planVersion,
      baselineCommit: candidate.baselineCommit,
      files: candidate.files,
      checkResults: candidate.checks,
      approvals: signoffs,
      executionStatus: "ui-fixture",
    };
    const url = URL.createObjectURL(
      new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" }),
    );
    const link = document.createElement("a");
    link.href = url;
    link.download = `build-candidate-v${candidate.version}.json`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    setNotice("Candidate manifest exported locally. No code was executed.");
  };

  const steps = [
    {
      label: "Record source snapshots",
      body: "Each permitted file is bound to the approved baseline.",
      done: true,
    },
    {
      label: "Propose exact changes",
      body: "Add, modify or delete only files named by the Plan task.",
      done: true,
    },
    {
      label: "Pass development checks",
      body: "Mock check results are attached to this exact candidate version.",
      done: candidate.checks.length > 0,
    },
    {
      label: "Review this candidate",
      body: "The Technical Owner and QA Lead approve this exact version.",
      done: approved,
    },
  ];

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <section className="card px-4 py-5 sm:px-6">
        <header className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="eyebrow">BUILD / CANDIDATE WORKSPACE</p>
            <h2 className="mt-2 text-[20px] leading-7 font-semibold tracking-[-0.02em] text-ink">
              Build candidate v{candidate.version}
            </h2>
            <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
              Record the exact source baseline, review the mock development checks,
              and hand this exact version to G9 Build Review in What Changed.
            </p>
            <p className="mt-2 inline-flex items-center gap-1.5 text-[11px] leading-4 text-ink-3">
              <LockClosedIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
              Storage · {candidate.storage}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <span className="tag" data-tone="info">
              Plan v{candidate.planVersion}
            </span>
            <span className="tag" data-tone={approved ? "success" : "warning"}>
              {approved ? `Approved · v${candidate.version}` : `G9 awaiting approval`}
            </span>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={() => setHistoryOpen(true)}
            >
              Candidate history
            </button>
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={exportCandidate}
            >
              <ArrowDownTrayIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              Export candidate
            </button>
          </div>
        </header>

        <dl className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          <Stat label="Plan tasks" value={buildPlan.tasks.length} />
          <Stat label="Permitted files" value={candidate.files.length} />
          <Stat label="Source snapshots" value={`${snapshotCount} / ${candidate.files.length}`} />
          <Stat label="Proposed changes" value={changeCount} />
          <Stat
            label="Check results"
            value={`${candidate.checks.length} passed · mock`}
            word
          />
        </dl>
      </section>

      <section className="banner" data-tone="warning" role="status">
        <ShieldCheckIcon className="h-5 w-5 shrink-0 text-warning-700" aria-hidden="true" {...ICON} />
        <div>
          <p className="text-[13px] font-semibold text-ink">
            Candidate, check results and approvals are UI fixtures
          </p>
          <p className="mt-1 text-[12px] leading-5 text-ink-2">
            Coding is not a separate tab in this flow. The panel below shows how
            this mock candidate is prepared locally; What Changed shows the recorded
            diff. No repository writes, external calls, CI scans, database changes
            or deployment are performed.
          </p>
        </div>
        <span className="tag ml-auto shrink-0" data-tone="warning">
          UI mock
        </span>
      </section>

      <section className="card px-4 py-4 sm:px-5" aria-label="Candidate preparation">
        <header className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="eyebrow">LOCAL PREPARATION</p>
            <h3 className="mt-1 text-[15px] leading-6 font-semibold text-ink">
              Candidate preparation
            </h3>
            <p className="mt-1 max-w-[760px] text-[12px] leading-5 text-ink-2">
              A local walkthrough of the steps that assemble this candidate. It is
              not a coding run and nothing is executed or written.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span
              className="tag"
              data-tone={preparationDone ? "success" : "info"}
            >
              {preparationDone
                ? "Ready for review"
                : `Step ${preparationStep + 1} of ${PREPARATION_STEPS.length}`}
            </span>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={() => setPreparationStep(0)}
            >
              <ArrowPathIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              Replay
            </button>
          </div>
        </header>

        <div
          className="mt-4 h-1.5 overflow-hidden rounded-full bg-n-100"
          role="progressbar"
          aria-label="Candidate preparation progress"
          aria-valuemin={0}
          aria-valuemax={PREPARATION_STEPS.length}
          aria-valuenow={preparationStep + 1}
        >
          <div
            className="h-full rounded-full bg-blue-600 transition-[width] duration-700 ease-out motion-reduce:transition-none"
            style={{
              width: `${((preparationStep + 1) / PREPARATION_STEPS.length) * 100}%`,
            }}
          />
        </div>

        <ol className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
          {PREPARATION_STEPS.map((step, index) => {
            const done = index < preparationStep;
            const active = index === preparationStep;

            return (
              <li
                key={step.label}
                className={`rounded-ctl border px-3 py-2.5 transition-colors duration-300 motion-reduce:transition-none ${
                  active
                    ? "border-blue-300 bg-blue-25"
                    : done
                      ? "border-line bg-n-25"
                      : "border-dashed border-line bg-surface"
                }`}
              >
                <p className="flex items-center gap-2 text-[12px] leading-5 font-medium text-ink">
                  <span
                    className={`grid h-5 w-5 shrink-0 place-items-center rounded-full ${
                      done
                        ? "bg-success-50 text-success-700"
                        : active
                          ? "bg-blue-50 text-blue-700"
                          : "bg-n-100 text-ink-3"
                    }`}
                  >
                    {done ? (
                      <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                    ) : active ? (
                      <ArrowPathIcon
                        className="h-3 w-3 animate-spin motion-reduce:animate-none"
                        aria-hidden="true"
                        {...ICON}
                      />
                    ) : (
                      <span className="text-[10px] tabular-nums">{index + 1}</span>
                    )}
                  </span>
                  {step.label}
                </p>
                <p className="mt-1 pl-7 text-[11px] leading-4 text-ink-3">
                  {step.detail}
                </p>
              </li>
            );
          })}
        </ol>
      </section>

      <section className="card card--flush overflow-hidden">
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
          <div>
            <p className="eyebrow">BUILD READINESS</p>
            <h3 className="mt-1 text-[15px] leading-6 font-semibold text-ink">
              Build readiness
            </h3>
            <p className="mt-1 max-w-[720px] text-[12px] leading-5 text-ink-2">
              Local source and patch review can proceed from the approved Plan.
              Execution waits for the required preview, access and an isolated runner.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Link
              to={`/systems/${system.id}/design/prototype`}
              className="btn btn--secondary btn--sm"
            >
              Review preview
            </Link>
            <Link
              to={`/systems/${system.id}/design/architecture`}
              className="btn btn--secondary btn--sm"
            >
              Review access notes
            </Link>
          </div>
        </header>

        <div className="grid gap-2 border-t border-line px-4 py-4 sm:grid-cols-2 sm:px-5">
          {candidate.readiness.map((item) => (
            <div
              key={item.id}
              className="flex items-start gap-2.5 rounded-ctl border border-line bg-n-25 px-3 py-2.5"
            >
              {item.tone === "success" ? (
                <CheckIcon
                  className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
              ) : (
                <ClockIcon
                  className="mt-0.5 h-4 w-4 shrink-0 text-warning-600"
                  aria-hidden="true"
                  {...ICON}
                />
              )}
              <div className="min-w-0">
                <p className="text-[12px] leading-5 font-medium text-ink">{item.label}</p>
                <p className="text-[11px] leading-4 text-ink-3">{item.detail}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      <section className="card card--flush overflow-hidden">
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
          <div>
            <p className="eyebrow">DEVELOPMENT CHECKS</p>
            <h3 className="mt-1 text-[15px] leading-6 font-semibold text-ink">
              Candidate check results
            </h3>
            <p className="mt-1 max-w-[760px] text-[12px] leading-5 text-ink-2">
              These mock results stand in for the bounded build, diagnose, repair and
              rerun cycle. Only a candidate with passing checks is offered for G9
              review.
            </p>
          </div>
          <span className="tag" data-tone="success">
            {candidate.checks.length} passed · mock
          </span>
        </header>

        <ul className="grid gap-2 border-t border-line px-4 py-4 sm:grid-cols-3 sm:px-5">
          {candidate.checks.map((check) => (
            <li
              key={check.id}
              className="rounded-ctl border border-line bg-n-25 px-3 py-2.5"
            >
              <p className="flex items-start gap-2 text-[12px] leading-5 font-medium text-ink">
                <CheckIcon
                  className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
                {check.label}
              </p>
              <p className="mt-1 pl-6 text-[11px] leading-4 text-ink-3">
                {check.detail}
              </p>
            </li>
          ))}
        </ul>
      </section>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_340px]">
        <section className="card card--flush overflow-hidden">
          <header className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-5">
            <div>
              <p className="eyebrow">APPROVED WORK BOUNDARY</p>
              <h3 className="mt-1 text-[15px] leading-6 font-semibold text-ink">
                Tasks from Plan v{candidate.planVersion}
              </h3>
              <p className="mt-1 text-[12px] leading-5 text-ink-2">
                Owners, dependencies and permitted files stay linked to their task
                contracts.
              </p>
            </div>
            <span className="tag" data-tone="info">
              {buildPlan.tasks.length} tasks
            </span>
          </header>

          <ol>
            {tasks.map((task, index) => (
              <TaskRow
                key={task.id}
                task={task}
                index={index}
                expanded={expandedTask === task.id}
                onToggle={() =>
                  setExpandedTask((current) => (current === task.id ? null : task.id))
                }
              />
            ))}
          </ol>
        </section>

        <aside className="card h-fit px-4 py-5 sm:px-5">
          <p className="eyebrow">FROM PLAN TO REVIEW</p>
          <h3 className="mt-1 text-[15px] leading-6 font-semibold text-ink">
            One traceable candidate
          </h3>

          <ol className="mt-4 space-y-4">
            {steps.map((step, index) => (
              <li key={step.label} className="flex gap-3">
                <span
                  className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-[11px] font-semibold ${
                    step.done
                      ? "bg-success-50 text-success-700"
                      : "bg-n-100 text-ink-3"
                  }`}
                >
                  {step.done ? <CheckIcon className="h-3.5 w-3.5" {...ICON} /> : index + 1}
                </span>
                <div className="min-w-0">
                  <p className="text-[12px] leading-5 font-medium text-ink">
                    {step.label}
                  </p>
                  <p className="mt-0.5 text-[11px] leading-4 text-ink-3">{step.body}</p>
                </div>
              </li>
            ))}
          </ol>

          <Link
            to={`/systems/${system.id}/build/review`}
            className="btn btn--primary btn--sm mt-5 w-full justify-center"
          >
            Review file changes
            <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
          </Link>

          <p className="mt-3 flex gap-2 text-[11px] leading-4 text-ink-3">
            <InformationCircleIcon
              className="mt-0.5 h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Mock check results are attached; no real runner is connected in this UI.
          </p>

          <div className="mt-4 border-t border-line pt-4">
            <p className="eyebrow">CONFIGURED REVIEWER</p>
            <p className="mt-1.5 flex items-center gap-2 text-[12px] leading-5 text-ink">
              <UserIcon className="h-3.5 w-3.5 text-ink-3" aria-hidden="true" {...ICON} />
              {candidate.reviewer}
            </p>
            <p className="mt-1 text-[11px] leading-4 text-ink-3">
              Baseline {candidate.baselineCommit} · {candidate.createdAt}
            </p>
          </div>
        </aside>
      </div>

      <section
        className="card flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6"
        aria-label="G9 approval status"
      >
        <div className="flex min-w-0 items-start gap-3">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
            <ShieldCheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </span>
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              G9 · Build Review
            </p>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
              {approved
                ? `Build candidate v${candidate.version} is approved by the Technical Owner and QA Lead.`
                : `Awaiting Technical Owner and QA Lead approval of candidate v${candidate.version}.`}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="tag" data-tone={approved ? "success" : "warning"}>
            {approved ? "Approved" : "Awaiting approval"}
          </span>
          <Link
            to={`/systems/${system.id}/build/review`}
            className="btn btn--secondary btn--sm"
          >
            {approved ? "View in What Changed" : "Review in What Changed"}
            <ArrowRightIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
          </Link>
        </div>
      </section>

      {notice && (
        <div className="banner" data-tone="success" role="status">
          <InformationCircleIcon className="h-4 w-4 shrink-0 text-success-700" aria-hidden="true" {...ICON} />
          <p className="text-[12px] font-medium text-ink">{notice}</p>
          <button
            type="button"
            className="btn btn--ghost btn--sm ml-auto"
            onClick={() => setNotice("")}
          >
            Dismiss
          </button>
        </div>
      )}

      {historyOpen && (
        <Dialog
          title="Candidate history"
          description="Earlier candidate records remain unchanged when a new version is prepared."
          onClose={() => setHistoryOpen(false)}
          footer={
            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => setHistoryOpen(false)}
            >
              Close
            </button>
          }
        >
          <ol className="space-y-3">
            {candidate.history.map((entry) => (
              <li
                key={entry.version}
                className="rounded-card border border-line bg-n-25 px-4 py-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-[13px] leading-5 font-semibold text-ink">
                    Candidate v{entry.version} · Plan v{candidate.planVersion}
                  </h3>
                  <span className="tag" data-tone="info">
                    {entry.changes} proposed
                  </span>
                </div>
                <p className="mt-1 text-[11px] leading-4 text-ink-3">
                  {entry.createdBy} · {entry.createdAt}
                </p>
                <p className="mt-2 text-[12px] leading-5 text-ink-2">{entry.note}</p>
              </li>
            ))}
          </ol>
        </Dialog>
      )}
    </div>
  );
}
