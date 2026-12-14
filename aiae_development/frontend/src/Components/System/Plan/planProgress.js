import { useCallback, useEffect } from "react";
import { useLocation } from "react-router-dom";
import { createSessionStore } from "../../../util/sessionStore";
import { buildPlan, requirements, testScenarios, CASES_PER_SCENARIO } from "../../../data/mockData";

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

const PLAN_STEPS = buildPlan.agents.map((agent) => agent.steps.length);

export const caseSteps =
  requirements.map((requirement) => {
    const scenarios = testScenarios.scenarios.filter(
      (scenario) => scenario.req === requirement.code,
    );

    return `Running ${requirement.code} · ${scenarios.length} scenarios · ${
      scenarios.length * CASES_PER_SCENARIO
    } cases`;
  });

const planDone = (state) =>
  state.planStep >= PLAN_STEPS[0] && state.testsStep >= PLAN_STEPS[1];

const casesDone = (state) => state.caseStep >= caseSteps.length;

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
          planStep: Math.min(current.planStep + 1, PLAN_STEPS[0]),
          testsStep: Math.min(current.testsStep + 1, PLAN_STEPS[1]),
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
      planStep: PLAN_STEPS[0],
      testsStep: PLAN_STEPS[1],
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
          caseStep: Math.min(current.caseStep + 1, caseSteps.length),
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
      caseStep: caseSteps.length,
      casesRun: true,
    }));
  }, [systemId]);

  return { running: asked, step: state.caseStep, stop };
}
