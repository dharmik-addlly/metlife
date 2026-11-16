/* eslint-disable react-refresh/only-export-components --
The evidence job is one screen: the store the report lifecycle reads lives
here beside the view that writes it. */
import { useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useDevMode } from "../../../hooks/useDevMode";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChatBubbleLeftRightIcon,
  ChevronRightIcon,
  DocumentArrowDownIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { CandidateCard } from "../CandidateCard";
import { createSessionStore } from "../../../util/sessionStore";
import {
  requirements,
  testScenarios,
  testingRun,
  CASES_PER_SCENARIO,
} from "../../../data/mockData";
import {
  EvidenceDrawer,
  StatusChip,
  failingScenarioId,
  issueFixed,
  testingProgress,
} from "./Testing";

const ICON = { strokeWidth: 1.75 };
const TOTAL_SCENARIOS = testScenarios.scenarios.length;
const TOTAL_CASES = TOTAL_SCENARIOS * CASES_PER_SCENARIO;
const TOTAL_REQS = requirements.length;

/** What the evidence job does, in order, before the report appears. */
const EVIDENCE_STEPS = [
  {
    id: "collect",
    label: `Collecting ${TOTAL_SCENARIOS} scenario results and ${TOTAL_CASES} test cases from Run 1`,
  },
  {
    id: "coverage",
    label: "Writing requirement coverage and recorded development evidence",
  },
  {
    id: "signoff",
    label: "Preparing the sign-off pack for the test approvers",
  },
];
const EVIDENCE_TICK = 950;

export const evidenceProgress = createSessionStore(() => ({
  creating: false,
  step: 0,
  createdAt: null,
  businessAt: null,
  technicalAt: null,
}));

const fmtDateTime = (ms) =>
  new Date(ms).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

const fmtDate = (ms) =>
  new Date(ms).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });

const readinessChecks = [
  { label: "All scenarios passed or accepted" },
  { label: "No unresolved failed scenarios" },
  { label: "Test report created" },
];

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

export default function EvidenceReport({
  system,
  onRequestChanges,
  onApproveEvidence,
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const { on: devMode } = useDevMode();
  const run = testingProgress.use(system.id);
  const ev = evidenceProgress.use(system.id);
  const [evidenceScenario, setEvidenceScenario] = useState(null);

  const resolved = run.issue?.status === "resolved";
  const accepted = run.issue?.status === "accepted";
  const decisionMade = issueFixed(run);
  const ready = run.done && decisionMade;

  /* The report is written once the run and its decision are complete. In dev
     mode the report is created on arrival, the same way Requirements prepares
     its view rather than sending you to another screen first. */
  useEffect(() => {
    if (ev.createdAt || ev.creating) return;
    if (location.state?.startEvidence === true || devMode) {
      evidenceProgress.write(system.id, (current) => ({
        ...current,
        creating: true,
        step: 0,
      }));
    }
  }, [location.state, devMode, ev.createdAt, ev.creating, system.id]);

  useEffect(() => {
    if (!ev.creating) return undefined;
    const timer = setInterval(() => {
      let finished = false;
      evidenceProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, EVIDENCE_STEPS.length);
        finished = next >= EVIDENCE_STEPS.length;
        return {
          ...current,
          step: next,
          creating: !finished,
          createdAt: finished
            ? current.createdAt ?? Date.now()
            : current.createdAt,
        };
      });
      if (finished) clearInterval(timer);
    }, EVIDENCE_TICK);
    return () => clearInterval(timer);
  }, [ev.creating, system.id]);

  const startCreating = () =>
    evidenceProgress.write(system.id, (current) => ({
      ...current,
      creating: true,
      step: 0,
    }));

  const approveBusiness = () =>
    evidenceProgress.write(system.id, (current) => ({
      ...current,
      businessAt: Date.now(),
    }));

  const approveTechnical = () => {
    evidenceProgress.write(system.id, (current) => ({
      ...current,
      technicalAt: Date.now(),
    }));
    onApproveEvidence?.();
  };

  const fullApproved = Boolean(ev.businessAt && ev.technicalAt);

  /* One scenario still carries its failure into the report until it is
     resolved; an accepted issue keeps the failure and shows the reason. */
  const sc04Status = resolved ? "passed" : accepted ? "accepted" : "failed";
  const scenarioStatus = (scenario) =>
    scenario.id === failingScenarioId && run.done ? sc04Status : "passed";
  const scenarioPassed = (scenario) => scenarioStatus(scenario) === "passed";

  const passedScenarios = ready
    ? testScenarios.scenarios.filter(scenarioPassed).length
    : 0;
  const passedCases = ready
    ? passedScenarios * CASES_PER_SCENARIO + (sc04Status === "accepted" ? CASES_PER_SCENARIO - 1 : 0)
    : 0;

  const reqRows = requirements.map((requirement) => {
    const scenarios = testScenarios.scenarios.filter(
      (scenario) => scenario.req === requirement.code,
    );
    return {
      code: requirement.code,
      title: requirement.title,
      scenarios,
      allPassed: scenarios.every(scenarioPassed),
    };
  });

  const coveredReqs = reqRows.filter((row) => row.allPassed).length;

  const readiness = readinessChecks.map((check) => {
    if (check.label === "All scenarios passed or accepted") return { ...check, ok: ready };
    if (check.label === "No unresolved failed scenarios") return { ...check, ok: decisionMade };
    if (check.label === "Test report created") return { ...check, ok: Boolean(ev.createdAt) };
    return { ...check, ok: false };
  });
  const passedChecks = readiness.filter((r) => r.ok).length;

  const downloadSummary = () => {
    const lines = [
      `Test report · Version 1`,
      `${system.name}`,
      `${testingRun.versionLabel} · created ${ev.createdAt ? fmtDateTime(ev.createdAt) : "—"}`,
      `Scenarios passed: ${passedScenarios}/${TOTAL_SCENARIOS}`,
      `Plan test cases: ${passedCases}/${TOTAL_CASES}`,
      `Requirements covered: ${coveredReqs}/${TOTAL_REQS}`,
      `Leads tested: ${testingRun.leads} ${testingRun.datasetLabel}`,
      run.issue
        ? `Issue: ${testingRun.issue.id} · ${testingRun.issue.title} · ${
            resolved
              ? "resolved and re-tested"
              : accepted
                ? `accepted — ${run.issue.acceptReason ?? ""}`
                : "open"
          }`
        : `Issue: none`,
      `Environment: ${testingRun.environment.map((row) => `${row.label} ${row.value}`).join(" · ")}`,
      `Approved controls: ${testingRun.safety.join(" · ")}`,
      ``,
      `Sign-off: ${
        ev.businessAt
          ? `Business Owner ${testingRun.approver} acknowledged the limitations ${fmtDate(ev.businessAt)}`
          : "Business Owner not signed"
      } · ${
        ev.technicalAt
          ? `AIAE Technical Reviewer Rohan Gupta approved ${fmtDate(ev.technicalAt)}`
          : "AIAE Technical Reviewer not signed"
      }`,
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/plain" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `test-report-${system.id}-v1.txt`;
    link.click();
    URL.revokeObjectURL(url);
  };

  /* Nothing to report until the run and its decision exist. In dev mode the
     report is shown anyway, so the screen can be built behind its gate. */
  if (!run.done && !devMode) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <span className="tag" data-tone="info">
            <InformationCircleIcon
              className="h-3 w-3"
              aria-hidden="true"
              {...ICON}
            />
            Test report
          </span>
          <h1 className="mt-3 mb-0 text-[18px] leading-7 font-semibold text-ink">
            The test run has not finished
          </h1>
          <p className="mt-1 mb-4 text-[13px] leading-5 text-ink-2">
            The test report for {testingRun.versionLabel} is created after
            the run finishes and every failed scenario has your decision.
          </p>
          <button
            type="button"
            onClick={() =>
              navigate(`/systems/${system.id}/test/running`, {
                state: { startTesting: true },
              })
            }
            className="btn btn--primary"
          >
            Go to testing
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </article>
      </div>
    );
  }

  if (!decisionMade && !devMode) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <div className="banner flex flex-wrap items-center gap-3" data-tone="warning">
          <ExclamationTriangleIcon
            className="h-5 w-5 shrink-0 text-warning-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              1 scenario needs your decision
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {testingRun.issue.id} · {testingRun.issue.title}. Resolve or
              accept it on the testing screen before the test report is
              created.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/test/running`)}
            className="btn btn--secondary shrink-0"
          >
            Review failed scenario
            <ChevronRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </div>
      </div>
    );
  }

  if (ev.creating) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <Loader
          title="Writing the test report…"
          subtitle={`${testingRun.versionLabel} · ${TOTAL_SCENARIOS} scenarios · ${TOTAL_CASES} test cases`}
          agent={{
            title: "Testing agent",
            icon: ShieldCheckIcon,
            desc: "Collating development results, coverage and sign-off for approvers.",
          }}
          lines={EVIDENCE_STEPS}
          current={ev.step}
        />
      </div>
    );
  }

  if (!ev.createdAt) {
    return (
      <div className="mx-auto flex max-w-[720px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <span className="tag" data-tone="success">
            <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            Ready
          </span>
          <h1 className="mt-3 mb-0 text-[18px] leading-7 font-semibold text-ink">
            Create the test report
          </h1>
          <p className="mt-1 mb-4 text-[13px] leading-5 text-ink-2">
            All {TOTAL_SCENARIOS} scenarios and {TOTAL_CASES} test cases are
            decided. The report collects the results, coverage, issue history
            and sign-off into one document for approvers.
          </p>
          <button
            type="button"
            onClick={startCreating}
            className="btn btn--primary"
          >
            <DocumentArrowDownIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Create test report
          </button>
        </article>
      </div>
    );
  }

  /* ─── Main report view ─── */
  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {/* Success banner when fully approved */}
      {fullApproved && (
        <div
          className="banner flex flex-wrap items-center gap-3"
          data-tone="success"
        >
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Test report approved · Version 1 ready for demonstration
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Approved by {testingRun.approver} (Business Owner) and Rohan
              Gupta (AIAE Technical Reviewer). This is AIAE development
              validation; it is not SIT, QA or UAT.
            </p>
          </div>
          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/test/demo`)}
            className="btn btn--secondary shrink-0"
          >
            Go to Demonstration
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </div>
      )}

      {/* ─── Main report card ─── */}
      <article className="card flex min-w-0 flex-col overflow-hidden px-0 py-0">
        {/* Header */}
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Test · Test report
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {testingRun.versionLabel} · tested {fmtDateTime(ev.createdAt)}{" "}
              using {testingRun.leads} synthetic leads.
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 lg:items-end">
            <dl className="grid grid-cols-3 gap-2 lg:flex">
              <Stat
                label="Scenarios"
                value={`${passedScenarios}/${TOTAL_SCENARIOS}`}
              />
              <Stat label="Cases" value={`${passedCases}/${TOTAL_CASES}`} />
              <Stat label="Reqs" value={`${coveredReqs}/${TOTAL_REQS}`} />
            </dl>
            <button
              type="button"
              onClick={downloadSummary}
              className="btn btn--secondary btn--sm"
            >
              <DocumentArrowDownIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Download
            </button>
          </div>
        </header>

        {/* Tested version */}
        <div className="border-b border-line px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Tested version
          </h2>
          <p className="mt-1.5 mb-0 text-[13px] leading-5 text-ink-2">
            {testingRun.versionLabel} · tested {fmtDateTime(ev.createdAt)}{" "}
            using {testingRun.leads} synthetic leads.
          </p>
        </div>

        {/* Overall outcome */}
        <div className="border-b border-line px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Overall outcome
          </h2>
          <p className="mt-1.5 mb-0 text-[13px] leading-5 text-ink-2">
            {passedScenarios} of {TOTAL_SCENARIOS} scenarios{" "}
            <strong className="font-semibold text-ink">passed</strong> ·{" "}
            {passedCases} of {TOTAL_CASES} test cases passed.
          </p>
        </div>

        {/* Requirement coverage */}
        <div className="border-b border-line px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Requirement coverage
          </h2>
          <ul className="mt-3 m-0 flex list-none flex-col p-0">
            {reqRows.map((row, i) => (
              <li
                key={row.code}
                className={`flex flex-wrap items-center justify-between gap-x-3 gap-y-2 py-3 ${
                  i < reqRows.length - 1 ? "border-b border-line" : ""
                }`}
              >
                <div className="flex min-w-0 flex-[1_1_16rem] items-center gap-3">
                  <span className="tag shrink-0" data-tone="ai">
                    {row.code}
                  </span>
                  <span className="min-w-0 text-[13px] leading-5 text-ink">
                    {row.title}
                  </span>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <span className="text-[12px] leading-4 text-ink-3">
                    {row.scenarios.length} scenarios
                  </span>
                  {row.allPassed ? (
                    <StatusChip status="passed" />
                  ) : (
                    <span className="tag shrink-0" data-tone="warning">
                      Accepted risk
                    </span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>

        {/* Resolved or accepted failure */}
        {run.issue && resolved && (
          <div className="border-b border-line px-5 py-4 sm:px-6">
            <h2 className="text-[15px] leading-5 font-semibold text-ink">
              Resolved failures
            </h2>
            <div className="mt-3 rounded-ctl border border-success-200 bg-success-50 px-4 py-3">
              <div className="flex items-center gap-2">
                <CheckCircleIcon
                  className="h-4 w-4 shrink-0 text-success-700"
                  aria-hidden="true"
                  {...ICON}
                />
                <strong className="text-[13px] leading-5 font-semibold text-ink">
                  {testingRun.issue.id} · Resolved and re-tested
                </strong>
              </div>
              <p className="mt-1 mb-0 text-[12px] leading-4 text-ink-2">
                The failed case passed after the fix and its resolution is
                included in the test record.
              </p>
            </div>
          </div>
        )}

        {run.issue && accepted && (
          <div className="border-b border-line px-5 py-4 sm:px-6">
            <h2 className="text-[15px] leading-5 font-semibold text-ink">
              Resolved failures
            </h2>
            <div className="mt-3 rounded-ctl border border-warning-200 bg-warning-50 px-4 py-3">
              <div className="flex items-center gap-2">
                <ExclamationTriangleIcon
                  className="h-4 w-4 shrink-0 text-warning-700"
                  aria-hidden="true"
                  {...ICON}
                />
                <strong className="text-[13px] leading-5 font-semibold text-ink">
                  {testingRun.issue.id} · Accepted with a recorded decision
                </strong>
              </div>
              <p className="mt-1 mb-0 text-[12px] leading-4 text-ink-2">
                {run.issue.acceptReason ??
                  "Accepted without a fix; the reason is logged."}
              </p>
            </div>
          </div>
        )}

        {/* Evidence links */}
        <div className="px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Evidence links
          </h2>
          <ul className="mt-3 m-0 flex list-none flex-col p-0">
            {testScenarios.scenarios.map((scenario, i) => (
              <li
                key={scenario.id}
                className={`flex items-center justify-between gap-3 py-3 ${
                  i < testScenarios.scenarios.length - 1
                    ? "border-b border-line"
                    : ""
                }`}
              >
                <button
                  type="button"
                  onClick={() => setEvidenceScenario(scenario)}
                  className="-mx-2 flex min-h-10 min-w-0 flex-1 items-center gap-3 rounded-ctl px-2 text-left transition-colors duration-150 hover:bg-n-25"
                >
                  <strong className="shrink-0 font-mono text-[12px] leading-4 whitespace-nowrap text-blue-700">
                    {scenario.id}
                  </strong>
                  <span className="min-w-0 text-[13px] leading-5 text-ink">
                    {scenario.title}
                  </span>
                </button>
                <ChevronRightIcon
                  className="h-4 w-4 shrink-0 text-ink-3"
                  aria-hidden="true"
                  {...ICON}
                />
              </li>
            ))}
          </ul>
        </div>
      </article>

      {/* ── Approval gate bar, in flow under the report ─── */}
      {!fullApproved && (
        <section className="card flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex min-w-0 items-start gap-3">
            <span
              aria-hidden="true"
              className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-success-200 text-[12px] leading-none font-semibold text-success-700 tabular-nums"
            >
              {passedChecks}/{readiness.length}
            </span>
            <div className="min-w-0">
              <p className="m-0 text-[14px] leading-6 font-semibold text-ink">
                {ev.businessAt
                  ? "Business Owner acknowledged the limitations · Technical Reviewer sign-off pending"
                  : "Test report ready for approval"}
              </p>
              <p className="mt-0.5 mb-0 text-[13px] leading-5 text-ink-3">
                {ev.businessAt
                  ? "You're approving as AIAE Technical Reviewer · Rohan Gupta"
                  : "You're acknowledging the limitations as Business Owner"}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary"
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Request changes
            </button>
            <button
              type="button"
              onClick={ev.businessAt ? approveTechnical : approveBusiness}
              className="btn btn--approve"
            >
              <CheckIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {ev.businessAt
                ? "Technical sign-off · Rohan Gupta"
                : "Approve test report"}
            </button>
          </div>
        </section>
      )}

      <CandidateCard note="Every result in this report was recorded against this candidate and commit." />

      <section className="card px-5 py-4 sm:px-6" aria-label="Limitation register">
        <h3 className="m-0 text-[14px] leading-5 font-semibold text-ink">Limitation register</h3>
        <p className="mt-0.5 mb-0 text-[12px] leading-5 text-ink-3">
          What this development validation does not cover. It is not SIT, QA or UAT.
        </p>
        <ul className="m-0 mt-3 flex list-none flex-col gap-1.5 p-0">
          {testingRun.limitations.map((item) => (
            <li key={item.id} className="flex gap-2 text-[13px] leading-5 text-ink-2">
              <span className="font-mono text-[11px] leading-5 text-ink-3">{item.id}</span>
              {item.text}
            </li>
          ))}
        </ul>
      </section>

      {/* ── Next step bar, in flow at the end of the page ─── */}
      {fullApproved && (
        <section className="card flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="min-w-0">
            <p className="m-0 text-[14px] leading-6 font-semibold text-ink">
              Next stage · Demonstration
            </p>
            <p className="mt-0.5 mb-0 text-[13px] leading-5 text-ink-3">
              Show the candidate, its evidence and its limitations, and record
              feedback. MetLife leads SIT, QA and UAT afterwards.
            </p>
          </div>

          <button
            type="button"
            onClick={() => navigate(`/systems/${system.id}/test/demo`)}
            className="btn btn--primary shrink-0"
          >
            Go to Demonstration
            <ArrowRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </section>
      )}

      {/* Evidence Drawer */}
      {evidenceScenario && (
        <EvidenceDrawer
          scenario={evidenceScenario}
          failed={
            evidenceScenario.id === failingScenarioId &&
            !resolved &&
            !accepted
          }
          onClose={() => setEvidenceScenario(null)}
        />
      )}
    </div>
  );
}