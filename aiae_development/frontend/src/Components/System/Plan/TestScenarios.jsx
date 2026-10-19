import { useState } from "react";
import { ChevronDownIcon, ChevronRightIcon } from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import {
  CaseRun,
  PlanApprovedBanner,
  PlanGateBar,
  PlanRun,
  useCaseRun,
  usePlanRun,
} from "./BuildPlan";
import { requirements, testScenarios } from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };

const CASE_TONE = {
  positive: "success",
  negative: "danger",
  boundary: "info",
  edge: "warning",
};

const forRequirement = (code) =>
  testScenarios.scenarios.filter((scenario) => scenario.req === code);

/**
 * Four cases for every scenario: what should happen, what must be blocked, the
 * exact rule limit, and an unusual but valid variation. The first three come
 * straight from the scenario; each case says how it differs from it.
 */
const casesFor = (scenario) => [
  {
    id: `TC-${scenario.id}-P`,
    type: "positive",
    title: "Expected path",
    steps: [scenario.given, scenario.when],
    expected: scenario.then,
  },
  {
    id: `TC-${scenario.id}-N`,
    type: "negative",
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
    title: "Unusual valid input",
    steps: ["Use an unusual but valid variation of the scenario input.", scenario.when],
    expected:
      "The variation is handled safely without losing data or bypassing the approved rule.",
  },
];

/** One scenario, with its four cases under it. */
function ScenarioGroup({ scenario, open }) {
  return (
    <details
      className="group/scenario overflow-hidden rounded-ctl border border-line bg-surface"
      open={open}
    >
      <summary className="flex cursor-pointer list-none items-center gap-2 px-4 py-3 group-open/scenario:bg-n-25 [&::-webkit-details-marker]:hidden">
        <span className="font-mono text-[12px] leading-5 font-semibold text-blue-700">
          {scenario.id}
        </span>
        <strong className="min-w-0 flex-1 text-[14px] leading-5 font-semibold text-ink">
          {scenario.title}
        </strong>
        <span className="flex shrink-0 items-center gap-1 text-[12px] text-ink-2">
          4 cases
          <ChevronDownIcon
            className="h-3.5 w-3.5 transition-transform duration-150 group-open/scenario:rotate-180"
            aria-hidden="true"
            {...ICON}
          />
        </span>
      </summary>

      <ul className="m-0 flex list-none flex-col px-4">
        {casesFor(scenario).map((testCase, index) => (
          <li
            key={testCase.id}
            className="border-t border-line"
          >
            <details
              className="group/case"
              open={open && index === 0}
            >
              <summary className="flex cursor-pointer list-none items-center gap-2 py-3 [&::-webkit-details-marker]:hidden">
                <span className="tag shrink-0" data-tone={CASE_TONE[testCase.type]}>
                  {testCase.type[0].toUpperCase() + testCase.type.slice(1)}
                </span>
                <code className="shrink-0 rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 whitespace-nowrap text-ink-2">
                  {testCase.id}
                </code>
                <strong className="min-w-0 flex-1 text-[13px] leading-5 font-semibold text-ink">
                  {testCase.title}
                </strong>
                <ChevronDownIcon
                  className="h-3.5 w-3.5 shrink-0 text-ink-3 transition-transform duration-150 group-open/case:rotate-180"
                  aria-hidden="true"
                  {...ICON}
                />
              </summary>

              <div className="flex flex-col gap-2 pb-3">
                <div className="flex flex-col gap-1 rounded-ctl border border-line bg-n-25 px-3 py-2.5">
                  <h5 className="eyebrow">Steps to follow</h5>
                  <ol className="m-0 flex list-decimal flex-col gap-1 pl-4">
                    {testCase.steps.map((step, stepIndex) => (
                      <li
                        key={`${testCase.id}-step-${stepIndex}`}
                        className="text-[13px] leading-5 text-ink"
                      >
                        {step}
                      </li>
                    ))}
                  </ol>
                </div>

                <div className="flex flex-col gap-1 rounded-ctl border border-success-200 bg-success-50 px-3 py-2.5">
                  <h5 className="eyebrow">Expected result</h5>
                  <p className="text-[13px] leading-5 text-ink">
                    {testCase.expected}
                  </p>
                </div>
              </div>
            </details>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function TestScenarios({
  system,
  approved,
  onRequestChanges,
  onApprove,
  onReopen,
  onStartBuild,
}) {
  const { running, steps, stop } = usePlanRun(system.id);
  const {
    running: runningCases,
    step: caseStep,
    stop: stopCases,
  } = useCaseRun(system.id);
  const [openReq, setOpenReq] = useState(null);

  if (running) return <PlanRun steps={steps} onStop={stop} />;
  if (runningCases) return <CaseRun step={caseStep} onStop={stopCases} />;

  const open = requirements.find((requirement) => requirement.id === openReq);
  const openScenarios = open ? forRequirement(open.code) : [];

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      {approved && (
        <PlanApprovedBanner approved={approved} onStartBuild={onStartBuild} />
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Test scenarios
              <span className="tag" data-tone="ai">
                AI Draft
              </span>
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Multiple scenarios for each approved requirement, with Positive,
              Negative, Boundary, and Edge cases in every scenario.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2">
            {[
              { label: "Requirements", value: requirements.length },
              { label: "Scenarios", value: testScenarios.scenarios.length },
              { label: "Cases", value: testScenarios.scenarios.length * 4 },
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
        </header>

        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-5 py-3 sm:px-6">
          <h3 className="text-[14px] leading-5 font-semibold text-ink">
            Scenarios by requirement
          </h3>
          <p className="text-[13px] leading-5 text-ink-3">
            Open a requirement to read its scenarios.
          </p>
        </div>

        <ul className="m-0 grid list-none gap-3 px-5 py-5 sm:px-6 lg:grid-cols-2">
          {requirements.map((requirement) => {
            const scenarios = forRequirement(requirement.code);

            return (
              <li key={requirement.id} className="flex">
                <button
                  type="button"
                  onClick={() => setOpenReq(requirement.id)}
                  className="card card--flush flex min-w-0 flex-1 cursor-pointer flex-col gap-2 px-4 py-4 text-left transition-colors duration-150 hover:accent-hairline"
                >
                  <span className="flex items-center justify-between gap-3">
                    <span className="rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 text-ink-2">
                      {requirement.code}
                    </span>
                    <ChevronRightIcon
                      className="h-4 w-4 shrink-0 text-ink-3"
                      aria-hidden="true"
                      {...ICON}
                    />
                  </span>

                  <strong className="text-[15px] leading-5 font-semibold text-ink">
                    {requirement.title}
                  </strong>

                  <span className="text-[13px] leading-5 text-ink-2">
                    {scenarios.length} scenarios · {scenarios.length * 4} cases
                  </span>

                  <span className="flex flex-wrap gap-1 pt-1">
                    {testScenarios.caseTypes.map((type) => (
                      <span
                        key={type.id}
                        className="tag"
                        data-tone={CASE_TONE[type.id]}
                      >
                        {type.label}
                      </span>
                    ))}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>

        <PlanGateBar
          approved={approved}
          onApprove={onApprove}
          onRequestChanges={onRequestChanges}
          onReopen={onReopen}
        />
      </article>

      {open && (
        <Drawer
          title={`${open.code} · ${open.title}`}
          description={`${openScenarios.length} test scenarios. Each scenario has Positive, Negative, Boundary, and Edge cases.`}
          width={680}
          onClose={() => setOpenReq(null)}
          footer={
            <button
              type="button"
              onClick={() => setOpenReq(null)}
              className="btn btn--primary"
            >
              Close
            </button>
          }
        >
          <div className="flex flex-col gap-3">
            {openScenarios.map((scenario, index) => (
              <ScenarioGroup
                key={scenario.id}
                scenario={scenario}
                open={index === 0}
              />
            ))}
          </div>
        </Drawer>
      )}
    </div>
  );
}