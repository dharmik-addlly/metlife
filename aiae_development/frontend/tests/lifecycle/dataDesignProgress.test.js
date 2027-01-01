import assert from "node:assert/strict";
import test from "node:test";
import {
  dataDesignRunStep,
  describeRun,
  isActiveRun,
  nextConversationStep,
  latestStageRun,
  lifecycleViews,
  withDesignProgress,
  workingRoute,
  lifecycleNavigation,
  retryStageCommand,
} from "../../src/Components/System/Lifecycle/Shared/stages.js";

test("newer design progress routes the active run without changing approvals or accepting stale replay", () => {
  const run = { action: "decide_data_design", data_design_step: "mapping", status: "running", event_sequence: 3 };
  const state = { runs: [run], artifacts: { data_mapping_feasibility: { approvals: [{ status: "pending" }] } } };
  const steps = [{ stage: "data_flow", sequence: 4 }];
  const live = withDesignProgress(state, run, steps);
  assert.equal(workingRoute(live), "data/flow");
  assert.equal(workingRoute(state), "data/mapping");
  assert.equal(live.artifacts, state.artifacts);
  assert.equal(live.artifacts.data_mapping_feasibility.approvals[0].status, "pending");
  assert.equal(withDesignProgress(state, run, [{ stage: "data_flow", sequence: 3 }]), state);
  assert.equal(withDesignProgress(state, run, [...steps, { stage: "architecture", sequence: 5 }]), state);
  assert.equal(workingRoute(withDesignProgress(live, live.runs[0], [{ stage: "data_model", sequence: 10 }])), "data/model");
});

test("a Field Mapping approval tracks Data Flow when generation starts", () => {
  const run = { action: "decide_data_design", status: "running", data_design_step: "mapping" };
  assert.equal(dataDesignRunStep(run), "mapping");
  const generating = { ...run, current_stage: "data_flow" };
  assert.equal(dataDesignRunStep(generating), "flow");
  assert.deepEqual(nextConversationStep({
    current_stage: "data_design",
    artifacts: { data_mapping_feasibility: { approvals: [{ status: "approved" }] } },
    runs: [generating],
  }, "data"), { path: "data/flow", label: "View data flow progress" });
  assert.equal(dataDesignRunStep({ ...generating, current_stage: "data_model" }), "model");
});

test("Data Design routes queued starts and revisions to their own step", () => {
  assert.equal(dataDesignRunStep({ action: "start_data_design", status: "queued" }), "mapping");
  assert.equal(dataDesignRunStep({ action: "revise_data_design", data_design_step: "flow" }), "flow");
  assert.equal(dataDesignRunStep({ action: "start_build", current_stage: "data_flow" }), null);
  assert.equal(dataDesignRunStep({ action: "decide_requirements", current_stage: "data_mapping" }), "mapping");
  assert.equal(dataDesignRunStep({ action: "decide_requirements", current_stage: "requirements" }), null);
  assert.equal(dataDesignRunStep({ action: "refresh_context", current_stage: "data_mapping" }), "mapping");
});

test("each data design view selects its latest run and ignores unrelated activity", () => {
  const mapping = { action: "start_data_design", current_stage: "data_mapping", message: "Saving field mapping" };
  const flow = { action: "decide_data_design", data_design_step: "mapping", current_stage: "data_flow", message: "Creating data flow" };
  const runs = [
    { action: "chat", current_stage: "data_mapping" },
    flow, mapping,
    { ...mapping, message: "Previous field mapping" },
  ];
  assert.equal(latestStageRun(runs, lifecycleViews["data/mapping"]), mapping);
  assert.equal(latestStageRun(runs, lifecycleViews["data/flow"]), flow);
  assert.equal(latestStageRun(runs, lifecycleViews["data/model"]), undefined);
});

test("a requeued data flow generation stays active on Data flow until it terminates", () => {
  const run = { action: "retry_current_step", status: "queued", current_stage: "data_flow", current_step: "stage_retry_scheduled" };
  assert.equal(isActiveRun(run), true);
  assert.equal(dataDesignRunStep(run), "flow");
  assert.equal(nextConversationStep({ current_stage: "data_design", artifacts: {}, runs: [run] }, "data").path, "data/flow");
  assert.equal(isActiveRun({ ...run, status: "failed" }), false);
});

test("missing run information has no progress message", () => {
  assert.equal(describeRun(null), "");
  assert.equal(describeRun(undefined), "");
});

test("ER displays its mapping repair and can retry the saved conversation", () => {
  const model = { step: "model" };
  const failed = { action: "decide_data_design", data_design_step: "flow", current_stage: "data_mapping",
    status: "failed", conversation_id: "saved" };
  const run = latestStageRun([failed], model);
  assert.equal(run, failed);
  assert.deepEqual(retryStageCommand(run, model), { action: "retry_current_step", conversation_id: "saved" });
  const retry = { action: "retry_current_step", current_stage: "data_mapping", status: "running" };
  const flow = { approvals: [{ status: "approved" }] };
  assert.equal(latestStageRun([retry, failed], model, { data_flow_design: flow }), retry);
  assert.equal(latestStageRun([retry], model), undefined);
  assert.equal(latestStageRun([failed], model, { entity_relationship_design: {} }), undefined);
  assert.equal(latestStageRun([{ ...failed, data_design_step: "mapping" }], model), undefined);
  const resumed = { ...retry, current_stage: "data_model" };
  assert.equal(latestStageRun([resumed, failed], model), resumed);
});

test("Data Flow approval keeps the working indicator on Flow until ER takes over", () => {
  const approved = { approvals: [{ status: "approved" }] };
  const state = { current_stage: "data_design", runs: [], artifacts: {
    data_mapping_feasibility: approved, data_flow_design: { approvals: [{ status: "pending" }] },
  } };
  const run = { action: "decide_data_design", status: "queued", data_design_step: "flow" };
  state.runs.push(run);
  const check = (path) => {
    assert.equal(workingRoute(state), path);
    assert.equal(nextConversationStep(state, "data").path, path);
    assert.equal(latestStageRun([run], { step: path.split("/")[1] }, state.artifacts), run);
    const sections = lifecycleNavigation({ state, route: path, search: "", openModuleIds: { data: 50 }, doneViews: {} });
    assert.deepEqual(sections.flatMap(({ steps }) => steps.filter((s) => s.working).map((s) => s.path)), [path]);
  };
  check("data/flow");
  Object.assign(run, { status: "running", current_stage: "data_design" });
  check("data/flow");
  state.artifacts.data_flow_design = approved;
  check("data/model");
  run.current_stage = "data_model";
  check("data/model");
  // A real mapping correction must still be visible.
  run.current_stage = "data_mapping";
  check("data/mapping");
});

test("queued design revisions, starts and retries preserve the correct section", () => {
  const approved = { approvals: [{ status: "approved" }] };
  const artifacts = { data_mapping_feasibility: approved, data_flow_design: approved };
  const route = (action, step) => workingRoute({ current_stage: "data_design", artifacts,
    runs: [{ status: "queued", current_stage: "queued", action, data_design_step: step }] });
  assert.equal(route("start_data_design"), "data/mapping");
  assert.equal(route("revise_data_design", "flow"), "data/flow");
  assert.equal(route("decide_data_design", "mapping"), "data/flow");
  assert.equal(route("retry_current_step"), "data/model");
});
