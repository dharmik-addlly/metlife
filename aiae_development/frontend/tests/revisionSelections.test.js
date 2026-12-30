import assert from "node:assert/strict";
import test from "node:test";
import { combineChangeRequests, revisionTargets, selectedRevision } from "../src/util/reviewWorkspace.js";

test("only one selected item can narrow a revision", () => {
  const screen = { artifactId: "prototype", item: { id: "SCR-002", title: "Queue" }, revisionMode: "appearance_only" };
  assert.deepEqual(selectedRevision(combineChangeRequests([screen]), [], []),
    { target_id: "SCR-002", revision_mode: "appearance_only" });
  const whole = { artifactId: "prototype", title: "Entire prototype" };
  const combined = combineChangeRequests([screen, whole]);
  assert.deepEqual(selectedRevision(combined, [], []), {});
  assert.match(combined.attachmentPrefix, /SCR-002.*Appearance only.*Entire prototype/);
  assert.deepEqual(selectedRevision(screen, [{ id: "note" }], []), {});
  assert.deepEqual(selectedRevision(screen, [], [{ id: "file" }]), {});
});

test("data flow targets refer to saved scenario paths", () => {
  assert.deepEqual(revisionTargets("data_flow_design", {
    workflows: [{ label: "Withdraw consent", scenario_ids: ["REQ-001-SC-02"] }],
    scenario_paths: [{ scenario_id: "REQ-001-SC-02" }],
  }), [{ id: "REQ-001-SC-02", name: "Withdraw consent" }]);
  assert.deepEqual(revisionTargets("data_flow_design", { steps: [] }), []);
});
