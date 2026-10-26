/* eslint-disable react-refresh/only-export-components --
   The test run is one screen: the store the lifecycle rail reads lives here
   beside the view that writes it. */
import { useCallback, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useDevMode } from "../../../hooks/useDevMode";
import {
  ArrowPathIcon,
  BeakerIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ChevronDownIcon,
  ChevronRightIcon,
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
import ProgressRing from "../../../util/ProgressRing";
import { createSessionStore } from "../../../util/sessionStore";
import {
  requirements,
  testScenarios,
  testingRun,
} from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };
const RUN_TICK = 760;
const FIX_TICK = 820;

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
  approved: false,
  approvedAt: null,
}));

/** How much of the Test stage is done, as a share of the whole stage. */
export const testStagePercent = (systemId) => {
  const state = testingProgress.read(systemId);
  if (state.approved) return 100;

  return state.done ? 50 : 0;
};

const TOTAL_SCENARIOS = testScenarios.scenarios.length;
const TOTAL_CASES = TOTAL_SCENARIOS * 4;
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
        count * 4
      } test cases`,
    };
  }),
  testingRun.recordStep,
];

/**
 * Four cases for every scenario: what should happen, what must be blocked, the
 * exact rule limit, and an unusual but valid variation.
 */
const casesFor = (scenario) => [
  {
    id: `TC-${scenario.id}-P`,
    type: "positive",
    label: "Positive",
    title: "Expected path",
    steps: [scenario.given, scenario.when],
    expected: scenario.then,
  },
  {
    id: `TC-${scenario.id}-N`,
    type: "negative",
    label: "Negative",
    title: "Invalid input",
    steps: [
      "Change a required scenario input so it is missing or invalid.",
      scenario.when,
    ],
    expected:
      "The invalid action is blocked safely and the reason is recorded.",
  },
  {
    id: `TC-${scenario.id}-B`,
    type: "boundary",
    label: "Boundary",
    title: "Exact rule limit",
    steps: [
      "Set the relevant time, score, count, or field value exactly at its approved limit.",
      scenario.when,
    ],
    expected:
      "The exact limit is handled correctly without an off-by-one error.",
  },
  {
    id: `TC-${scenario.id}-E`,
    type: "edge",
    label: "Edge",
    title: "Unusual valid input",
    steps: [
      "Use an unusual but valid variation of the scenario input.",
      scenario.when,
    ],
    expected:
      "The variation is handled safely without losing data or bypassing the approved rule.",
  },
];

const CASE_TONE = {
  positive: "success",
  negative: "danger",
  boundary: "info",
  edge: "warning",
};

/** What the sandbox saw for a scenario, in the state it is in now. */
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

/** How one of the four cases ended, given how its scenario ended. */
const caseStatusFor = (testCase, scenarioStatus) => {
  if (scenarioStatus === "passed") return "passed";
  if (scenarioStatus === "failed") {
    return testCase.type === "positive" ? "failed" : "passed";
  }

  return scenarioStatus === "running" ? "running" : "queued";
};

const caseSummary = (scenarioStatus) => {
  if (scenarioStatus === "running") return "Running 4 cases…";
  if (scenarioStatus === "queued") return "4 cases ready";
  if (scenarioStatus === "failed") return "3 passed · 1 failed";

  return "4 of 4 passed";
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

/** One scenario: its status, its four cases, and what the sandbox saw. */
function ScenarioRow({ scenario, status, onOpenEvidence }) {
  const failed = status === "failed";
  const cases = casesFor(scenario);

  return (
    <details
      className="group/scenario border-t border-line"
      open={status === "failed"}
    >
      <summary className="flex cursor-pointer list-none items-center gap-3 px-5 py-3.5 transition-colors duration-150 group-open/scenario:bg-n-25 sm:px-6 [&::-webkit-details-marker]:hidden">
        {/* The chips differ in width, so each sits in a column of one fixed width
            and every title starts at the same place however far a run has got. */}
        <span className="flex w-[104px] shrink-0 sm:w-[124px]">
          <StatusChip status={status} />
        </span>

        <span className="hidden w-[168px] shrink-0 sm:block">
          <span className="block font-mono text-[12px] leading-5 text-blue-700">
            {scenario.id}
          </span>
          <span className="block truncate text-[12px] leading-4 text-ink-3">
            {scenario.req}
          </span>
        </span>

        <span className="min-w-0 flex-1">
          <strong className="block text-[14px] leading-5 font-semibold text-ink">
            {scenario.title}
          </strong>
          <span className="mt-0.5 block text-[13px] leading-5 text-ink-2">
            {scenario.type
              ? `${scenario.type[0].toUpperCase()}${scenario.type.slice(1)} path`
              : "Happy path"}
            <span className="text-ink-3 sm:hidden"> · {scenario.id}</span>
          </span>
        </span>

        <span className="hidden shrink-0 flex-col items-end gap-1 lg:flex">
          <span className="flex gap-1">
            {cases.map((testCase) => (
              <span
                key={testCase.id}
                className="tag"
                data-tone={
                  caseStatusFor(testCase, status) === "passed"
                    ? "success"
                    : caseStatusFor(testCase, status) === "failed"
                      ? "danger"
                      : caseStatusFor(testCase, status) === "running"
                        ? "ai"
                        : undefined
                }
                title={`${testCase.id}: ${testCase.label} · ${caseStatusFor(
                  testCase,
                  status,
                )}`}
              >
                {testCase.label}
              </span>
            ))}
          </span>
          <span className="text-[12px] leading-4 text-ink-3">
            {caseSummary(status)}
          </span>
        </span>

        <ChevronDownIcon
          className="h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open/scenario:rotate-180"
          aria-hidden="true"
          {...ICON}
        />
      </summary>

      <div className="flex flex-col gap-3 px-5 pt-1 pb-4 sm:px-6">
        <p className="text-[13px] leading-5 text-ink-2">
          <span className="eyebrow mr-2">Question</span>
          Does &ldquo;{scenario.then}&rdquo; hold for {scenario.given} when{" "}
          {scenario.when}?
        </p>

        <ul className="m-0 flex list-none flex-col gap-2 p-0">
          {cases.map((testCase) => {
            const caseStatus = caseStatusFor(testCase, status);
            const caseFailed = caseStatus === "failed";

            return (
              <li
                key={testCase.id}
                className="rounded-ctl border border-line bg-n-25 px-3 py-2.5"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="tag" data-tone={CASE_TONE[testCase.type]}>
                    {testCase.label}
                  </span>
                  <code className="rounded-xs border border-line bg-surface px-1.5 py-0.5 font-mono text-[10px] leading-4 whitespace-nowrap text-ink-2">
                    {testCase.id}
                  </code>
                  <strong className="min-w-0 flex-[1_1_9rem] text-[13px] leading-5 font-semibold text-ink">
                    {testCase.title}
                  </strong>
                  <StatusChip status={caseStatus} />
                </div>

                <div className="mt-2 grid gap-2 lg:grid-cols-2">
                  <div className="flex flex-col gap-1">
                    <h4 className="eyebrow">Steps to follow</h4>
                    <ol className="m-0 flex list-decimal flex-col gap-0.5 pl-4">
                      {testCase.steps.map((step, index) => (
                        <li
                          key={`${testCase.id}-step-${index}`}
                          className="text-[13px] leading-5 text-ink-2"
                        >
                          {step}
                        </li>
                      ))}
                    </ol>
                  </div>

                  <div className="flex flex-col gap-1">
                    <h4 className="eyebrow">Expected result</h4>
                    <p className="m-0 text-[13px] leading-5 text-ink-2">
                      {testCase.expected}
                    </p>
                  </div>
                </div>

                {(status === "passed" || status === "failed") && (
                  <div
                    className={`mt-2 flex flex-col gap-1 rounded-ctl border px-3 py-2 ${
                      caseFailed
                        ? "border-danger-200 bg-danger-50"
                        : "border-success-200 bg-success-50"
                    }`}
                  >
                    <h4 className="eyebrow">Actual result</h4>
                    <p className="m-0 text-[13px] leading-5 text-ink">
                      {caseFailed
                        ? observedOf(scenario, true)
                        : testCase.type === "positive"
                          ? observedOf(scenario, false)
                          : `${testCase.expected} Verified in the sandbox.`}
                    </p>
                  </div>
                )}
              </li>
            );
          })}
        </ul>

        {(status === "passed" || status === "failed") && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="m-0 text-[12px] leading-5 text-ink-3">
              {counterOf(scenario, failed)}
            </p>
            <button
              type="button"
              onClick={() => onOpenEvidence(scenario)}
              className="btn btn--ghost btn--sm"
            >
              <EyeIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
              View evidence
            </button>
          </div>
        )}
      </div>
    </details>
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
                  ? "Accepted without code changes. Your reason is logged for the evidence report."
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
        <section className="flex flex-col gap-1 rounded-ctl border border-warning-200 bg-warning-50 px-4 py-3">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">
            What happened
          </h3>
          <p className="m-0 text-[13px] leading-5 text-ink-2">{issue.happened}</p>
        </section>

        <section className="flex flex-col gap-2 rounded-ctl border border-ai-200 bg-ai-50 px-4 py-3">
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

/** One scenario's evidence: the plan, the cases, and what the sandbox saw. */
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
          <h3 className="eyebrow">Sandbox verification</h3>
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
          <h3 className="eyebrow">Sample leads verified</h3>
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
          <h3 className="eyebrow">Sandbox execution log</h3>
          <div className="overflow-x-auto rounded-ctl bg-[#0d1526] px-3 py-2.5">
            <code className="block font-mono text-[12px] leading-5 whitespace-pre text-[#d7e0ee]">
              {[
                `09:12:04  run 1  ${scenario.id}  start  leads=${testingRun.leads}`,
                `09:12:05  ${scenario.id}  plan_scenario=${scenario.title}`,
                `09:12:06  ${scenario.id}  test_cases=4 (Positive, Negative, Boundary, Edge)`,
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
  onApproveTesting,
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
     way into the evidence report. */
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
            AIAE Test · Sandbox run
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
          lines={testingRun.fixSteps.map((step) => ({ id: step.id, label: step.label }))}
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
          title="Testing in the sandbox"
          subtitle={`${state.step} of ${TOTAL_SCENARIOS} scenarios verified · ${
            current?.label ?? "Running tests"
          }`}
          lines={runSteps.map((step) => ({ id: step.id, label: step.label }))}
          current={state.step}
          onStop={stop}
          agent={{
            title: "Testing & verification agent",
            icon: BeakerIcon,
            desc: `Running ${TOTAL_SCENARIOS} test scenarios (${TOTAL_CASES} cases) on ${testingRun.leads} ${testingRun.datasetLabel} in the sandbox · nothing is sent`,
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
                AIAE Test · Sandbox run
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
                test cases: Positive, Negative, Boundary and Edge) from the
                approved plan on {testingRun.leads}{" "}
                {testingRun.datasetLabel} in the isolated test sandbox. Each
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
              `${testingRun.leads} ${testingRun.datasetLabel} loaded in the sandbox`,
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

  /* The run is over: the results, the one failure, and the decision. */
  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {evidenceReady ? (
        <div className="banner flex flex-wrap items-center gap-3" data-tone="success">
          <CheckCircleIcon
            className="h-5 w-5 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Testing finished: all {TOTAL_SCENARIOS} scenarios passed (
              {TOTAL_CASES} of {TOTAL_CASES} test cases)
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              {state.issue?.status === "accepted"
                ? `${testingRun.issue.id} was accepted without a fix; your reason is logged. `
                : state.issue?.status === "resolved"
                  ? `${testingRun.issue.id} was fixed and re-tested. `
                  : ""}
              All scenarios from the approved plan are verified in the sandbox.
            </p>
          </div>
        </div>
      ) : (
        <div className="banner flex flex-wrap items-center gap-3" data-tone="warning">
          <FlagIcon
            className="h-5 w-5 shrink-0 text-warning-700"
            aria-hidden="true"
            {...ICON}
          />
          <div className="min-w-0 flex-[1_1_16rem]">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Testing finished: {passedCount} of {TOTAL_SCENARIOS} scenarios
              passed ({passedCases} of {TOTAL_CASES} test cases)
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Run 1 · {testingRun.leads} {testingRun.datasetLabel} · one
              scenario needs your decision before the evidence report is
              created.
            </p>
          </div>
          <a href="#test-issue-review" className="btn btn--secondary btn--sm shrink-0">
            Review failed scenario
            <ChevronRightIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          </a>
        </div>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Test · Sandbox run
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {evidenceReady ? "Testing complete" : "1 scenario needs attention"}
            </h2>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {TOTAL_SCENARIOS} of {TOTAL_SCENARIOS} scenarios run ·{" "}
              {TOTAL_CASES} test cases verified
              {!evidenceReady && " · 1 failed case needs a decision"}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Scenarios" value={`${passedCount}/${TOTAL_SCENARIOS}`} />
            <Stat label="Cases" value={`${passedCases}/${TOTAL_CASES}`} />
            <Stat
              label="Status"
              value={evidenceReady ? "Passed" : "Needs decision"}
              tone={evidenceReady ? "approved" : true}
            />
          </dl>
        </header>

        <section className="px-5 py-5 sm:px-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
            <span className="relative grid shrink-0 place-items-center">
              <ProgressRing
                percent={passRate}
                size={64}
                thickness={5}
                tone="success"
                label={`${passedCount} of ${TOTAL_SCENARIOS} scenarios passed`}
              />
              <span
                aria-hidden="true"
                className="absolute text-[15px] leading-none font-semibold text-ink tabular-nums"
              >
                {passRate}
                <span className="text-[10px] font-medium text-ink-3">%</span>
              </span>
            </span>

            <div className="min-w-0 flex-1">
              <h3 className="text-[15px] leading-5 font-semibold text-ink">
                {evidenceReady ? "All scenarios verified" : "Decision on the failed case"}
              </h3>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                {passedCount} of {TOTAL_SCENARIOS} scenarios passed ·{" "}
                {testingRun.leads} sample leads tested · nothing sent · no
                customer data.
              </p>
            </div>

            <button
              type="button"
              onClick={() => startRun(true)}
              className="btn btn--secondary shrink-0"
            >
              <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Re-run tests
            </button>
          </div>

          <dl className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Scenarios passed", value: `${passedCount}/${TOTAL_SCENARIOS}` },
              { label: "Plan test cases", value: `${passedCases}/${TOTAL_CASES}` },
              { label: "Leads tested", value: String(testingRun.leads) },
              { label: "Consent breaches", value: "0" },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-2"
              >
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </section>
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

        <ul className="m-0 flex list-none flex-col p-0">
          {testScenarios.scenarios.map((scenario) => (
            <li key={scenario.id}>
              <ScenarioRow
                scenario={scenario}
                status={scenarioStatus(scenario)}
                onOpenEvidence={setEvidenceScenario}
              />
            </li>
          ))}
        </ul>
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
                  ? `Testing approved · ${testingRun.versionLabel}`
                  : "All safety checks passed"}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
                {evidenceReady
                  ? `Approving generates the evidence report for ${testingRun.versionLabel}.`
                  : `You're approving as Design Reviewer · ${testingRun.approver}`}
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
              onClick={() => {
                testingProgress.write(system.id, (current) => ({
                  ...current,
                  approved: true,
                  approvedAt: Date.now(),
                }));
                onApproveTesting?.();
              }}
              disabled={!evidenceReady}
              aria-disabled={!evidenceReady}
              title={
                evidenceReady
                  ? undefined
                  : "Resolve the failed case before approving"
              }
              className="btn btn--approve"
            >
              <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Approve &amp; View Evidence Report
            </button>
          </div>
        </div>
      </section>

      {acceptOpen && (
        <Dialog
          title="Accept without a fix?"
          description="The failed scenario stays failed and the evidence report shows your reason. Approvers see it before user testing."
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
