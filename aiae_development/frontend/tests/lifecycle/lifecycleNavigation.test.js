import assert from "node:assert/strict";
import test from "node:test";
import { lifecycleSections } from "../../src/Components/System/Lifecycle/navigation.js";
import { buildPageHref } from "../../src/Components/System/Lifecycle/Build/buildPresentation.js";
import { isBuildExecution, lifecycleNavigation, lifecycleViews, nextConversationStep, prerequisiteStep, runStageTitle, savedRevisionLink } from "../../src/Components/System/Lifecycle/Shared/stages.js";

const project = (overrides = {}) => lifecycleNavigation({
  state: { current_stage: "intake", artifacts: {}, runs: [] },
  openModuleIds: { context: 0 }, doneViews: {},
  route: "context/inputs", search: "", ...overrides,
});

test("saved revision citations open the exact output and revision", () => {
  assert.equal(savedRevisionLink("project", "Data flow · Version 1"), "/systems/project/data/flow?version=1");
  assert.equal(savedRevisionLink("project", "Interactive prototype · Version 3"), "/systems/project/interactive-prototype/prototype?version=3");
  assert.equal(savedRevisionLink("project", "Application testing · Version 2"), "/systems/project/test/final?version=2");
  assert.equal(savedRevisionLink("project", "Unknown · Version 3"), null);
  assert.equal(savedRevisionLink("project", "Data flow · Version 1?redirect=elsewhere"), null);
});

test("the five displayed sections present every requested step in order", () => {
  assert.deepEqual(lifecycleSections.map(({ label, steps }) => [label, ...steps.map((step) => step.label)]), [
    ["Requirements", "Inputs", "Clarification questions", "Context review", "Business requirements"],
    ["Design", "Data sources", "Field mapping", "Data flow", "ER diagram", "Architecture"],
    ["Validation", "Test cases", "Interactive prototype", "Synthetic test data"],
    ["Build", "Implementation plan", "Code build"],
    ["Handover", "Application testing", "Handover"],
  ]);
});

test("new projects open Inputs, and usable documents unlock clarification only", () => {
  assert.equal(nextConversationStep({ current_stage: "intake", artifacts: {}, runs: [] }, "context").path, "context/inputs");
  assert.deepEqual(project()[0].steps.map((step) => step.open), [true, false, false, false]);
  assert.deepEqual(project({ intakeReady: true })[0].steps.map((step) => step.open), [true, true, false, false]);
  assert.equal(project({ intakeReady: true })[0].percent, 25);
  const saved = project({ route: "context/understanding", analysisStarted: true,
    state: { current_stage: "context", artifacts: { context_package: { approvals: [] } }, runs: [] } });
  assert.equal(saved[0].steps[2].current, true);
  assert.equal(saved[0].steps[2].href, "context/package");
});

test("clarification stays open until the worker starts drafting Context", () => {
  const followUp = { current_stage: "context", artifacts: {}, runs: [
    { action: "submit_answers", status: "running", current_stage: "clarification" },
  ] };
  const steps = project({ state: followUp, analysisStarted: true, route: "context/clarification" })[0].steps;
  assert.equal(steps[1].open, true);
  assert.equal(steps[2].open, false);
  assert.equal(nextConversationStep(followUp, "context").path, "context/clarification");

  for (const run of [
    { action: "submit_answers", status: "running", current_stage: "context_package" },
    { action: "start_context", status: "running", current_stage: "context_package" },
  ]) {
    const state = { current_stage: "context", artifacts: {}, runs: [run] };
    const steps = project({ state, analysisStarted: true, route: "context/clarification" })[0].steps;
    assert.equal(steps[2].open, true);
    assert.equal(steps[2].done, false);
    assert.equal(steps[3].open, false);
    assert.equal(nextConversationStep(state, "context").path, "context/package");
  }
});

test("required follow-ups take precedence over the pending Context package", () => {
  const state = {
    current_stage: "context", artifacts: { context_package: { approvals: [{ status: "pending" }] } },
    runs: [{ action: "submit_answers", status: "waiting_human", current_stage: "clarification" }],
    clarification: { required: 2, answered: 1 },
  };
  const next = nextConversationStep(state, "context");
  assert.equal(next.path, "context/clarification");
  assert.equal(next.remaining, 1);
  state.clarification.answered = 2;
  assert.equal(nextConversationStep(state, "context").path, "context/package");
});

test("generating questions or waiting for answers keeps the user in Clarification", () => {
  for (const status of ["running", "waiting_human"]) {
    const state = { current_stage: "context", artifacts: {}, runs: [{ action: "start_context", status, current_stage: "clarification" }] };
    assert.equal(project({ state, analysisStarted: true })[0].steps[2].open, false);
    assert.equal(nextConversationStep(state, "context").path, "context/clarification");
  }
});

test("application testing is the only test results view and handover still requires approval", () => {
  assert.equal(lifecycleViews["test/evidence"], undefined);
  assert.equal(lifecycleViews["test/regression"], undefined);
  const state = { artifacts: { final_test_report: { approvals: [] } } };
  const { steps } = project({ state, openModuleIds: { test: 25 }, route: "test/final", search: "?version=2" }).at(-1);
  assert.deepEqual(steps.map(({ open }) => open), [true, false]);
  assert.equal(steps[0].current, true);
  assert.equal(steps[0].href, "test/final?version=2");
  state.artifacts.final_test_report.approvals = [{ status: "approved" }];
  const approved = project({ state, route: "test/handover" });
  assert.equal(approved.at(-1).steps[1].open, true);
});

test("old Build detail links keep the same Code build navigation and version", () => {
  for (const detail of ["activity", "checks", "completion"]) {
    const search = `?version=2&buildTab=${detail}`;
    assert.equal(buildPageHref(search), "build/tasks?version=2");
    const build = project({ route: "build/tasks", search,
      state: { artifacts: { build_candidate: { approvals: [] } } } })[3];
    assert.equal(build.steps.length, 2);
    assert.equal(build.steps[1].current, true);
    assert.equal(build.steps[1].done, false);
    assert.equal(build.steps[1].href, "build/tasks?version=2");
  }
});

test("pending field mapping links to revised business requirements while they are under review", () => {
  const state = { current_stage: "requirements", runs: [], artifacts: {
    requirement_baseline: { revision: 4, approvals: [{ status: "pending" }] },
  } };
  assert.deepEqual(prerequisiteStep(state, "data_design"), {
    path: "requirements/review", label: "Review business requirements",
  });
  assert.equal(prerequisiteStep(state, "requirements"), null);
  assert.equal(prerequisiteStep(state, "context"), null);
});

test("the live Build selector follows authorized revisions and excludes ordinary gate decisions", () => {
  const correction = { action: "decide_build", current_stage: null, status: "queued", is_build_execution: true };
  const review = { action: "decide_build", current_stage: "build", status: "completed", is_build_execution: false };
  const earlier = { action: "retry_current_step", current_stage: "build", status: "completed" };
  assert.equal([review, correction, earlier].find(isBuildExecution), correction);
  assert.equal(isBuildExecution({ action: "decide_build", current_stage: "build" }), false);
  assert.equal(isBuildExecution(earlier), true);
});

test("runtime activity uses the existing stage titles throughout mapping", () => {
  assert.equal(runStageTitle({ stage_run_type: "data_source_catalog" }, "data/mapping"), "Data sources");
  assert.equal(runStageTitle({ current_step: "retry" }, "data/mapping"), "Field mapping");
  assert.equal(runStageTitle({}, "data/flow"), "Data flow");
  assert.equal(runStageTitle({}, "context/clarification"), "Clarification questions");
});
