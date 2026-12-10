import assert from "node:assert/strict";
import test from "node:test";
import {
  dataDesignRunStep,
  dataDesignStepActivity,
  isActiveRun,
  nextConversationStep,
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
