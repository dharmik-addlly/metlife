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
  InformationCircleIcon,
  LockClosedIcon,
  ShieldCheckIcon,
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

const tasks = () =>
  buildPlan.tasks.map((task) => {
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
        className="flex w-full flex-col gap-2 px-4 py-3 text-left transition-colors duration-150 hover:bg-n-25 sm:px-5 lg:grid lg:grid-cols-[minmax(0,2fr)_110px_120px_130px_20px] lg:items-center lg:gap-3"
      >
        <span className="flex min-w-0 items-center gap-2.5">
          <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-n-100 text-[11px] font-semibold text-ink-2 tabular-nums">{String(index + 1).padStart(2, "0")}</span>
          <span className="min-w-0">
            <span className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
              <code className="font-mono text-[11px] text-ink-3">{task.id}</code>
              <strong className="text-[13px] font-semibold leading-5 text-ink">{task.title}</strong>
            </span>
            <span className="block text-[12px] leading-5 text-ink-3">{task.description}</span>
          </span>
          <ChevronDownIcon className={`ml-auto h-4 w-4 shrink-0 text-ink-3 lg:hidden ${expanded ? "rotate-180" : ""}`} aria-hidden="true" {...ICON} />
        </span>
        <span className="flex flex-wrap gap-x-4 gap-y-1 pl-8 text-[12px] text-ink-2 lg:contents">
          <span className="whitespace-nowrap">{task.owner}</span>
          <span>{task.files.length} permitted</span>
          <span className={task.changes ? "font-medium text-blue-700" : "text-ink-3"}>{task.changes ? `${task.changes} proposed` : "No patch"}</span>
        </span>
        <ChevronDownIcon className={`hidden h-4 w-4 text-ink-3 transition-transform lg:block ${expanded ? "rotate-180" : ""}`} aria-hidden="true" {...ICON} />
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

      {/* A short, persistent disclosure: local fixture, not executed code. */}
      <section className="flex flex-wrap items-start gap-2 rounded-card border border-line bg-n-25 px-4 py-3 sm:px-5" role="status">
        <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-primary-ink" aria-hidden="true" {...ICON} />
        <p className="min-w-0 flex-1 text-[12px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">UI fixture only.</strong> Candidate preparation, checks and approval records are mock data. No source repository is read or written, no code is executed, and no CI, database or deployment actions occur here.
        </p>
        <span className="tag shrink-0" data-tone="info">Mock workspace</span>
      </section>

      {/* Preparation, build readiness, and attached mock checks share one status surface. */}
      <section className="card overflow-hidden" aria-label="Candidate status">
        <header className="flex flex-wrap items-start justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="min-w-0">
            <p className="eyebrow">CANDIDATE STATUS · LOCAL PREPARATION</p>
            <h3 className="mt-1 text-[16px] leading-6 font-semibold text-ink">Preparation & readiness</h3>
            <p className="mt-1 text-[12px] leading-5 text-ink-2">The candidate can be inspected locally. Real execution requires an isolated runner, access and preview approval.</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="tag" data-tone={preparationDone ? "success" : "info"}>
              {preparationDone ? "Ready for review" : `Step ${preparationStep + 1} of ${PREPARATION_STEPS.length}`}
            </span>
            <button type="button" onClick={() => setPreparationStep(0)} className="btn btn--secondary btn--sm">
              <ArrowPathIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} /> Replay
            </button>
          </div>
        </header>
        <div className="border-t border-line px-4 py-4 sm:px-6">
          <ol className="grid grid-cols-2 gap-x-3 gap-y-3 sm:grid-cols-5" aria-label="Local preparation steps">
            {PREPARATION_STEPS.map((step, index) => {
              const done = index < preparationStep;
              const active = index === preparationStep;
              return (
                <li key={step.label} className="min-w-0" title={step.detail}>
                  <div className={`mb-2 h-1 rounded-full ${done ? "bg-blue-600" : active ? "bg-blue-300" : "bg-n-100"}`} />
                  <div className="flex items-start gap-1.5">
                    {done ? (
                      <CheckIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                    ) : active ? (
                      <ArrowPathIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-700 animate-spin motion-reduce:animate-none" aria-hidden="true" {...ICON} />
                    ) : (
                      <span className="shrink-0 text-[11px] text-ink-3 tabular-nums">{index + 1}.</span>
                    )}
                    <span className={`text-[12px] leading-4 ${active ? "font-semibold text-ink" : "text-ink-2"}`}>{step.label}</span>
                  </div>
                </li>
              );
            })}
          </ol>
          <div className="sr-only" role="progressbar" aria-label="Candidate preparation progress" aria-valuemin={0} aria-valuemax={PREPARATION_STEPS.length} aria-valuenow={preparationStep + 1} />
        </div>
        <div className="grid gap-5 border-t border-line px-4 py-4 sm:px-6 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">Build readiness</h4>
              <div className="flex flex-wrap gap-2">
                <Link to={`/systems/${system.id}/design/prototype`} className="link-btn text-[12px]">Review preview</Link>
                <Link to={`/systems/${system.id}/design/architecture`} className="link-btn text-[12px]">Access notes</Link>
              </div>
            </div>
            <ul className="mt-3 grid gap-x-4 gap-y-3 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
              {candidate.readiness.map((item) => (
                <li key={item.id} className="flex items-start gap-2">
                  {item.tone === "success" ? <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} /> : <ClockIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />}
                  <div className="min-w-0">
                    <p className="text-[12px] leading-5 font-medium text-ink">{item.label}</p>
                    <p className="text-[11px] leading-4 text-ink-3">{item.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
          <div className="min-w-0 border-t border-line pt-4 lg:border-l lg:border-t-0 lg:pl-5 lg:pt-0">
            <div className="flex items-center justify-between gap-2">
              <h4 className="text-[13px] font-semibold text-ink">Attached development checks</h4>
              <span className="tag" data-tone="success">{candidate.checks.length} passed · mock</span>
            </div>
            <ul className="mt-3 flex flex-col gap-3">
              {candidate.checks.map((check) => (
                <li key={check.id} className="flex items-start gap-2">
                  <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                  <div className="min-w-0">
                    <p className="text-[12px] leading-5 font-medium text-ink">{check.label}</p>
                    <p className="text-[11px] leading-4 text-ink-3">{check.detail}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      {/* Task contracts remain traceable but no longer compete with the review action. */}
      <section className="card overflow-hidden" aria-label="Tasks from approved plan">
        <header className="flex flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="min-w-0">
            <p className="eyebrow">APPROVED WORK BOUNDARY</p>
            <h3 className="mt-1 text-[16px] leading-6 font-semibold text-ink">Tasks from Plan v{candidate.planVersion}</h3>
            <p className="mt-1 text-[12px] leading-5 text-ink-2">Each task retains its permitted files, dependencies, requirements and linked scenarios. Expand a task for details.</p>
          </div>
          <span className="tag" data-tone="info">{buildPlan.tasks.length} tasks</span>
        </header>
        <div className="hidden grid-cols-[minmax(0,2fr)_110px_120px_130px_20px] gap-3 border-t border-line bg-n-25 px-5 py-2 lg:grid" aria-hidden="true">
          <span className="eyebrow">Task</span><span className="eyebrow">Owner</span><span className="eyebrow">Files</span><span className="eyebrow">Changes</span><span />
        </div>
        <ol className="m-0 list-none p-0">
          {tasks().map((task, index) => (
            <TaskRow key={task.id} task={task} index={index} expanded={expandedTask === task.id}
              onToggle={() => setExpandedTask((current) => (current === task.id ? null : task.id))} />
          ))}
        </ol>
      </section>

      {/* G9 sign-off still happens in What Changed, not on this page. */}
      <section className="card overflow-hidden" aria-label="G9 approval status">
        <div className="flex flex-wrap items-start justify-between gap-4 px-4 py-4 sm:px-6">
          <div className="flex min-w-0 flex-1 items-start gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700"><ShieldCheckIcon className="h-5 w-5" aria-hidden="true" {...ICON} /></span>
            <div className="min-w-0">
              <p className="eyebrow">G9 · BUILD REVIEW</p>
              <h3 className="mt-1 text-[16px] leading-6 font-semibold text-ink">{approved ? "Candidate approved" : "Candidate awaiting review"}</h3>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                {approved ? `Build candidate v${candidate.version} is approved by the Technical Owner and QA Lead.` : `The Technical Owner and QA Lead review candidate v${candidate.version} and approve the recorded changes in What Changed.`}
              </p>
            </div>
          </div>
          <span className="tag" data-tone={approved ? "success" : "warning"}>{approved ? "Approved" : "Awaiting approval"}</span>
        </div>
        <div className="flex flex-wrap gap-2 border-t border-line px-4 py-3 sm:px-6">
          <span className="tag">{snapshotCount} source snapshots</span>
          <span className="tag">{changeCount} proposed changes</span>
          <span className="tag" data-tone="success">{candidate.checks.length} checks passed · mock</span>
        </div>
        <div className="flex flex-col gap-3 border-t border-line bg-n-25 px-4 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="min-w-0">
            <p className="text-[12px] font-medium leading-5 text-ink">Review in What Changed</p>
            <p className="mt-0.5 text-[11px] leading-4 text-ink-3">{candidate.reviewer} · Baseline {candidate.baselineCommit} · {candidate.createdAt}</p>
            <p className="mt-1 text-[11px] leading-4 text-ink-3">Mock check results are attached; no real runner is connected.</p>
          </div>
          <Link to={`/systems/${system.id}/build/review`} className="btn btn--primary w-full justify-center sm:w-auto">
            {approved ? "View approved changes" : "Review file changes"}
            <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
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
