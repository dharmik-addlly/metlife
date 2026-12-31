import assert from "node:assert/strict";
import test from "node:test";
import { lifecycleProgress, reachedProgress } from "../src/Components/System/Lifecycle/lifecycleProgress.js";
import { stageReview, reviewRecovery, reviewStatus } from "../src/Components/System/Lifecycle/stageReviewState.js";
import { lifecycleViews } from "../src/Components/System/Lifecycle/stages.js";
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

test("a previous ER diagram links to the pending mapping and then the flow review", () => {
  const pending = { approvals: [{ status: "pending" }] };
  const input = {
    state: { current_stage: "data_design", runs: [], artifacts: {
      data_mapping_feasibility: pending,
      data_flow_design: { approvals: [] },
    } },
    artifact: { conversation_id: "c", approvals: [] },
    view: lifecycleViews["data/model"],
    system: { currentUserRoles: ["reviewer"] },
  };
  let review = stageReview(input);
  assert.equal(review.prerequisite.path, "data/mapping");
  assert.equal(reviewStatus(review, {}).label, "Previous version");
  assert.equal(stageReview({ ...input, historical: true }).prerequisite, false);
  input.state.artifacts.data_mapping_feasibility = { approvals: [{ status: "approved" }] };
  input.state.artifacts.data_flow_design = pending;
  review = stageReview(input);
  assert.equal(review.prerequisite.path, "data/flow");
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

test("a flagged Data Flow draft allows corrections but withholds approval until a clean revision", () => {
  const artifact = {
    conversation_id: "design", approvals: [{ status: "pending", role: "data_owner" }],
    review_findings: [{ item_key: "STEP-001", issue: "Missing evidence", correction: "Check the source" }],
  };
  const input = {
    state: { current_stage: "data_design", artifacts: {} },
    view: { stage: "data_design", action: "data_design", kind: "data_flow_design" },
    artifact, system: { currentUserRoles: ["data_owner"] }, user: { user_id: "owner" },
  };
  const review = stageReview(input);
  assert.equal(review.canDecide, true);
  assert.equal(review.canApprove, false);
  assert.equal(review.waitingOn, null);
  assert.equal(reviewStatus(review, {}).label, "Approval on hold");
  assert.equal(stageReview({ ...input, historical: true }).canDecide, false);
  assert.equal(stageReview({ ...input, system: { currentUserRoles: ["viewer"] } }).canDecide, false);
  assert.equal(stageReview({ ...input, artifact: { ...artifact, approvals: [{ status: "approved", review_waived: true }] } }).approved, false);
  assert.equal(stageReview({ ...input, artifact: { ...artifact, review_findings: [], review_incomplete: true } }).canApprove, false);
  assert.equal(stageReview({ ...input, artifact: { ...artifact, review_findings: [] } }).canApprove, true);
});

test("only the assigned reviewer can recheck a current requirements draft, and a recorded decision is retried", () => {
  const view = lifecycleViews["requirements/review"];
  const approval = { status: "pending", role: "business_owner", assigned_user_ids: ["owner"] };
  const artifact = { conversation_id: "stories", approvals: [approval], review_incomplete: true };
  const input = {
    view, artifact, state: { current_stage: "requirements", artifacts: {} },
    system: { currentUserRoles: ["business_owner"] }, user: { user_id: "owner" },
  };
  const review = stageReview(input);
  assert.ok(review.recheckComment);
  assert.equal(review.canApprove, false);
  assert.equal(stageReview({ ...input, user: { user_id: "another" } }).recheckComment, null);
  assert.equal(stageReview({ ...input, historical: true }).recheckComment, null);
  approval.status = "changes_requested";
  assert.equal(stageReview(input).recheckComment, null);
  const recovery = { view, artifact, review: stageReview(input), currentStage: "requirements" };
  const failure = { status: "failed", action: "decide_requirements", conversation_id: "stories" };
  assert.deepEqual(reviewRecovery({ ...recovery, latest: failure }),
    { retryCommand: { action: "retry_current_step", conversation_id: "stories" } });
  assert.deepEqual(reviewRecovery(recovery), { resumeRequirements: true });
  assert.deepEqual(reviewRecovery({ ...recovery, latest: { ...failure, conversation_id: "other" } }),
    { resumeRequirements: true });
  artifact.review_incomplete = false;
  assert.equal(reviewRecovery({ ...recovery, review: stageReview(input) }).resumeRequirements, undefined);
});

test("failed Build checks and pending verification have distinct labels", () => {
  const review = { pending: [], decisions: [] };
  assert.equal(reviewStatus(review, { isBuild: true, checkStatus: "checks_failed" }).label, "Build checks failed");
  assert.equal(reviewStatus(review, { isBuild: true }).label, "Awaiting verification");
  assert.equal(reviewStatus(review, { historical: true, isBuild: true }).label, "Previous draft");
});

test("help uses the same workflow glossary across projects", () => {
  const glossary = glossaryFor();
  assert.deepEqual(glossaryFor("/systems/sys-001/context/package"), glossary);
  assert.deepEqual(glossaryFor("/systems/jp-newsletter"), glossary);
  assert.equal(glossary.at(-1).title, "Notifications and conversation");
  assert.ok(glossary.at(-1).terms.some(([term]) => term === "Current project"));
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
