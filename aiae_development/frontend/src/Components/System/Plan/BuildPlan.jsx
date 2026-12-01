/* Implementation Plan review; shared legacy progress helpers stay available. */
/* eslint-disable react-refresh/only-export-components --
   The page shares its progress store and retained run helpers with other screens. */
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import {
  ArrowUpRightIcon,
  BeakerIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ClockIcon,
  ListBulletIcon,
  LockOpenIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Drawer from "../../../util/Drawer";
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
  requirementDetails,
  testScenarios,
  CASES_PER_SCENARIO,
  currentUser,
  directoryUsers,
} from "../../../data/mockData";
import PageHeader from "../../Layout/PageHeader";
import Dropdown from "../../../util/Dropdown";

const ICON = { strokeWidth: 1.75 };

/** Who must sign off the plan gate, with the person who holds each role. */
export const PLAN_APPROVERS = [
  { id: "business-owner", role: "Business Owner", personId: "dir-001" },
  { id: "technical-owner", role: "Technical Owner", personId: "dir-003" },
];

/**
 * The Implementation Plan approval survives page navigation in this session.
 * Run fields are retained for existing consumers; Test Cases are a separate stage.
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

  return state.created ? 50 : 0;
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

/** Keep mixed task estimates in the same working-hour unit. */
function estimateHours(value) {
  if (typeof value === "number") return value;
  const amount = Number.parseFloat(value) || 0;
  return /day/i.test(value ?? "") ? amount * 8 : amount;
}

function estimateLabel(value) {
  if (typeof value !== "number") return value || "To estimate";
  return `${value} ${value === 1 ? "hour" : "hours"}`;
}

function taskScope(task) {
  return task.implementation?.scope || task.detail || task.description || "";
}

function DetailList({ title, items, ordered = false }) {
  if (!items?.length) return null;
  const List = ordered ? "ol" : "ul";
  return (
    <section>
      <h3 className="eyebrow">{title}</h3>
      <List className={`mt-2 space-y-2 pl-5 text-[13px] leading-6 text-ink-2 ${ordered ? "list-decimal" : "list-disc"}`}>
        {items.map((item, index) => <li key={index}>{item}</li>)}
      </List>
    </section>
  );
}

function TaskDetails({ task, phase, system, onClose, returnFocus }) {
  const detail = task.implementation;
  const linkedRequirements = (task.reqs ?? []).map((id) => {
    const supplied = detail?.requirements?.find((item) => item.id === id);
    return supplied ?? requirementDetails.items.find((item) => (item.code ?? item.id) === id) ?? { id };
  });

  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const trap = (event) => {
      if (event.key !== "Tab") return;
      const controls = [...(document.querySelector('[role="dialog"]')?.querySelectorAll('button, a[href], input, select, textarea, [tabindex="0"]') ?? [])]
        .filter((element) => element.getClientRects().length);
      const first = controls[0];
      const last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault(); last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault(); first?.focus();
      }
    };
    document.addEventListener("keydown", trap);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", trap);
      returnFocus?.focus();
    };
  }, [returnFocus]);

  return (
    <Drawer title={task.title} description={`${task.id} · ${phase?.label ?? `Phase ${task.phase}`}`} width={800} onClose={onClose}>
      <div className="min-w-0 space-y-6 [overflow-wrap:anywhere]">
        <dl className="grid gap-3 rounded-ctl border border-line bg-n-25 p-4 text-[13px] sm:grid-cols-2">
          <div><dt className="eyebrow">Estimate</dt><dd className="mt-1 font-medium text-ink">{estimateLabel(task.estimate)}</dd></div>
          <div><dt className="eyebrow">Dependencies</dt><dd className="mt-1 text-ink-2">{task.deps?.join(", ") || "No dependencies"}</dd></div>
        </dl>
        {taskScope(task) && <section><h3 className="eyebrow">What to develop</h3><p className="mt-2 text-[13px] leading-6 text-ink-2">{taskScope(task)}</p>{task.description && task.description !== taskScope(task) && <p className="mt-2 text-[13px] leading-6 text-ink-2">{task.description}</p>}</section>}
        <DetailList title="How to implement" items={detail?.steps} ordered />
        {detail?.libraries?.length > 0 && <section>
          <h3 className="eyebrow">Libraries and tools</h3>
          {detail.note && <p className="mt-2 text-[12px] leading-5 text-ink-3">{detail.note}</p>}
          <div className="mt-3 overflow-x-auto rounded-ctl border border-line">
            <table className="w-full min-w-[440px] text-left text-[13px] leading-6">
              <thead className="border-b border-line bg-n-25"><tr><th scope="col" className="px-3 py-2 font-semibold text-ink">Library / tool</th><th scope="col" className="px-3 py-2 font-semibold text-ink">Use in this task</th></tr></thead>
              <tbody>{detail.libraries.map((library) => <tr key={library.name} className="border-b border-line last:border-b-0"><th scope="row" className="px-3 py-2 font-medium text-ink">{library.name}{library.source && <span className="block text-[11px] font-normal text-ink-3">{library.source}</span>}</th><td className="px-3 py-2 text-ink-2">{library.purpose}</td></tr>)}</tbody>
            </table>
          </div>
        </section>}
        <DetailList title="Approved data inputs" items={detail?.inputs} />
        <DetailList title="Proposed code areas" items={detail?.codeAreas} />
        <DetailList title="Integration contracts" items={detail?.interfaces} />
        <DetailList title="Expected deliverables" items={detail?.outputs} />
        <DetailList title="Acceptance criteria" items={detail?.acceptance} />
        {linkedRequirements.length > 0 && <section>
          <h3 className="eyebrow">Requirements</h3>
          <div className="mt-3 space-y-3">
            {linkedRequirements.map((requirement, index) => {
              const id = task.reqs[index];
              return <div key={id} className="border-t border-line pt-3 first:border-0 first:pt-0">
                <Link to={`/systems/${system.id}/requirements/review?req=${encodeURIComponent(id)}`} className="text-[13px] leading-6 font-semibold text-blue-700 underline decoration-blue-200 underline-offset-4">{id}{requirement.title ? ` · ${requirement.title}` : ""}</Link>
                {requirement.statement && <p className="mt-1 text-[13px] leading-6 text-ink-2">{requirement.statement}</p>}
                {requirement.acceptance && <p className="mt-1 text-[12px] leading-5 text-ink-3"><span className="font-medium">Requirement acceptance:</span> {requirement.acceptance}</p>}
              </div>;
            })}
          </div>
        </section>}
      </div>
    </Drawer>
  );
}

function TaskCard({ task, onOpen }) {
  return (
    <button type="button" onClick={onOpen} aria-label={`Open ${task.id}: ${task.title}`}
      className="flex h-full min-w-0 flex-col gap-3 rounded-card border border-line bg-surface p-4 text-left shadow-xs transition-colors hover:border-blue-300 hover:bg-blue-25 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 sm:p-5">
      <span className="flex items-center gap-3">
        <code className="rounded-ctl bg-blue-50 px-2 py-1 text-[11px] leading-4 text-blue-700">{task.id}</code>
        <span className="ml-auto text-[12px] leading-5 text-ink-3">{estimateLabel(task.estimate)}</span>
        <ArrowUpRightIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
      </span>
      <strong className="text-[14px] leading-6 font-semibold text-ink [overflow-wrap:anywhere]">{task.title}</strong>
      {taskScope(task) && <span className="line-clamp-2 text-[13px] leading-6 text-ink-3 [overflow-wrap:anywhere]">{taskScope(task)}</span>}
      <span className="mt-auto flex flex-wrap items-center justify-between gap-x-3 gap-y-2 border-t border-line pt-3">
        <span className="flex flex-wrap gap-1.5">{(task.reqs ?? []).map((id) => <span key={id} className="rounded-xs border border-line bg-surface px-1.5 py-0.5 font-mono text-[11px] leading-4 text-ink-3">{id}</span>)}</span>
        <span className="text-[12px] leading-5 text-ink-3">{task.deps?.length ? `After ${task.deps.join(", ")}` : "No dependencies"}</span>
      </span>
    </button>
  );
}

export default function BuildPlan({ system, approved, onRequestChanges, onApprove }) {
  const [selectedPhase, setSelectedPhase] = useState("all");
  const [selection, setSelection] = useState(null);
  const tasks = buildPlan.tasks.map((task) => {
    const update = {};
    if (task.id === "T-02" && /^Load (synthetic|sample|500 sample)/i.test(task.title)) {
      update.title = "Load the approved ER-based test dataset";
    }
    if (system.marketCode === "JP" && task.id === "T-07") {
      update.description = "Respect Japan quiet hours and the approved follow-up limit.";
      update.detail = "Hold email due during quiet hours from 21:00 to 08:00 JST until 08:00 JST, and never send a fourth follow-up.";
    }
    if (system.marketCode === "JP" && task.id === "T-08") {
      update.title = "Approved Japanese and English email templates";
      update.description = "Prepare the approved email template in the lead’s language for compliance review.";
      update.detail = "Select the approved Japanese or English email template and retain its version. Release the message only after the required compliance review; LINE, SMS and WhatsApp sending are outside this release.";
    }
    return {
      ...task,
      ...update,
      ...(task.implementation && update.detail ? { implementation: { ...task.implementation, scope: update.detail } } : {}),
    };
  });
  const phases = buildPlan.phases.filter((phase) => tasks.some((task) => String(task.phase) === String(phase.n)));
  const selectedTask = tasks.find((task) => task.id === selection?.id);
  const linkedRequirements = new Set(tasks.flatMap((task) => task.reqs ?? []));
  const hours = tasks.reduce((total, task) => total + estimateHours(task.estimate), 0);

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      <section className="card min-w-0 overflow-hidden">
        <PageHeader eyebrow="Plan" title="Implementation Plan" subtitle="The work to deliver your application, organized into phases and tasks."
          stats={[{ label: "Tasks", value: tasks.length }, { label: "Phases", value: phases.length }, { label: "Requirements", value: linkedRequirements.size }, { label: "Estimated hours", value: hours }]}
          approvalStatus={approved ? "approved" : "in-review"} approvalLabel={approved ? "Approved" : "For review"}
          approvalVersion={approved?.version ?? buildPlan.version} approvalAt={approved?.at} approvalBy={approved?.by} system={system} />
      </section>
      <section className="min-w-0" aria-labelledby="implementation-tasks-title">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h3 id="implementation-tasks-title" className="text-[16px] leading-6 font-semibold text-ink">Implementation tasks</h3>
          <div className="flex w-full items-center gap-2 sm:w-auto">
            <span className="text-[12px] text-ink-3">Phase</span>
            <div className="min-w-0 flex-1 sm:w-[260px]">
              <Dropdown field full ariaLabel="Filter tasks by phase" selected={selectedPhase}
                label={selectedPhase === "all" ? "All phases" : `${selectedPhase}. ${phases.find((phase) => String(phase.n) === selectedPhase)?.label ?? "Phase"}`}
                items={[{id:"all", label:"All phases"}, ...phases.map((phase) => ({id:String(phase.n), label:`${phase.n}. ${phase.label}`}))].map((item) => ({...item, onSelect:() => setSelectedPhase(item.id)}))} />
            </div>
          </div>
        </div>
        <div className="mt-5 space-y-6">
          {phases.filter((phase) => selectedPhase === "all" || String(phase.n) === selectedPhase).map((phase) => {
            const phaseTasks = tasks.filter((task) => String(task.phase) === String(phase.n));
            return <section key={phase.n} aria-labelledby={`plan-phase-${phase.n}`}>
              <header className="mb-3 flex items-center gap-3">
                <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl border border-line bg-surface text-[12px] font-medium text-ink-2">{phase.n}</span>
                <h4 id={`plan-phase-${phase.n}`} className="min-w-0 text-[14px] leading-6 font-semibold text-ink">{phase.label}</h4>
                <span className="ml-auto shrink-0 text-[12px] text-ink-3">{phaseTasks.length} {phaseTasks.length === 1 ? "task" : "tasks"}</span>
              </header>
              <div className="grid min-w-0 gap-3 md:grid-cols-2">
                {phaseTasks.map((task) => <TaskCard key={task.id} task={task} onOpen={(event) => setSelection({ id:task.id, trigger:event.currentTarget })} />)}
              </div>
            </section>;
          })}
          {!tasks.length && <p className="rounded-card border border-line bg-surface px-4 py-10 text-center text-[13px] text-ink-3">No implementation tasks in this plan yet.</p>}
        </div>
      </section>
      <footer className="card flex flex-wrap items-center justify-end gap-2 px-4 py-4 sm:px-6">
        {approved ? <span className="tag" data-tone="success">Approved</span> : <>
          <button type="button" className="btn btn--secondary" onClick={onRequestChanges}>Request changes</button>
          <button type="button" className="btn btn--approve" onClick={onApprove} disabled={!tasks.length}>Approve</button>
        </>}
      </footer>
      {selectedTask && <TaskDetails key={selectedTask.id} task={selectedTask} phase={phases.find((phase) => String(phase.n) === String(selectedTask.phase))} system={system} returnFocus={selection.trigger} onClose={() => setSelection(null)} />}
    </div>
  );
}
