/* eslint-disable react-refresh/only-export-components --
   The test run is one screen: the store the lifecycle rail reads lives here
   beside the view that writes it. */
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useDevMode } from "../../../hooks/useDevMode";
import {
  ArrowPathIcon,
  ArrowRightIcon,
  BeakerIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDownIcon,
  CircleStackIcon,
  CodeBracketIcon,
  EyeIcon,
  FlagIcon,
  MinusCircleIcon,
  PlayIcon,
  ShieldCheckIcon,
  SparklesIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import Drawer from "../../../util/Drawer";
import Loader, { Spinner } from "../../../util/Loader";
import { createSessionStore } from "../../../util/sessionStore";
import { CASE_TONE, casesFor } from "../Requirement/testCasesProgress";
import {
  requirements,
  testScenarios,
  testingRun,
  CASES_PER_SCENARIO,
  candidate,
  testCasesScreen,
} from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };
const RUN_TICK = 760;
const FIX_TICK = 820;

/* The fixture still carries the prototype's branch/PR wording. Only the
   bounded repair is shown here: no branch, pull request or merge is claimed. */
const FIX_STEP_LABELS = {
  apply: "Applying the approved fix to the exact candidate",
  pr: "Re-running the candidate checks after the fix",
  merge: "Recording the repaired candidate version",
};

/**
 * Stage 08 · the demonstration: the feedback recorded and who has said the
 * candidate is ready to package. Kept with the test run the rail reads.
 */
export const demoProgress = createSessionStore(() => ({
  feedback: [],
  signoffs: [],
  ready: false,
}));

/**
 * The sandbox test run, kept where the stage rail can read it.
 *
 * Leaving the stage and coming back shows where the run got to, the decision
 * on the failed case survives navigation, and nothing is written to storage.
 */
export const testingProgress = createSessionStore(() => ({
  started: false,
  step: 0,
  done: false,
  stopped: false,
  issue: null,
  fixStep: 0,
  fixRunning: false,
}));

const TOTAL_SCENARIOS = testScenarios.scenarios.length;
const TOTAL_CASES = TOTAL_SCENARIOS * CASES_PER_SCENARIO;
const PREPARE_COUNT = testingRun.prepareSteps.length;

const scenariosFor = (code) =>
  testScenarios.scenarios.filter((scenario) => scenario.req === code);

export const failingScenarioId = testingRun.failingScenario;
export const issueFixed = (state) =>
  state.issue?.status === "resolved" || state.issue?.status === "accepted";

/** Every requirement checked, in order, with its scenarios and cases. */
const runSteps = [
  ...testingRun.prepareSteps,
  ...requirements.map((requirement) => {
    const count = scenariosFor(requirement.code).length;

    return {
      id: requirement.code,
      label: `Checking ${requirement.code} · ${count} scenarios · ${
        count * CASES_PER_SCENARIO
      } test cases`,
    };
  }),
  testingRun.recordStep,
];

/** What the development environment saw for a scenario, in the state it is in now. */
const observedOf = (scenario, failed) => {
  const result = testingRun.results[scenario.id] ?? {};
  if (failed && result.failObserved) return result.failObserved;

  return result.observed ?? scenario.then;
};

const counterOf = (scenario, failed) => {
  const result = testingRun.results[scenario.id] ?? {};
  if (failed && result.failCounter) return result.failCounter;

  return result.counter ?? `${testingRun.leads} leads checked · verified`;
};

/** A scenario's status at a point in the run. */
const statusFor = (scenario, step, done, fixed) => {
  if (done || fixed) {
    if (fixed) return "passed";
    return scenario.id === failingScenarioId ? "failed" : "passed";
  }

  const groupIndex = requirements.findIndex(
    (requirement) => requirement.code === scenario.req,
  );
  const groupStep = PREPARE_COUNT + groupIndex;

  if (step > groupStep) return "passed";
  if (step === groupStep) return "running";

  return "queued";
};

/** How one of the cases ended, given how its scenario ended. */
const caseStatusFor = (testCase, scenarioStatus) => {
  if (scenarioStatus === "passed") return "passed";
  if (scenarioStatus === "failed") {
    return testCase.type === "positive" ? "failed" : "passed";
  }

  return scenarioStatus === "running" ? "running" : "queued";
};

const caseSummary = (scenarioStatus) => {
  if (scenarioStatus === "running") return `Running ${CASES_PER_SCENARIO} cases…`;
  if (scenarioStatus === "queued") return `${CASES_PER_SCENARIO} cases ready`;
  if (scenarioStatus === "failed") return `${CASES_PER_SCENARIO - 1} passed · 1 failed`;

  return `${CASES_PER_SCENARIO} of ${CASES_PER_SCENARIO} passed`;
};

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

export function StatusChip({ status }) {
  if (status === "running") {
    return (
      <span className="tag shrink-0" data-tone="ai">
        <Spinner size={12} />
        In progress
      </span>
    );
  }

  if (status === "passed") {
    return (
      <span className="tag shrink-0" data-tone="success">
        <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
        Tested · Passed
      </span>
    );
  }

  if (status === "failed") {
    return (
      <span className="tag shrink-0" data-tone="danger">
        <MinusCircleIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
        Tested · Failed
      </span>
    );
  }

  return (
    <span className="tag shrink-0">
      <MinusCircleIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
      Not tested
    </span>
  );
}

/** One scenario: its status, its cases, and what the development environment saw. */
/** Compact scenario row; the failed case is the only test case opened by default. */
function ScenarioRow({ scenario, status, onOpenEvidence }) {
  const failed = status === "failed";
  const cases = casesFor(scenario);
  return (
    <details className="group/scenario border-t border-line first:border-t-0" defaultOpen={failed}>
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-x-3 gap-y-2 px-4 py-3 transition-colors hover:bg-n-25 sm:px-5 [&::-webkit-details-marker]:hidden">
        <StatusChip status={status} />
        <span className="min-w-0 flex-[1_1_260px]">
          <span className="flex flex-wrap items-center gap-2">
            <code className="font-mono text-[11px] text-blue-700">{scenario.id}</code>
            <strong className="text-[13px] font-semibold leading-5 text-ink">{scenario.title}</strong>
          </span>
          <span className="block text-[12px] leading-5 text-ink-3">
            {scenario.req} · {scenario.type ? `${scenario.type[0].toUpperCase()}${scenario.type.slice(1)} path` : "Happy path"} · {caseSummary(status)}
          </span>
        </span>
        <ChevronDownIcon className="h-4 w-4 shrink-0 text-ink-3 transition-transform group-open/scenario:rotate-180" aria-hidden="true" {...ICON} />
      </summary>
      <div className="border-t border-line bg-n-25 px-4 py-4 sm:px-5">
        <p className="mb-3 text-[13px] leading-5 text-ink-2">
          <span className="eyebrow mr-2">Question</span>
          Does &ldquo;{scenario.then}&rdquo; hold for {scenario.given} when {scenario.when}?
        </p>
        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {cases.map((testCase) => {
            const caseStatus = caseStatusFor(testCase, status);
            const caseFailed = caseStatus === "failed";
            return (
              <li key={testCase.id}>
                <details className="group/case overflow-hidden rounded-ctl border border-line bg-surface" defaultOpen={caseFailed}>
                  <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-3 py-3 hover:bg-n-25 [&::-webkit-details-marker]:hidden">
                    <span className="tag" data-tone={CASE_TONE[testCase.type]}>{testCase.label}</span>
                    <code className="font-mono text-[11px] text-ink-3">{testCase.id}</code>
                    <span className="min-w-0 flex-[1_1_180px] text-[13px] font-medium text-ink">{testCase.title}</span>
                    <StatusChip status={caseStatus} />
                    <ChevronDownIcon className="h-3.5 w-3.5 shrink-0 text-ink-3 transition-transform group-open/case:rotate-180" aria-hidden="true" {...ICON} />
                  </summary>
                  <div className="border-t border-line px-3 py-3">
                    <div className="grid gap-3 md:grid-cols-2">
                      <div>
                        <h4 className="eyebrow mb-1">Steps to follow</h4>
                        <ol className="m-0 list-decimal space-y-1 pl-4">
                          {testCase.steps.map((step, i) => <li key={`${testCase.id}-${i}`} className="text-[13px] leading-5 text-ink-2">{step}</li>)}
                        </ol>
                      </div>
                      <div>
                        <h4 className="eyebrow mb-1">Expected result</h4>
                        <p className="text-[13px] leading-5 text-ink-2">{testCase.expected}</p>
                      </div>
                    </div>
                    {(status === "passed" || status === "failed") && (
                      <div className={`mt-3 rounded-ctl border px-3 py-2.5 ${caseFailed ? "border-danger-200 bg-danger-50" : "border-success-200 bg-success-50"}`}>
                        <h4 className="eyebrow mb-1">Actual result</h4>
                        <p className="text-[13px] leading-5 text-ink">
                          {caseFailed ? observedOf(scenario, true) : testCase.type === "positive" ? observedOf(scenario, false) : `${testCase.expected} Verified in the development environment.`}
                        </p>
                      </div>
                    )}
                  </div>
                </details>
              </li>
            );
          })}
        </ul>
        {(status === "passed" || status === "failed") && (
          <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
            <p className="text-[12px] text-ink-3">{counterOf(scenario, failed)}</p>
            <button type="button" onClick={() => onOpenEvidence(scenario)} className="btn btn--secondary btn--sm">
              <EyeIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} /> View evidence
            </button>
          </div>
        )}
      </div>
    </details>
  );
}

/** Group existing scenarios under approved requirements, keeping failure visible. */
function ScenarioGroups({ scenarioStatus, onOpenEvidence }) {
  return (
    <div className="flex flex-col gap-2 px-4 py-4 sm:px-5">
      {requirements.map((requirement) => {
        const scenarios = scenariosFor(requirement.code);
        const failed = scenarios.filter((scenario) => scenarioStatus(scenario) === "failed").length;
        const passed = scenarios.filter((scenario) => scenarioStatus(scenario) === "passed").length;
        return (
          <details key={requirement.code} className="group/requirement overflow-hidden rounded-ctl border border-line" defaultOpen={failed > 0}>
            <summary className="flex cursor-pointer list-none flex-wrap items-center gap-3 bg-surface px-4 py-3 hover:bg-n-25 [&::-webkit-details-marker]:hidden">
              <code className="rounded-xs bg-blue-50 px-2 py-1 font-mono text-[11px] font-semibold text-blue-700">{requirement.code}</code>
              <span className="min-w-0 flex-[1_1_180px] text-[13px] font-semibold text-ink">{requirement.title}</span>
              <span className="text-[12px] text-ink-3">{passed}/{scenarios.length} passed</span>
              {failed > 0 && <span className="tag" data-tone="danger">{failed} failed</span>}
              <ChevronDownIcon className="h-4 w-4 text-ink-3 transition-transform group-open/requirement:rotate-180" aria-hidden="true" {...ICON} />
            </summary>
            <div className="border-t border-line">
              {scenarios.map((scenario) => (
                <ScenarioRow key={scenario.id} scenario={scenario} status={scenarioStatus(scenario)} onOpenEvidence={onOpenEvidence} />
              ))}
            </div>
          </details>
        );
      })}
    </div>
  );
}

/** The one proposed fix, with the diff and the checks that stay in place. */
function IssuePanel({ state, onApproveFix, onAccept, onRequestDifferent }) {
  const issue = testingRun.issue;
  const status = state.issue?.status ?? "open";
  const isResolved = status === "resolved";
  const isAccepted = status === "accepted";

  const adds = issue.diff.filter(([op]) => op === "+").length;
  const dels = issue.diff.filter(([op]) => op === "-").length;

  return (
    <article className="card overflow-hidden px-0 py-0">
      <header className="flex flex-col gap-3 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
        <div className="flex min-w-0 items-start gap-3">
          <span
            aria-hidden="true"
            className={`mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${
              isResolved || isAccepted
                ? "bg-success-50 text-success-700"
                : "bg-warning-50 text-warning-700"
            }`}
          >
            {isResolved ? (
              <CheckCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            ) : isAccepted ? (
              <FlagIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            ) : (
              <FlagIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            )}
          </span>

          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="tag">{issue.id}</span>
              <h2 className="text-[18px] leading-7 font-semibold tracking-[-0.02em] text-ink">
                {issue.title}
              </h2>
            </div>
            <p className="mt-1 max-w-[640px] text-[13px] leading-5 text-ink-2">
              {isResolved
                ? `Fixed and verified across all ${TOTAL_SCENARIOS} scenarios. Added to the audit trail for ${testingRun.versionLabel}.`
                : isAccepted
                  ? "Accepted without code changes. Your reason is logged for the test report."
                  : "AIAE detected one behavioural mismatch during automated test execution. Review the diagnosis and the proposed patch."}
            </p>
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5">
          <span
            className="tag"
            data-tone={issue.severity === "High" ? "danger" : "warning"}
          >
            {issue.severity} severity
          </span>
          <span className="tag">
            <CircleStackIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            {issue.leads} leads affected
          </span>
          <span className="tag" data-tone="ai">
            {issue.req}
          </span>
          {isResolved ? (
            <span className="tag" data-tone="success">
              <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
              Resolved
            </span>
          ) : isAccepted ? (
            <span className="tag">Accepted</span>
          ) : (
            <span className="tag" data-tone="warning">
              Needs your decision
            </span>
          )}
        </div>
      </header>

      <dl className="m-0 grid gap-px border-b border-line bg-line sm:grid-cols-3">
        {[
          { label: "Failed scenario", value: `${issue.scenario} · ${testingRun.issue.req}` },
          { label: "Data origin", value: issue.source },
          {
            label: "Safety perimeter",
            value: "0 messages sent without consent · no breach",
          },
        ].map((fact) => (
          <div key={fact.label} className="bg-surface px-5 py-3 sm:px-6">
            <dt className="eyebrow">{fact.label}</dt>
            <dd className="mt-1 text-[13px] leading-5 font-medium text-ink">
              {fact.value}
            </dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-4 px-5 py-5 sm:px-6 lg:grid-cols-2">
        <section className="flex flex-col gap-1 rounded-ctl border border-line bg-n-25 px-4 py-3">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">
            What happened
          </h3>
          <p className="m-0 text-[13px] leading-5 text-ink-2">{issue.happened}</p>
        </section>

        <section className="flex flex-col gap-2 rounded-ctl border border-line bg-n-25 px-4 py-3">
          <div className="flex flex-wrap items-center gap-2">
            <SparklesIcon className="h-4 w-4 text-ai-700" aria-hidden="true" {...ICON} />
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              Why it happened
            </h3>
            <span className="tag" data-tone="ai">
              Root cause found by AIAE
            </span>
          </div>
          <p className="m-0 text-[13px] leading-5 text-ink-2">{issue.why}</p>
        </section>
      </div>

      <section className="mx-5 mb-5 overflow-hidden rounded-ctl border border-line sm:mx-6">
        <header className="flex flex-wrap items-center gap-2 border-b border-line bg-n-25 px-4 py-2.5">
          <CodeBracketIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
          <h3 className="text-[14px] leading-5 font-semibold text-ink">
            Proposed fix
          </h3>
          <span className="tag" data-tone="ai">
            AIAE patch
          </span>
          <code className="ml-auto font-mono text-[11px] leading-4 text-ink-3">
            {issue.file}
          </code>
          <span className="text-[11px] leading-4 text-ink-3 tabular-nums">
            <span className="text-success-700">+{adds}</span>{" "}
            <span className="text-danger-700">−{dels}</span>
          </span>
        </header>

        <p className="border-b border-line px-4 py-3 text-[13px] leading-5 text-ink-2">
          {issue.fix}
        </p>

        <div className="overflow-x-auto bg-[#0d1526]">
          <table className="w-full border-collapse font-mono text-[12px] leading-5">
            <tbody>
              {issue.diff.map(([op, text], index) => (
                <tr
                  key={`${issue.id}-diff-${index}`}
                  className={
                    op === "+"
                      ? "bg-[#0f2b1c] text-[#b8e6c9]"
                      : op === "-"
                        ? "bg-[#2b1215] text-[#f3b5b0]"
                        : "text-[#d7e0ee]"
                  }
                >
                  <td className="w-8 px-2 text-right text-[#5b6b85] select-none">
                    {index + 1}
                  </td>
                  <td className="w-6 px-1 text-center select-none">{op}</td>
                  <td className="px-2 whitespace-pre-wrap break-words">
                    {text || " "}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid gap-4 px-5 pb-5 sm:px-6 lg:grid-cols-2">
        <section className="flex flex-col gap-2 rounded-ctl border border-line bg-n-25 px-4 py-3">
          <div className="flex items-center gap-2">
            <ShieldCheckIcon className="h-4 w-4 text-success-600" aria-hidden="true" {...ICON} />
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              Checks kept in place
            </h3>
          </div>
          <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
            {issue.safety.map((line) => (
              <li key={line} className="flex items-start gap-2">
                <CheckIcon
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
                <span className="text-[13px] leading-5 text-ink-2">{line}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="flex flex-col gap-2 rounded-ctl border border-line bg-n-25 px-4 py-3">
          <div className="flex items-center gap-2">
            <ArrowPathIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              Re-test plan
            </h3>
          </div>
          <ol className="m-0 flex list-decimal flex-col gap-1.5 pl-4">
            {issue.retest.map((line) => (
              <li key={line} className="text-[13px] leading-5 text-ink-2">
                {line}
              </li>
            ))}
          </ol>
        </section>
      </div>

      {!isResolved && !isAccepted && (
     <section className="flex flex-col gap-3 border-t border-line px-5 py-4 lg:flex-row lg:items-center lg:justify-between sm:px-6">
       <div className="flex min-w-0 items-start gap-3">
         <UserGroupIcon
           className="mt-0.5 h-5 w-5 shrink-0 text-ink-2"
           aria-hidden="true"
           {...ICON}
         />
         <div className="min-w-0">
           <p className="text-[14px] leading-6 font-semibold text-ink">
             Your decision
           </p>
           <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
             Approving applies the fix and re-runs every scenario. Nothing
             changes until you decide.
           </p>
         </div>
       </div>
       <div className="flex shrink-0 flex-col gap-2 lg:flex-row lg:items-center lg:flex-nowrap">
            <button
              type="button"
              onClick={onAccept}
              className="btn btn--ghost"
            >
              Accept and continue
            </button>
            <button
              type="button"
              onClick={onRequestDifferent}
              className="btn btn--secondary"
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Ask for a different fix
            </button>
            <button
              type="button"
              onClick={onApproveFix}
              className="btn btn--approve"
            >
              <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Approve fix and re-test
            </button>
          </div>
        </section>
      )}

      {isAccepted && state.issue?.acceptReason && (
        <p className="border-t border-line px-5 py-3 text-[13px] leading-5 text-ink-2 sm:px-6">
          <span className="eyebrow mr-2">Your reason</span>
          {state.issue.acceptReason}
        </p>
      )}
    </article>
  );
}

/** One scenario's evidence: the plan, the cases, and what the development environment saw. */
export function EvidenceDrawer({ scenario, failed, onClose }) {
  const cases = casesFor(scenario);

  return (
    <Drawer
      title={`${scenario.id} · ${scenario.title}`}
      description={`${scenario.req} · 4 test cases · ${testingRun.versionLabel}`}
      width={640}
      onClose={onClose}
      footer={
        <button
          type="button"
          onClick={onClose}
          className="btn btn--secondary"
        >
          Close
        </button>
      }
    >
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="tag" data-tone="ai">
            {scenario.req}
          </span>
          <span className="tag">
            {scenario.type
              ? `${scenario.type[0].toUpperCase()}${scenario.type.slice(1)} path`
              : "Happy path"}
          </span>
          <StatusChip status={failed ? "failed" : "passed"} />
        </div>

        <section className="flex flex-col gap-2">
          <h3 className="eyebrow">Plan specification</h3>
          <dl className="m-0 flex flex-col gap-1.5">
            {[
              { label: "Given", value: scenario.given },
              { label: "When", value: scenario.when },
              { label: "Then", value: scenario.then },
              { label: "Data", value: scenario.data },
            ]
              .filter((row) => row.value)
              .map((row) => (
                <div
                  key={row.label}
                  className="flex gap-3 rounded-ctl border border-line bg-n-25 px-3 py-2"
                >
                  <dt className="w-14 shrink-0 text-[12px] leading-5 font-semibold text-ink-3">
                    {row.label}
                  </dt>
                  <dd className="m-0 text-[13px] leading-5 text-ink">
                    {row.value}
                  </dd>
                </div>
              ))}
          </dl>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="eyebrow">
            Executed test cases from approved plan ({cases.length})
          </h3>
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {cases.map((testCase) => (
              <li
                key={testCase.id}
                className="rounded-ctl border border-line px-3 py-2.5"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tag" data-tone={CASE_TONE[testCase.type]}>
                    {testCase.label}
                  </span>
                  <code className="font-mono text-[10px] leading-4 text-ink-3">
                    {testCase.id}
                  </code>
                  <strong className="min-w-0 flex-[1_1_9rem] text-[13px] leading-5 font-semibold text-ink">
                    {testCase.title}
                  </strong>
                </div>
                <ol className="m-2 flex list-decimal flex-col gap-0.5 pl-4">
                  {testCase.steps.map((step, index) => (
                    <li
                      key={`${testCase.id}-step-${index}`}
                      className="text-[13px] leading-5 text-ink-2"
                    >
                      {step}
                    </li>
                  ))}
                </ol>
                <p className="m-0 text-[13px] leading-5 text-ink-2">
                  <span className="eyebrow mr-2">Expected</span>
                  {testCase.expected}
                </p>
              </li>
            ))}
          </ul>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="eyebrow">Development verification</h3>
          <dl className="m-0 flex flex-col gap-1.5">
            {[
              { label: "Expected", value: scenario.then },
              {
                label: "Observed",
                value: observedOf(scenario, failed),
              },
              { label: "Count", value: counterOf(scenario, failed) },
            ].map((row) => (
              <div
                key={row.label}
                className="flex gap-3 rounded-ctl border border-line bg-n-25 px-3 py-2"
              >
                <dt className="w-14 shrink-0 text-[12px] leading-5 font-semibold text-ink-3">
                  {row.label}
                </dt>
                <dd className="m-0 text-[13px] leading-5 text-ink">
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="eyebrow">Synthetic leads verified</h3>
          <ul className="m-0 flex list-none flex-col gap-1 p-0">
            {testingRun.sampleLeads.map((lead) => (
              <li
                key={lead.id}
                className="flex items-center justify-between gap-3 rounded-ctl border border-line bg-n-25 px-3 py-2"
              >
                <code className="font-mono text-[12px] text-ink-2">
                  {lead.id}
                </code>
                <span className="min-w-0 flex-1 truncate text-[13px] text-ink">
                  {lead.name}
                </span>
                <span className="tag" data-tone="success">
                  <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
                  As expected
                </span>
              </li>
            ))}
          </ul>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="eyebrow">Development execution log</h3>
          <div className="overflow-x-auto rounded-ctl bg-[#0d1526] px-3 py-2.5">
            <code className="block font-mono text-[12px] leading-5 whitespace-pre text-[#d7e0ee]">
              {[
                `09:12:04  run 1  ${scenario.id}  start  leads=${testingRun.leads}  candidate=${candidate.version}  commit=${candidate.commit}`,
                `09:12:05  ${scenario.id}  plan_scenario=${scenario.title}`,
                `09:12:06  ${scenario.id}  test_cases=${CASES_PER_SCENARIO} (${testCasesScreen.caseTypes.map((type) => type.label).join(", ")})`,
                `09:12:09  ${scenario.id}  rule=${scenario.req}  version=1  ${counterOf(
                  scenario,
                  failed,
                )}`,
                `09:12:12  ${scenario.id}  result=${failed ? "FAILED" : "PASSED"}`,
              ].join("\n")}
            </code>
          </div>
        </section>
      </div>
    </Drawer>
  );
}

export default function Testing({
  system,
  onRequestChanges,
  onContinueTesting,
}) {
  const location = useLocation();
  const { on: devMode } = useDevMode();
  const state = testingProgress.use(system.id);
  const [acceptOpen, setAcceptOpen] = useState(false);
  const [acceptReason, setAcceptReason] = useState("");
  const [evidenceScenario, setEvidenceScenario] = useState(null);

  /* In dev mode every stage is open, so visiting this view starts the run the
     same way Requirements does — no "start" step to click through first. */
  const asked =
    (location.state?.startTesting === true || state.started || devMode) &&
    !state.done;

  useEffect(() => {
    if (!asked || state.stopped) return undefined;

    if (!state.started) {
      testingProgress.write(system.id, (current) => ({
        ...current,
        started: true,
      }));
      return undefined;
    }

    const timer = setInterval(() => {
      let finished = false;

      testingProgress.write(system.id, (current) => {
        const next = Math.min(current.step + 1, runSteps.length);
        finished = next >= runSteps.length;

        return {
          ...current,
          step: next,
          done: finished,
          issue:
            finished && !current.issue
              ? { status: "open", openedAt: Date.now() }
              : current.issue,
        };
      });

      if (finished) clearInterval(timer);
    }, RUN_TICK);

    return () => clearInterval(timer);
  }, [asked, state.stopped, state.started, system.id]);

  const fixed = issueFixed(state);
  const fixAsked = state.issue?.status === "fixing" && state.fixRunning;

  useEffect(() => {
    if (!fixAsked) return undefined;

    const timer = setInterval(() => {
      let finished = false;

      testingProgress.write(system.id, (current) => {
        const next = Math.min(current.fixStep + 1, testingRun.fixSteps.length);
        finished = next >= testingRun.fixSteps.length;

        return {
          ...current,
          fixStep: next,
          fixRunning: !finished,
          issue: finished
            ? { ...current.issue, status: "resolved", retestedAt: Date.now() }
            : current.issue,
        };
      });

      if (finished) clearInterval(timer);
    }, FIX_TICK);

    return () => clearInterval(timer);
  }, [fixAsked, system.id]);

  const stop = useCallback(
    () =>
      testingProgress.write(system.id, (current) => ({
        ...current,
        stopped: true,
      })),
    [system.id],
  );

  const startRun = useCallback(
    (resetIssue = false) =>
      testingProgress.write(system.id, (current) => ({
        ...current,
        started: true,
        step: 0,
        done: false,
        stopped: false,
        fixStep: 0,
        fixRunning: false,
        issue: resetIssue ? null : current.issue,
      })),
    [system.id],
  );

  const approveFix = useCallback(
    () =>
      testingProgress.write(system.id, (current) => ({
        ...current,
        fixStep: 0,
        fixRunning: true,
        issue: {
          ...current.issue,
          status: "fixing",
          approvedAt: Date.now(),
        },
      })),
    [system.id],
  );

  const acceptIssue = () => {
    const reason = acceptReason.trim();
    if (!reason) return;

    testingProgress.write(system.id, (current) => ({
      ...current,
      issue: {
        ...current.issue,
        status: "accepted",
        acceptReason: reason,
        acceptedAt: Date.now(),
      },
    }));
    setAcceptOpen(false);
    setAcceptReason("");
  };

  const failedCount =
    state.done && !fixed && state.issue?.status !== "accepted" ? 1 : 0;
  const passedCount = TOTAL_SCENARIOS - failedCount;
  const passedCases = TOTAL_CASES - failedCount;
  /* The ring says how much of the work passed, not how far the run got: the run
     is always finished by the time this screen shows. */
  const passRate = Math.round((passedCount / TOTAL_SCENARIOS) * 100);

  /* The run is over and the decision on the failed case is made: this is the
     way into the test report. */
  const evidenceReady = state.done && fixed;

  const scenarioStatus = (scenario) =>
    statusFor(scenario, state.step, state.done, fixed);

  if (state.stopped) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <article className="card px-5 py-6 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 rounded-full bg-ai-500"
            />
            AIAE Test · Development validation — not SIT, QA or UAT
          </p>
          <p className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            Testing was cancelled
          </p>
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            Nothing from that run was recorded. Start again when you are ready.
          </p>
          <button
            type="button"
            onClick={() => startRun(true)}
            className="btn btn--primary mt-4"
          >
            <ArrowPathIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            Run the tests again
          </button>
        </article>
      </div>
    );
  }

  if (state.done && state.issue?.status === "fixing") {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <Loader
          title="Applying the fix and re-testing"
          subtitle={`Testing agent is patching ${
            testingRun.issue.file
          } and re-running all ${TOTAL_SCENARIOS} scenarios on ${
            testingRun.leads
          } ${testingRun.datasetLabel}.`}
          lines={testingRun.fixSteps.map((step) => ({
            id: step.id,
            label: FIX_STEP_LABELS[step.id] ?? step.label,
          }))}
          current={state.fixStep}
          onStop={() => {}}
          agent={{
            title: "Automated fix & re-test agent",
            icon: SparklesIcon,
            desc: "Patching the code, validating the targeted cases on the affected leads, then re-executing every scenario",
          }}
        />
      </div>
    );
  }

  if (asked && !state.done) {
    const current = runSteps[Math.min(state.step, runSteps.length - 1)];

    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <Loader
          title="Testing in the development environment"
          subtitle={`${state.step} of ${TOTAL_SCENARIOS} scenarios verified · ${
            current?.label ?? "Running tests"
          }`}
          lines={runSteps.map((step) => ({ id: step.id, label: step.label }))}
          current={state.step}
          onStop={stop}
          agent={{
            title: "Testing & verification agent",
            icon: BeakerIcon,
            desc: `Running ${TOTAL_SCENARIOS} test scenarios (${TOTAL_CASES} cases) on ${testingRun.leads} ${testingRun.datasetLabel} in the development environment · nothing is sent`,
          }}
        />
      </div>
    );
  }

  if (!state.done) {
    return (
      <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
        <article className="card overflow-hidden px-0 py-0">
          <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 rounded-full bg-ai-500"
                />
                AIAE Test · Development validation — not SIT, QA or UAT
              </p>

              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <span className="tag">
                  <CircleStackIcon
                    className="h-3 w-3"
                    aria-hidden="true"
                    {...ICON}
                  />
                  {testingRun.leads} {testingRun.datasetLabel} · no customer
                  data · nothing sent
                </span>
              </div>

              <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
                Ready to test {testingRun.versionLabel.split(" · ")[0]}
              </h2>
              <p className="mt-1.5 max-w-[640px] text-[13px] leading-5 text-ink-2">
                AIAE runs all {TOTAL_SCENARIOS} test scenarios ({TOTAL_CASES}{" "}
                test cases from the locked POC Test Specification) from the
                approved plan on {testingRun.leads}{" "}
                {testingRun.datasetLabel} in the development environment. Each
                scenario records the evidence behind its result.
              </p>
            </div>

            <div className="flex shrink-0 flex-col gap-2 lg:items-end">
              <dl className="grid grid-cols-3 gap-2 lg:flex">
                <Stat label="Scenarios" value={TOTAL_SCENARIOS} />
                <Stat label="Cases" value={TOTAL_CASES} />
                <Stat label="Status" value="Ready" tone="approved" />
              </dl>
              <button
                type="button"
                onClick={() => startRun(true)}
                className="btn btn--primary btn--sm"
              >
                <PlayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Start testing
              </button>
            </div>
          </header>

          <ul className="m-0 flex list-none flex-col px-5 py-4 sm:px-6">
            {[
              `${testingRun.leads} ${testingRun.datasetLabel} loaded in the development environment`,
              "Email, SMS and WhatsApp simulated — nothing is sent",
              "Per-channel consent, contact window and follow-up caps checked",
            ].map((line) => (
              <li
                key={line}
                className="flex items-start gap-2 py-1 text-[13px] leading-5 text-ink-2"
              >
                <ShieldCheckIcon
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600"
                  aria-hidden="true"
                  {...ICON}
                />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </article>

        <article className="card overflow-hidden px-0 py-0">
          <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-4 sm:px-6">
            <h2 className="text-[15px] leading-5 font-semibold text-ink">
              Scenarios to run
            </h2>
            <p className="text-[13px] leading-5 text-ink-3">
              {TOTAL_SCENARIOS} scenarios · {TOTAL_CASES} test cases ·{" "}
              {requirements.length} requirements
            </p>
          </header>

          <ul className="m-0 flex list-none flex-col p-0">
            {testScenarios.scenarios.map((scenario) => (
              <li key={scenario.id}>
                <ScenarioRow
                  scenario={scenario}
                  status="queued"
                  onOpenEvidence={() => {}}
                />
              </li>
            ))}
          </ul>
        </article>
      </div>
    );
  }

  /* Result summary replaces the repeated banner, progress ring and KPI groups. */
  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-4 px-5 py-5 sm:px-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="eyebrow text-ai-700">AIAE Test · Development validation — not SIT, QA or UAT</p>
              <h2 className="mt-2 text-[22px] leading-7 font-semibold text-ink">Test execution results</h2>
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                Run 1 · {testingRun.leads} {testingRun.datasetLabel} · No customer data · Nothing sent
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="tag" data-tone={evidenceReady ? "success" : "warning"}>
                {state.issue?.status === "accepted" ? "Issue accepted" : evidenceReady ? "Testing complete" : `${failedCount} needs decision`}
              </span>
              <button type="button" onClick={() => startRun(true)} className="btn btn--secondary btn--sm">
                <ArrowPathIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> Re-run tests
              </button>
            </div>
          </div>
          <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              {label:"Scenarios passed", value:`${passedCount}/${TOTAL_SCENARIOS}`},
              {label:"Cases passed", value:`${passedCases}/${TOTAL_CASES}`},
              {label:"Pass rate", value:`${passRate}%`},
              {label:"Consent breaches", value:"0"},
            ].map((stat) => (
              <div key={stat.label} className="rounded-ctl border border-line bg-n-25 px-3 py-2.5">
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="mt-1 text-[18px] font-semibold tabular-nums text-ink">{stat.value}</dd>
              </div>
            ))}
          </dl>
          <div className="h-1.5 overflow-hidden rounded-full bg-n-100" role="progressbar" aria-label="Scenarios passed" aria-valuenow={passedCount} aria-valuemin={0} aria-valuemax={TOTAL_SCENARIOS}>
            <div className="h-full rounded-full bg-success-600" style={{width:`${(passedCount / TOTAL_SCENARIOS) * 100}%`}} />
          </div>
          {evidenceReady ? (
            <p className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
              <CheckCircleIcon className="h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              {state.issue?.status === "accepted"
                ? `${testingRun.issue.id} was accepted without a fix; the reason remains in the test report.`
                : `All ${TOTAL_SCENARIOS} scenarios are verified after the approved re-test.`}
            </p>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
              <p className="flex items-start gap-2 text-[13px] font-medium leading-5 text-ink">
                <FlagIcon className="h-4 w-4 shrink-0 text-warning-700" aria-hidden="true" {...ICON} />
                {testingRun.issue.id} · {testingRun.issue.title} — requires a decision
              </p>
              <a href="#test-issue-review" className="link-btn text-[13px] font-semibold">Review issue <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} /></a>
            </div>
          )}
        </header>
      </article>

      {!evidenceReady && (
        <div id="test-issue-review" className="scroll-mt-24">
          <IssuePanel
            state={state}
            onApproveFix={approveFix}
            onAccept={() => setAcceptOpen(true)}
            onRequestDifferent={onRequestChanges}
          />
        </div>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-4 sm:px-6">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Scenarios from the approved plan
          </h2>
          <p className="text-[13px] leading-5 text-ink-3">
            {TOTAL_SCENARIOS} scenarios · {TOTAL_CASES} test cases · latest run
          </p>
        </header>

        <ScenarioGroups scenarioStatus={scenarioStatus} onOpenEvidence={setEvidenceScenario} />
      </article>

      <section className="card overflow-hidden px-0 py-0">
        <div className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between sm:px-6">
          <div className="flex min-w-0 items-start gap-3">
            <span
              aria-hidden="true"
              className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-success-200 text-[12px] leading-none font-semibold text-success-700 tabular-nums"
            >
              3/3
            </span>
            <div className="min-w-0">
              <p className="text-[14px] leading-6 font-semibold text-ink">
                {evidenceReady
                  ? `Task tests recorded · ${testingRun.versionLabel}`
                  : "All safety checks passed"}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                {evidenceReady
                  ? "Every approved scenario is recorded. Next, check the whole candidate together."
                  : "Resolve the failed case before continuing to final system testing."}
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
              Discuss results
            </button>
            <button
              type="button"
              onClick={() => onContinueTesting?.()}
              disabled={!evidenceReady}
              aria-disabled={!evidenceReady}
              title={
                evidenceReady
                  ? undefined
                  : "Resolve the failed case before continuing"
              }
              className="btn btn--primary"
            >
              Continue to final system testing
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        </div>
      </section>

      {acceptOpen && (
        <Dialog
          title="Accept without a fix?"
          description="The failed scenario stays failed and the test report shows your reason. Reviewers see it before final validation."
          onClose={() => {
            setAcceptOpen(false);
            setAcceptReason("");
          }}
          footer={
            <>
              <button
                type="button"
                onClick={() => {
                  setAcceptOpen(false);
                  setAcceptReason("");
                }}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={acceptIssue}
                disabled={!acceptReason.trim()}
                className="btn btn--primary"
              >
                Accept and continue
              </button>
            </>
          }
        >
          <label className="flex flex-col gap-1.5">
            <span className="text-[13px] leading-5 font-medium text-ink">
              Reason (required)
            </span>
            <textarea
              rows={3}
              value={acceptReason}
              onChange={(event) => setAcceptReason(event.target.value)}
              placeholder="Why it is safe to continue"
              className="w-full rounded-ctl border border-line bg-surface px-3 py-2 text-[13px] leading-5 text-ink outline-none focus:border-blue-600"
            />
          </label>
        </Dialog>
      )}

      {evidenceScenario && (
        <EvidenceDrawer
          scenario={evidenceScenario}
          failed={
            evidenceScenario.id === failingScenarioId && !issueFixed(state)
          }
          onClose={() => setEvidenceScenario(null)}
        />
      )}
    </div>
  );
}
