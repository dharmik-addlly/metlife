import assert from "node:assert/strict";
import test from "node:test";
import { lifecycleProgress, reachedProgress } from "../src/Components/System/Lifecycle/lifecycleProgress.js";
import { stageReview, reviewStatus } from "../src/Components/System/Lifecycle/stageReviewState.js";
import { contextProgress, finishContextView, reopenClarification } from "../src/Components/System/Context/contextProgress.js";
import { dataStagePercent } from "../src/Components/System/Data/dataProgress.js";
import { requirementDetails } from "../src/Components/System/Lifecycle/requirementPriorities.js";
import { glossaryFor } from "../src/data/help.js";

test("progress includes saved input and clarification, with later stages locked", () => {
  const state = { current_stage: "context", artifacts: {}, clarification: { required: 1, answered: 1 } };
  const { doneViewsByModule, moduleProgressById } = lifecycleProgress(state, { inputsComplete: true });
  assert.deepEqual(doneViewsByModule.context, ["inputs", "clarification"]);
  assert.equal(moduleProgressById.context, 50);
  assert.deepEqual(reachedProgress({ context: 50, build: 75 }), { context: 50, build: 0 });
});

test("Build includes task progress before approval", () => {
  const state = { current_stage: "build", artifacts: {} };
  const progress = lifecycleProgress(state, { buildTasks: [{ status: "completed" }, { status: "running" }] });
  assert.equal(progress.moduleProgressById.build, 50);
  assert.equal(progress.moduleProgressById.context, 100);
});

test("only a current review accepts a decision from a named reviewer", () => {
  const input = {
    state: { current_stage: "requirements" },
    view: { stage: "requirements", action: "decide" },
    artifact: { conversation_id: "c", approvals: [
      { status: "pending", role: "reviewer", assigned_user_ids: ["r1"] },
      { status: "approved", role: "reviewer", assigned_user_ids: ["r2"] },
    ] },
    system: { currentUserRoles: ["reviewer"] },
    user: { user_id: "r1" },
  };
  assert.equal(stageReview(input).canApprove, true);
  assert.equal(stageReview({ ...input, user: { user_id: "r2" } }).canApprove, true);
  assert.equal(stageReview({ ...input, user: { user_id: "r3" } }).canApprove, false);
  assert.equal(stageReview({ ...input, historical: true }).canDecide, false);
  assert.equal(stageReview({ ...input, historical: true }).canApprove, false);
});

test("failed Build checks and pending verification have distinct labels", () => {
  const review = { pending: [], decisions: [] };
  assert.equal(reviewStatus(review, { isBuild: true, checkStatus: "checks_failed" }).label, "Build checks failed");
  assert.equal(reviewStatus(review, { isBuild: true }).label, "Awaiting verification");
  assert.equal(reviewStatus(review, { historical: true, isBuild: true }).label, "Previous draft");
});

test("help follows market navigation without retaining the previous glossary", () => {
  assert.equal(glossaryFor("/systems/sys-001/context/package").at(-1).title, "India");
  assert.equal(glossaryFor("/systems/jp-newsletter").at(-1).title, "Japan");
  assert.equal(glossaryFor("/systems/sys-0012").at(-1).title, "Japan");
});

test("reopening clarification clears later context steps only for that project", () => {
  finishContextView("a", "inputs");
  finishContextView("a", "clarification");
  finishContextView("a", "package");
  finishContextView("b", "clarification");
  finishContextView("b", "clarification");
  reopenClarification("a");
  assert.deepEqual(contextProgress.read("a").finished, ["inputs"]);
  assert.deepEqual(contextProgress.read("b").finished, ["clarification"]);
});

test("sample Boards count source readiness without simulated approvals", () => {
  assert.equal(dataStagePercent(), 20);
});

test("an unranked story retains genuine scenario decisions", () => {
  const scenario = "\n- **Coverage status:** decision_required";
  assert.equal(requirementDetails("- **Priority:** decision_required" + scenario),
    "- **Priority:** Unranked" + scenario);
  assert.equal(requirementDetails("- **Priority:** custom"), "- **Priority:** custom");
});
