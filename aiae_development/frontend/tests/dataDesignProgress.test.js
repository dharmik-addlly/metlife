import assert from "node:assert/strict";
import test from "node:test";
import {
  dataDesignRunStep,
  describeRun,
  dataDesignStepActivity,
  isActiveRun,
  nextConversationStep,
  latestStageRun,
  retryStageCommand,
} from "../src/Components/System/Lifecycle/stages.js";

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

test("progress history contains only activity belonging to the selected step", () => {
  const mapping = { stage: "data_mapping", message: "Saving field mapping" };
  const flow = { stage: "data_flow", message: "Creating data flow" };
  assert.deepEqual(dataDesignStepActivity([mapping, flow], "mapping"), [mapping]);
  assert.deepEqual(dataDesignStepActivity([mapping, flow], "flow"), [flow]);
  assert.deepEqual(dataDesignStepActivity([mapping, flow], "model"), []);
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
