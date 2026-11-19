import { CASES_PER_SCENARIO, testScenarios } from "../../../data/mockData";

const SCENARIO_CASES = testScenarios.scenarios.length * CASES_PER_SCENARIO;

/**
 * The prototype's six final-check kinds, split by who actually owns them.
 *
 * AIAE's development validation can replay the approved scenarios, complete
 * journeys and recovery cases. Accessibility, security and live integrations
 * stay with MetLife's SIT/QA, so they are shown as planned but never counted as
 * AIAE evidence.
 */
export const FINAL_CHECK_KINDS = [
  {
    id: "regression",
    label: "Regression",
    detail: "Every approved scenario re-run across the whole candidate.",
    total: SCENARIO_CASES,
    owner: "AIAE",
    coverage: "Development validation",
  },
  {
    id: "journeys",
    label: "Complete journeys",
    detail: "Sign-up through scoring and advisor handoff on synthetic leads.",
    total: 6,
    owner: "AIAE",
    coverage: "Development validation",
  },
  {
    id: "recovery",
    label: "Recovery",
    detail: "Retry, outage and queue replay cases from the approved plan.",
    total: 8,
    owner: "AIAE",
    coverage: "Development validation",
  },
  {
    id: "integration",
    label: "Integrations and data contracts",
    detail: "Mapped fields and mock contracts only; live providers are MetLife SIT/QA.",
    total: 10,
    owner: "MetLife",
    coverage: "SIT / QA · not run",
  },
  {
    id: "accessibility",
    label: "Accessibility",
    detail: "Labels, keyboard use and contrast on the advisor and sales screens.",
    total: 12,
    owner: "MetLife",
    coverage: "SIT / QA · not run",
  },
  {
    id: "security",
    label: "Security",
    detail: "Access control and personal data handling in MetLife's own review.",
    total: 14,
    owner: "MetLife",
    coverage: "SIT / QA · not run",
  },
];

/** The final run only consolidates results AIAE actually holds. */
export const FINAL_RUN_STEPS = [
  "Collating the approved task-test results for the exact candidate",
  "Replaying the approved journeys on the synthetic dataset",
  "Re-checking the recovery cases from the approved plan",
  "Recording final development validation and its limitations",
];

export const finalChecksFor = (done = false) =>
  FINAL_CHECK_KINDS.map((check) => ({
    ...check,
    passed: done && check.owner === "AIAE" ? check.total : 0,
    status:
      check.owner === "MetLife"
        ? "not-run"
        : done
          ? "passed"
          : "queued",
  }));

export const finalCheckTotals = (done = false) => {
  const rows = finalChecksFor(done);
  const aiae = rows.filter((row) => row.owner === "AIAE");
  return {
    rows,
    passed: aiae.reduce((sum, row) => sum + row.passed, 0),
    total: aiae.reduce((sum, row) => sum + row.total, 0),
    metlifeOpen: rows.filter((row) => row.owner === "MetLife").length,
  };
};
