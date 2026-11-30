/* BUILD PLAN REVIEW UI — unified approval panel, updated 2026-11-20. */
/* eslint-disable react-refresh/only-export-components --
   The plan stage keeps its store, its run and both of its views in one place,
   so this file also exports the progress the lifecycle rail reads. */
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  BeakerIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDownIcon,
  ClockIcon,
  ListBulletIcon,
  LockOpenIcon,
  ShieldCheckIcon,
  UserIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Loader, {
  AgentPanel,
  LoaderStatus,
  StopButton,
} from "../../../util/Loader";
import { formatElapsed, useElapsed } from "../../../util/useElapsed";
import { createSessionStore } from "../../../util/sessionStore";
import {
  buildPlan,
  requirements,
  testScenarios,
  CASES_PER_SCENARIO,
  enablerNeeded,
  currentUser,
  directoryUsers,
} from "../../../data/mockData";
import { enablerStore, statusOf } from "../enablerProgress";

const ICON = { strokeWidth: 1.75 };

/** Who must sign off the plan gate, with the person who holds each role. */
export const PLAN_APPROVERS = [
  { id: "business-owner", role: "Business Owner", personId: "dir-001" },
  { id: "technical-owner", role: "Technical Owner", personId: "dir-003" },
];

/**
 * The Plan stage's sign-off.
 *
 * The build plan and the test scenarios are produced together and reviewed
 * together, so one approval covers both. It lives outside the views so moving
 * between the two tabs, or leaving the system and coming back, does not lose the
 * sign-off. Nothing is written to storage.
 */
export const planProgress = createSessionStore(() => ({
  created: false,
  testsCreated: false,
  planStep: 0,
  testsStep: 0,
  caseStep: 0,
  casesRun: false,
  approved: false,
  approvedAt: null,
  approvedBy: null,
  /** Per-approver sign-offs for the plan gate. Null until that person signs. */
  signoffs: {
    "business-owner": null,
    "technical-owner": null,
  },
}));

/** How much of the Plan stage is done, as a share of the whole stage. */
export const planStagePercent = (systemId) => {
  const state = planProgress.read(systemId);
  if (state.approved) return 100;

  return state.created && state.testsCreated ? 50 : 0;
};

/**
 * The runs that produce and then check the plan.
 *
 * Both are kept in the session store rather than in module state, so a tab that
 * remounts, a StrictMode double-effect or a second tab all read the same run
 * instead of starting another one. Nothing is written to storage.
 */
const TICK = 620;
const CASE_TICK = 780;

const PLAN_STEPS = () => buildPlan.agents.map((agent) => agent.steps.length);

const caseSteps = () =>
  requirements.map((requirement) => {
    const scenarios = testScenarios.scenarios.filter(
      (scenario) => scenario.req === requirement.code,
    );

    return `Running ${requirement.code} · ${scenarios.length} scenarios · ${
      scenarios.length * CASES_PER_SCENARIO
    } cases`;
  });

const planDone = (state) =>
  state.planStep >= PLAN_STEPS()[0] && state.testsStep >= PLAN_STEPS()[1];

const casesDone = (state) => state.caseStep >= caseSteps().length;

/** The run that writes the build plan and the test scenarios, in parallel. */
export function usePlanRun(systemId) {
  const location = useLocation();
  const state = planProgress.use(systemId);
  const asked = location.state?.startPlan === true && !state.created;

  useEffect(() => {
    if (!asked) return undefined;

    const timer = setInterval(() => {
      let done = false;

      planProgress.write(systemId, (current) => {
        const next = {
          ...current,
          planStep: Math.min(current.planStep + 1, PLAN_STEPS()[0]),
          testsStep: Math.min(current.testsStep + 1, PLAN_STEPS()[1]),
        };

        done = planDone(next);
        return done ? { ...next, created: true, testsCreated: true } : next;
      });

      if (done) clearInterval(timer);
    }, TICK);

    return () => clearInterval(timer);
  }, [asked, systemId]);

  const stop = useCallback(() => {
    planProgress.write(systemId, (current) => ({
      ...current,
      planStep: PLAN_STEPS()[0],
      testsStep: PLAN_STEPS()[1],
      created: true,
      testsCreated: true,
    }));
  }, [systemId]);

  return {
    running: asked,
    steps: { plan: state.planStep, tests: state.testsStep },
    stop,
  };
}

/**
 * The run that happens once the plan is signed off: every scenario is walked
 * through with its four cases, requirement by requirement. Approving the plan
 * lands here rather than jumping ahead to Build.
 */
export function useCaseRun(systemId) {
  const location = useLocation();
  const state = planProgress.use(systemId);
  const asked =
    location.state?.startCases === true && !casesDone(state);

  useEffect(() => {
    if (!asked) return undefined;

    const timer = setInterval(() => {
      let done = false;

      planProgress.write(systemId, (current) => {
        const next = {
          ...current,
          caseStep: Math.min(current.caseStep + 1, caseSteps().length),
        };

        done = casesDone(next);
        return done ? { ...next, casesRun: true } : next;
      });

      if (done) clearInterval(timer);
    }, CASE_TICK);

    return () => clearInterval(timer);
  }, [asked, systemId]);

  const stop = useCallback(() => {
    planProgress.write(systemId, (current) => ({
      ...current,
      caseStep: caseSteps().length,
      casesRun: true,
    }));
  }, [systemId]);

  return { running: asked, step: state.caseStep, stop };
}

/** Every case being run against the approved plan, one requirement at a time. */
export function CaseRun({ step, onStop }) {
  return (
    <div className="mx-auto max-w-[720px] px-4 py-6">
      <Loader
        title="Running all test cases"
        subtitle={`Every scenario is walked through with the ${CASES_PER_SCENARIO} cases of the locked POC Test Specification — ${testScenarios.scenarios.length} scenarios · ${
          testScenarios.scenarios.length * CASES_PER_SCENARIO
        } cases in total.`}
        lines={caseSteps().map((label) => ({ label }))}
        current={step}
        onStop={onStop}
        agent={{
          title: "Test run agent",
          icon: BeakerIcon,
          desc: "Runs each scenario against the approved plan and records what every case expects",
        }}
      />
    </div>
  );
}

/**
 * The two agents that build the plan, working in parallel: one status for the
 * whole run with a single Stop, and a panel under it for each agent.
 */
export function PlanRun({ steps, onStop }) {
  const elapsed = useElapsed();
  const agents = buildPlan.agents;
  const totalSteps = agents.reduce((sum, agent) => sum + agent.steps.length, 0);
  const doneSteps = agents.reduce(
    (sum, agent) => sum + Math.min(steps[agent.id] ?? 0, agent.steps.length),
    0,
  );

  return (
    <div className="mx-auto flex max-w-[1100px] flex-col gap-4 [animation:c-pop-in_0.3s_ease-out_both]">
      <LoaderStatus
        title="Building the plan and its test scenarios"
        subtitle={`${agents.length} agents are working in parallel · ${
          elapsed < 5 ? "just started" : formatElapsed(elapsed)
        }`}
        percent={totalSteps ? (doneSteps / totalSteps) * 100 : 0}
        action={<StopButton onStop={onStop} />}
      />

      <div className="grid items-stretch gap-4 lg:grid-cols-2">
        {agents.map((agent) => (
          <AgentPanel
            key={agent.id}
            agent={{
              title: agent.title,
              desc: agent.desc,
              icon: agent.id === "tests" ? ShieldCheckIcon : ListBulletIcon,
            }}
            lines={agent.steps}
            current={steps[agent.id] ?? 0}
          />
        ))}
      </div>
    </div>
  );
}

/** When the sign-off was recorded, in the market's own time. */
export const approvedWhen = (at) =>
  at
    ? `${new Date(at).toLocaleString("en-IN", {
        day: "numeric",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "Asia/Kolkata",
      })} IST`
    : "";

/** The green strip that sits above both views once the stage is signed off. */
export function PlanApprovedBanner({ approved }) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-5 py-3.5">
      <CheckCircleIcon
        className="h-5 w-5 shrink-0 text-success-600"
        aria-hidden="true"
        {...ICON}
      />

      <div className="min-w-0 flex-1">
        <p className="text-[14px] leading-6 font-semibold text-ink">
          Plan approved
        </p>
        <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
          Approved by {approved.by} · Version {approved.version}. Build unlocks
          once the plan is approved.
        </p>
      </div>
    </div>
  );
}

/** The way out of the stage: per-approver sign-off covers the plan and scenarios. */
export function PlanGateBar({
  system,
  onApprove,
  onRequestChanges,
  onReopen,
}) {
  const state = planProgress.use(system.id);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [recordOpen, setRecordOpen] = useState(false);
  const [approvingRole, setApprovingRole] = useState(null);

  const readiness = [
    { label: `Build plan created (${buildPlan.tasks.length} tasks)` },
    { label: "Test scenarios created (18 scenarios · 72 cases)" },
    { label: "Every requirement has tasks and scenarios (6 of 6)" },
  ];

  const approvers = PLAN_APPROVERS.map((entry) => {
    const person = directoryUsers.find((u) => u.id === entry.personId);
    const signoff = state.signoffs?.[entry.id];
    return {
      ...entry,
      person,
      signed: !!signoff,
      at: signoff?.at,
      by: signoff?.by,
    };
  });
  const approvedCount = approvers.filter((entry) => entry.signed).length;

  const confirmSignoff = () => {
    if (!approvingRole) return;
    const current = planProgress.read(system.id);
    const signoffs = {
      ...current.signoffs,
      [approvingRole]: { by: currentUser.name, at: Date.now() },
    };
    const done = PLAN_APPROVERS.every((entry) => !!signoffs[entry.id]);
    planProgress.write(system.id, (draft) => ({
      ...draft,
      created: true,
      testsCreated: true,
      signoffs,
      approved: done,
      approvedBy: currentUser.name,
      approvedAt: Date.now(),
    }));
    setConfirmOpen(false);
    setApprovingRole(null);
    if (done) onApprove?.();
  };

  const formatDate = (at) =>
    at
      ? new Date(at).toLocaleDateString("en-IN", {
          day: "numeric",
          month: "short",
          year: "numeric",
        })
      : "";

  /* The stage is fully signed off: every named approver has approved. */
  if (state.approved) {
    return (
      <>
        <section className="border-t border-line bg-success-50 px-5 py-4 sm:px-8">
          <div className="flex flex-wrap items-center gap-3">
            <CheckIcon
              className="h-5 w-5 shrink-0 text-success-600"
              aria-hidden="true"
              {...ICON}
            />

            <div className="min-w-0 flex-[1_1_16rem]">
              <p className="eyebrow">Approval G7 · plan</p>
              <p className="text-[14px] leading-6 font-semibold text-ink">
                Approved
                <span className="font-normal text-ink-2"> · Version 1</span>
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                By {state.approvedBy}
                {state.approvedAt ? ` · ${approvedWhen(state.approvedAt)}` : ""}
              </p>
            </div>

            <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
              <button
                type="button"
                onClick={() => setRecordOpen(true)}
                className="btn btn--secondary btn--sm"
              >
                <ClockIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                View approval record
              </button>
              <button
                type="button"
                onClick={onReopen}
                className="btn btn--ghost btn--sm"
              >
                <LockOpenIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                Reopen for changes
              </button>
            </div>
          </div>
        </section>

        {recordOpen && (
          <Dialog
            title="Build plan and Test scenarios · approval record"
            description="Every decision on this approval, newest first."
            onClose={() => setRecordOpen(false)}
            footer={
              <button
                type="button"
                onClick={() => setRecordOpen(false)}
                className="btn btn--secondary"
              >
                Close
              </button>
            }
          >
            <ol className="m-0 flex list-none flex-col p-0" aria-label="Approval history">
              {[
                {
                  status: "done",
                  label: "Approved",
                  detail: `${state.approvedBy} · Version 1`,
                  time: approvedWhen(state.approvedAt) || "Just now",
                },
                {
                  status: "current",
                  label: "Build plan and Test scenarios created",
                  detail: "AIAE · 14 tasks · 18 scenarios · 72 cases",
                  time: "",
                },
                {
                  status: "waiting",
                  label: "Unlocks Build",
                  detail: "Coding starts against the approved tasks",
                  time: "",
                },
              ].map((entry) => (
                <li
                  key={entry.label}
                  className={`grid grid-cols-[24px_minmax(0,1fr)_auto] items-start gap-3 ${
                    entry.status === "waiting" ? "" : "pb-4"
                  }`}
                >
                  <span
                    aria-hidden="true"
                    className={`grid h-6 w-6 place-items-center rounded-full ${
                      entry.status === "done"
                        ? "bg-success-50 text-success-700"
                        : entry.status === "current"
                          ? "bg-blue-50 text-blue-700 shadow-[inset_0_0_0_1.5px_var(--blue-600)]"
                          : "bg-surface shadow-[inset_0_0_0_1px_var(--border-strong)]"
                    }`}
                  >
                    {entry.status === "done" ? (
                      <CheckIcon
                        className="h-3.5 w-3.5"
                        strokeWidth={2.2}
                        aria-hidden="true"
                        {...ICON}
                      />
                    ) : entry.status === "current" ? (
                      <span className="h-1.5 w-1.5 rounded-full bg-blue-600" />
                    ) : null}
                  </span>

                  <span className="flex min-w-0 flex-col gap-0.5 pt-0.5">
                    {entry.status === "done" ? (
                      <span className="tag w-fit" data-tone="success">
                        <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                        {entry.label}
                      </span>
                    ) : (
                      <span
                        className={`text-[14px] leading-5 font-medium ${
                          entry.status === "waiting" ? "text-ink-2" : "text-ink"
                        }`}
                      >
                        {entry.label}
                      </span>
                    )}
                    <span className="text-[13px] leading-5 text-ink-2">
                      {entry.detail}
                    </span>
                  </span>

                  <span className="pt-1 text-[12px] leading-4 whitespace-nowrap text-ink-2 tabular-nums">
                    {entry.time}
                  </span>
                </li>
              ))}
            </ol>
          </Dialog>
        )}
      </>
    );
  }

  return (
    <>
      <section className="border-t border-line bg-n-25 p-4 sm:p-6" aria-labelledby="plan-accept-title">
        <div className="overflow-hidden rounded-card border border-line bg-surface shadow-xs">
          <header className="flex flex-wrap items-start justify-between gap-3 border-b border-line bg-n-25 px-4 py-4 sm:px-5">
            <div className="min-w-0">
              <p className="eyebrow">Plan readiness · Approval G7</p>
              <h3 id="plan-accept-title" className="mt-1 text-[17px] leading-6 font-semibold text-ink">
                Approve the build plan
              </h3>
              <p className="mt-1 max-w-[670px] text-[13px] leading-5 text-ink-2">
                The Business Owner and Technical Owner review the tasks, dependencies and test scenarios.
                Both approvals lock this version of the plan and unlock Build.
              </p>
            </div>
            <span className="tag shrink-0" data-tone={approvedCount === approvers.length ? "success" : "warning"}>
              {approvedCount} of {approvers.length} approved
            </span>
          </header>

          <div className="grid gap-5 px-4 py-5 sm:px-5 lg:grid-cols-2 lg:gap-8">
            <div className="min-w-0">
              <h4 className="eyebrow">What you are approving</h4>
              <ul className="m-0 mt-3 flex list-none flex-col gap-2.5 p-0">
                {buildPlan.whatToCheck.map((line) => (
                  <li key={line} className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
                    <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>

              <div className="mt-5 border-t border-line pt-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="eyebrow">Before anyone can approve</h4>
                  <span className="text-[12px] font-medium text-success-700">{readiness.length} of {readiness.length} checks passed</span>
                </div>
                <ul className="m-0 mt-2.5 flex list-none flex-col gap-2 p-0">
                  {readiness.map((entry) => (
                    <li key={entry.label} className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
                      <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                      <span>{entry.label}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>

            <div className="min-w-0">
              <div className="mb-3 flex items-center justify-between gap-2">
                <h4 className="eyebrow">Approvals</h4>
                <span className="text-[12px] font-medium text-ink-3">{approvedCount}/{approvers.length} recorded</span>
              </div>
              <ul className="m-0 flex list-none flex-col gap-2.5 p-0">
                {approvers.map((entry) => (
                  <li key={entry.id} className="flex flex-wrap items-center justify-between gap-3 rounded-ctl border border-line px-3.5 py-3">
                    <div className="min-w-0 flex-1">
                      <p className="text-[13px] leading-5 font-semibold text-ink">{entry.role}</p>
                      <p className="text-[12px] leading-5 text-ink-3">
                        {entry.person?.name} · {entry.person?.title}
                      </p>
                      {entry.signed && (
                        <p className="text-[12px] leading-5 text-ink-3">Signed by {entry.by} · {formatDate(entry.at)}</p>
                      )}
                    </div>
                    {entry.signed ? (
                      <span className="tag shrink-0" data-tone="success">Approved</span>
                    ) : (
                      <button
                        type="button"
                        className="btn btn--secondary btn--sm shrink-0"
                        onClick={() => { setApprovingRole(entry.id); setConfirmOpen(true); }}
                      >
                        Approve
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <footer className="flex flex-col gap-3 border-t border-line bg-n-25 px-4 py-3 sm:flex-row sm:items-center sm:justify-between sm:px-5">
            <p className="max-w-[620px] text-[12px] leading-5 text-ink-3">
              Not right yet? Request changes. AIAE revises the plan and both owners review the new version.
            </p>
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary shrink-0 max-sm:w-full">
              <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Request changes
            </button>
          </footer>
        </div>
      </section>

      {confirmOpen && (
        <Dialog
          title={`Approve as ${
            approvers.find((entry) => entry.id === approvingRole)?.role
          }?`}
          description={
            "Check the tasks and scenarios behind this plan. After you approve, " +
            "any change needs a new approval."
          }
          onClose={() => {
            setConfirmOpen(false);
            setApprovingRole(null);
          }}
          footer={
            <>
              <button
                type="button"
                onClick={() => {
                  setConfirmOpen(false);
                  setApprovingRole(null);
                }}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={confirmSignoff}
                className="btn btn--primary"
              >
                <CheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                Approve
              </button>
            </>
          }
        >
          <ul className="m-0 mt-3 flex list-none flex-col gap-2 p-0">
            {buildPlan.whatToCheck.map((line) => (
              <li
                key={line}
                className="flex items-start gap-2 text-[13px] leading-5 text-ink-2"
              >
                <CheckIcon
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </>
  );
}

/** Compact task row. Open details preserve the original task evidence and metadata. */
function TaskCard({ task, enablers, expanded, onToggle }) {
  const phase = buildPlan.phases.find((entry) => entry.n === task.phase);
  const extras = buildPlan.taskExtras[task.id];
  const needs = (extras?.needs ?? [])
    .map((id) => enablers.find((record) => record.id === id))
    .filter(Boolean);
  const waiting = needs.filter((record) => statusOf(record) !== "verified").length;
  const detailId = `build-task-${task.id}-details`;

  return (
    <article className="min-w-0 overflow-hidden rounded-ctl border border-line bg-surface">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={expanded}
        aria-controls={detailId}
        className={`flex min-h-16 w-full items-start gap-3 px-3 py-3 text-left transition-colors hover:bg-n-25 sm:px-4 ${expanded ? "bg-blue-25" : ""}`}
      >
        <code className="mt-0.5 shrink-0 rounded-xs border border-line bg-n-50 px-2 py-0.5 text-[12px] leading-5 text-ink-2">{task.id}</code>
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] leading-5 font-semibold text-ink">{task.title}</span>
          <span className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] leading-4 text-ink-3">
            <span>{task.owner}</span>
            <span>{task.estimate}</span>
            <span>{task.reqs.join(", ")}</span>
            {waiting > 0 && <span className="font-medium text-warning-700">{waiting} enabler{waiting > 1 ? "s" : ""} waiting</span>}
          </span>
        </span>
        <ChevronDownIcon className={`mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform ${expanded ? "rotate-180" : ""}`} aria-hidden="true" {...ICON} />
      </button>
      {expanded && (
        <div id={detailId} className="flex flex-col gap-3 border-t border-line px-3 py-4 sm:px-4">
          <p className="text-[12px] leading-4 font-medium text-ink-3">Phase {task.phase} · {phase?.label}</p>
      <dl className="m-0 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-ink-3">
        <div className="flex items-center gap-1">
          <dt className="sr-only">Phase</dt>
          <dd className="m-0">
            Phase {task.phase} · {phase?.label}
          </dd>
        </div>
        <div className="flex items-center gap-1">
          <dt className="sr-only">Owner</dt>
          <UserIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
          <dd className="m-0">{task.owner}</dd>
        </div>
        <div className="flex items-center gap-1">
          <dt className="sr-only">Estimate</dt>
          <ClockIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
          <dd className="m-0">{task.estimate}</dd>
        </div>
      </dl>

      {extras && (
        <p className="m-0 text-[12px] leading-5 text-ink-3">
          {extras.lead} · {extras.sub} · up to {extras.retries}{" "}
          {extras.retries === 1 ? "retry" : "retries"}
        </p>
      )}

      {task.deps?.length > 0 && (
        <p className="m-0 flex flex-wrap items-center gap-1 text-[12px] leading-5 text-ink-3">
          <span className="font-medium text-ink-2">Waits on</span>
          {task.deps.map((dep) => (
            <code
              key={dep}
              className="rounded-xs border border-line bg-n-50 px-1.5 text-[11px] text-ink-2"
            >
              {dep}
            </code>
          ))}
        </p>
      )}

      {needs.length > 0 && (
        <div className="flex flex-col gap-1 rounded-ctl border border-line px-3 py-2.5">
          <h4 className="eyebrow">Depends on</h4>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {needs.map((record) => (
              <li key={record.id} className="flex flex-wrap items-center gap-x-2 text-[12px] leading-5 text-ink-2">
                <code className="rounded-xs border border-line bg-n-50 px-1.5 text-[11px]">{record.id}</code>
                <span className="min-w-0 flex-1">
                  {record.title} · {record.owner || "no MetLife owner yet"} · before {enablerNeeded[record.needed]}
                </span>
                <span className="tag" data-tone={statusOf(record) === "verified" ? "success" : "warning"}>
                  {statusOf(record) === "verified" ? "Verified" : "Waiting"}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="flex flex-col gap-1">
        <h4 className="eyebrow">Description</h4>
        <p className="text-[13px] leading-5 text-ink-2">{task.description}</p>
      </div>

      <div className="flex flex-col gap-1 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
        <h4 className="eyebrow">Details</h4>
        <p className="text-[13px] leading-5 text-ink-2">{task.detail}</p>
      </div>

      <footer
        className="mt-auto flex flex-wrap items-center gap-1 border-t border-line pt-3"
        aria-label="Requirements this task delivers"
      >
        {task.reqs.map((code) => (
          <span
            key={code}
            title={
              requirements.find((requirement) => requirement.code === code)
                ?.title
            }
            className="rounded-xs border border-ai-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 font-medium text-blue-700"
          >
            {code}
          </span>
        ))}
        {task.scenarios.length > 0 && (
          <span className="ml-auto text-[11px] text-ink-3">
            {task.scenarios.length}{" "}
            {task.scenarios.length === 1 ? "scenario" : "scenarios"}
          </span>
        )}
      </footer>
        </div>
      )}
    </article>
  );
}

export default function BuildPlan({
  system,
  approved,
  onRequestChanges,
  onApprove,
  onReopen,
}) {
  const { running, steps, stop } = usePlanRun(system.id);
  const { records: enablers } = enablerStore.use(system.id);
  const [buildView, setBuildView] = useState("tasks");
  const [selectedPhase, setSelectedPhase] = useState(() => String(buildPlan.phases[0]?.n ?? 1));
  const [expandedTask, setExpandedTask] = useState(null);


  if (running) return <PlanRun steps={steps} onStop={stop} />;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {approved && (
        <PlanApprovedBanner approved={approved} />
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Build plan
              <span className="tag" data-tone="ai">
                AI draft · for review
              </span>
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Tasks to deliver the approved requirements. Every task names the
              requirements it answers and the scenarios that check it.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Tasks", value: buildPlan.tasks.length },
              { label: "Requirements", value: requirements.length },
              { label: "Phases", value: buildPlan.phases.length },
              { label: "Estimate", value: `${buildPlan.estimateDays} days` },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3"
              >
                <dt className="eyebrow max-sm:tracking-[0.02em]">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mt-2 text-[11px] leading-4 text-ink-3 sm:text-right">
            Task estimates add up to about 45 h of AIAE work, which fits the
            6-day estimate. Tasks with no scenario are infrastructure, review or
            packaging work, not untested code.
          </p>
        </header>

        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3 sm:px-6">
          <span className="eyebrow">Built from</span>
          {buildPlan.inputs.map((input) => (
            <span
              key={input.id}
              className="rounded-full border border-line bg-n-50 px-2.5 py-0.5 text-[12px] text-ink-2"
            >
              {input.label}
              <span className="text-ink-3"> · {input.detail}</span>
            </span>
          ))}
        </div>

        <div className="border-b border-line px-5 sm:px-6">
          <div role="tablist" aria-label="Build plan views" className="flex gap-5 overflow-x-auto">
            {[
              ["tasks", "Build tasks"],
              ["dependencies", "Dependencies"],
              ["risks", "Risks & scope"],
            ].map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={buildView === value}
                onClick={() => setBuildView(value)}
                className={`shrink-0 border-b-2 px-1 py-3 text-[13px] font-medium transition-colors ${buildView === value ? "border-primary text-primary-ink" : "border-transparent text-ink-3 hover:text-ink"}`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {buildView === "tasks" && (
          <section className="px-4 py-5 sm:px-6" aria-label="Build tasks by phase">
            <div className="flex flex-wrap items-end justify-between gap-2">
              <div>
                <h3 className="text-[15px] font-semibold text-ink">Tasks by phase</h3>
                <p className="mt-1 text-[12px] leading-5 text-ink-3">Select a phase, then expand any task to review its requirements, dependencies and implementation details.</p>
              </div>
              <span className="text-[12px] text-ink-3">{buildPlan.tasks.length} tasks · {buildPlan.phases.length} phases</span>
            </div>
            <div role="group" aria-label="Select build phase" className="mt-4 flex flex-wrap gap-2">
              {buildPlan.phases.map((phase) => {
                const chosen = selectedPhase === String(phase.n);
                const count = buildPlan.tasks.filter((task) => String(task.phase) === String(phase.n)).length;
                return (
                  <button
                    key={phase.n}
                    type="button"
                    aria-pressed={chosen}
                    onClick={() => { setSelectedPhase(String(phase.n)); setExpandedTask(null); }}
                    className={`min-h-9 rounded-ctl border px-3 py-1.5 text-[13px] font-medium transition-colors ${chosen ? "border-blue-200 bg-blue-50 text-blue-800" : "border-line bg-surface text-ink-2 hover:bg-n-50"}`}
                  >
                    Phase {phase.n} <span className="ml-1 text-[11px] opacity-70">{count}</span>
                  </button>
                );
              })}
            </div>
            {buildPlan.phases.filter((phase) => String(phase.n) === selectedPhase).map((phase) => (
              <div key={phase.n} className="mt-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
                  <h4 className="text-[14px] font-semibold text-ink">Phase {phase.n} · {phase.label}</h4>
                  <span className="text-[12px] text-ink-3">{buildPlan.tasks.filter((task) => String(task.phase) === selectedPhase).length} tasks</span>
                </div>
                <ol className="m-0 flex list-none flex-col gap-2 p-0">
                  {buildPlan.tasks.filter((task) => String(task.phase) === selectedPhase).map((task) => (
                    <li key={task.id} className="min-w-0">
                      <TaskCard task={task} enablers={enablers} expanded={expandedTask === task.id} onToggle={() => setExpandedTask((current) => current === task.id ? null : task.id)} />
                    </li>
                  ))}
                </ol>
              </div>
            ))}
          </section>
        )}

        {buildView === "dependencies" && (
          <section className="px-5 py-5 sm:px-6">
            <h3 className="mb-2 text-[15px] font-semibold text-ink">Task execution order</h3>
        <section className="px-0 py-0">
          <h3 className="eyebrow">Critical path</h3>
          <p className="mt-1 flex flex-wrap items-center gap-1.5 text-[12px] leading-5 text-ink-2">
            {["T-01", "T-02", "T-03", "T-04", "T-05 / T-06", "T-07", "T-08 / T-09", "T-10", "T-11", "T-12", "T-13", "T-14"].map((step, index, list) => (
              <span key={step} className="flex items-center gap-1.5">
                <code className="rounded-xs border border-line bg-n-50 px-1.5 py-0.5 text-[11px] font-medium text-ink-2">
                  {step}
                </code>
                {index < list.length - 1 && (
                  <span aria-hidden="true" className="text-ink-3">
                    →
                  </span>
                )}
              </span>
            ))}
          </p>
          <p className="mt-1 text-[11px] leading-4 text-ink-3">
            Tasks on the same step run in parallel; everything else waits on the
            step before it.
          </p>
        </section>


            <div className="mt-5 border-t border-line pt-4">
              <h4 className="text-[14px] font-semibold text-ink">External enablers</h4>
              <p className="mt-1 text-[12px] text-ink-3">Pending prerequisites remain attached to their related tasks in the Build tasks view.</p>
              <ul className="mt-3 flex list-none flex-col gap-2 p-0">
                {enablers.map((record) => (
                  <li key={record.id} className="flex flex-wrap items-center gap-2 rounded-ctl border border-line px-3 py-2 text-[12px] text-ink-2">
                    <code className="rounded-xs bg-n-50 px-1.5 py-0.5">{record.id}</code>
                    <span className="min-w-0 flex-1">{record.title} · {record.owner || "No owner yet"}</span>
                    <span className="tag" data-tone={statusOf(record) === "verified" ? "success" : "warning"}>{statusOf(record) === "verified" ? "Verified" : "Waiting"}</span>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}

        {buildView === "risks" && (
          <section className="px-5 py-5 sm:px-6">
        <section className="grid grid-cols-1 gap-x-8 gap-y-5 lg:grid-cols-2">
          <div>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Risks</h3>
            <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
              {buildPlan.risks.map((risk) => (
                <li key={risk.id} className="rounded-ctl border border-line px-3 py-2.5">
                  <span className="block text-[13px] leading-5 font-semibold text-ink">
                    <span className="mr-1.5 font-mono text-[11px] text-ink-3">{risk.id}</span>
                    {risk.title}
                  </span>
                  <span className="block text-[12px] leading-5 text-ink-2">{risk.detail}</span>
                  <span className="block text-[12px] leading-5 text-ink-3">Mitigation: {risk.mitigation}</span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Led by MetLife, not estimated here</h3>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
              The estimate is AIAE's work only.
            </p>
            <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
              {buildPlan.external.map((line) => (
                <li key={line} className="rounded-ctl border border-line px-3 py-2 text-[13px] leading-5 text-ink-2">
                  {line}
                </li>
              ))}
            </ul>
          </div>
        </section>


          </section>
        )}

        <PlanGateBar
          system={system}
          approved={approved}
          onApprove={onApprove}
          onRequestChanges={onRequestChanges}
          onReopen={onReopen}
        />
      </article>
    </div>
  );
}
