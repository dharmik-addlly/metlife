import assert from "node:assert/strict";
import test from "node:test";
import {
  approvalBlocker,
  architectureApprovalResolution,
  ARCHITECTURE_QUESTIONS_BLOCKER,
  reviewSubmission,
} from "../../src/Components/System/Lifecycle/Shared/stageReviewState.js";
import { canEditSection } from "../../src/Components/System/Lifecycle/Shared/state/reviewAuthority.js";

function reviewInput(kind, data) {
  return {
    artifact: { artifact_id: "revision-2", revision: 2 },
    kind,
    systemId: "project-1",
    document: { artifactId: "revision-2", systemId: "project-1", kind, data },
    loading: false,
  };
}

const reviewable = [
  ["context_package", "## Scope\nReview the submitted requirements."],
  ["requirement_baseline", "## REQ-001 · Capture a record\n- **Description:** Save the supplied fields."],
  ["test_case_baseline", "## TC-001 · Capture a record\n- **Expected result:** The record is saved."],
  ["data_mapping_feasibility", { target_entities: [{ entity_id: "record" }], mappings: [] }],
  ["data_flow_design", { start_step_id: "save", steps: [{ step_id: "save", name: "Save record", transitions: [] }] }],
  ["entity_relationship_design", { entities: [{ entity_id: "record" }], relationships: [] }],
  ["architecture_design", { views: [{ kind: "application", nodes: [{ node_id: "api" }] }], unresolved_inputs: [] }],
  ["html_prototype", { plan: { screens: [{ screen_id: "entry" }] }, preview: "<main>Record entry</main>" }],
  ["synthetic_dataset", { title: "Test records", tables: [{ columns: ["name"], rows: [["Example"]] }] }],
  ["implementation_plan", { plan: { tasks: [{ task_id: "TASK-001", title: "Implement record capture" }] } }],
  ["build_candidate", { status: "checks_passed", checks: [{ tests_run: 1, exit_code: 0 }] }],
  ["final_test_report", { passed: true, cases: [{ test_id: "TC-001", status: "passed" }] }],
];

for (const [kind, data] of reviewable) {
  test(`${kind}: matching reviewable content has no presentation approval blocker`, () => {
    assert.equal(approvalBlocker(reviewInput(kind, data)), null);
  });

  test(`${kind}: an empty document cannot be approved`, () => {
    assert.equal(typeof approvalBlocker(reviewInput(kind, null)), "string");
    assert.equal(typeof approvalBlocker(reviewInput(kind, {})), "string");
  });
}

test("a document from another project, artifact or stage never enables approval", () => {
  const current = reviewInput("context_package", "Approved scope evidence");
  for (const mismatch of [{ systemId: "other-project" }, { artifactId: "revision-1" }, { kind: "requirement_baseline" }]) {
    assert.equal(approvalBlocker({ ...current, document: { ...current.document, ...mismatch } }),
      "Load the current version before approval.");
  }
  assert.equal(approvalBlocker({ ...current, artifact: null }), "The review artifact is unavailable.");
  assert.equal(approvalBlocker({ ...current, loading: true }), "Wait for this version to finish loading before approval.");
  assert.match(approvalBlocker({ ...current, document: { ...current.document, error: "Unavailable" } }), /Load this version successfully/);
});

test("saved review findings and interrupted reviews keep approval on hold", () => {
  const current = reviewInput("context_package", "Reviewable scope");
  for (const hold of [{ review_incomplete: true }, { review_findings: [{ issue: "Missing evidence" }] }]) {
    assert.equal(approvalBlocker({ ...current, artifact: { ...current.artifact, ...hold } }),
      "Complete the draft review and recheck it before approval.");
  }
});

test("ER answers, architecture answers and blocked test coverage retain their own holds", () => {
  for (const [kind, extra, expected] of [
    ["entity_relationship_design", { requires_er_answers: true }, /Submit the saved ER answers/],
    ["architecture_design", { requires_architecture_answers: true }, /Resolve the outstanding architecture inputs/],
    ["test_case_baseline", { test_approval_blocker: "Required scenario has no runnable test." }, /Required scenario/],
  ]) {
    const current = reviewInput(kind, {});
    assert.match(approvalBlocker({ ...current, artifact: { ...current.artifact, ...extra } }), expected);
  }
});

test("Data Flow rejects duplicate step IDs, missing start steps and dangling transitions", () => {
  const step = { step_id: "save", name: "Save record", transitions: [] };
  for (const data of [
    { start_step_id: "save", steps: [step, { ...step }] },
    { start_step_id: "missing", steps: [step] },
    { start_step_id: "save", steps: [{ ...step, transitions: [{ to_step_id: "missing" }] }] },
  ]) assert.equal(typeof approvalBlocker(reviewInput("data_flow_design", data)), "string");
});

test("a stateless flow requires explicit evidence explaining why no data steps exist", () => {
  const data = { start_step_id: null, steps: [], non_data_requirements: [{ requirement_id: "REQ-001", reason: "Display static guidance." }] };
  assert.equal(approvalBlocker(reviewInput("data_flow_design", data)), null);
  assert.equal(typeof approvalBlocker(reviewInput("data_flow_design", { ...data, non_data_requirements: [] })), "string");
});

test("failed Build checks and failed application tests cannot proceed to approval", () => {
  assert.equal(approvalBlocker(reviewInput("build_candidate", { status: "checks_failed", checks: [{ exit_code: 1 }] })),
    "Build checks must pass before approval.");
  assert.equal(approvalBlocker(reviewInput("final_test_report", { passed: false, cases: [{ test_id: "TC-001" }] })),
    "Application tests must pass before approval.");
});

test("ER mapping blockers remain visible even with populated entities", () => {
  const data = { entities: [{ entity_id: "record" }], relationships: [], mapping_blockers: ["Record key is not mapped."] };
  assert.match(approvalBlocker(reviewInput("entity_relationship_design", data)), /Resolve the ER mapping blockers/);
});

test("a Synthetic Test Data table needs rows or a saved rationale for having none", () => {
  const data = { title: "Records", tables: [{ columns: ["name"], rows: [] }] };
  assert.equal(typeof approvalBlocker(reviewInput("synthetic_dataset", data)), "string");
  const explained = { ...data, tables: [{ ...data.tables[0], record_count_rationale: "This scenario starts with an empty record list." }] };
  assert.equal(approvalBlocker(reviewInput("synthetic_dataset", explained)), null);
});

test("architecture answers must be saved and verified before a recheck becomes available", () => {
  const current = reviewInput("architecture_design", { views: [{ nodes: [{ node_id: "api" }] }], unresolved_inputs: ["Which region?"] });
  const input = { artifact: current.artifact, document: current.document, answers: [], loading: false, error: false };
  assert.equal(approvalBlocker(current), ARCHITECTURE_QUESTIONS_BLOCKER);
  assert.equal(architectureApprovalResolution(input).canRecheck, false);
  assert.equal(architectureApprovalResolution({ ...input, loading: true }).canRecheck, false);
  assert.equal(architectureApprovalResolution({ ...input, error: true }).canRecheck, false);
  const answer = { id: "answer-1", body: "Question 1 · Architecture version 2\nWhich region?\n\nResponse:\nTokyo" };
  assert.equal(architectureApprovalResolution({ ...input, answers: [answer] }).canRecheck, true);
  assert.equal(architectureApprovalResolution({ ...input, answers: [{ ...answer, body: answer.body.replace("Tokyo", "Not sure") }] }).canRecheck, false);
});

test("review-answer submission waits for every question and uses the correct stage instruction", () => {
  const review = { answerArtifactId: "revision-2", answerStage: "Architecture" };
  const groups = [{ title: "Open questions", notes: [{ id: "question:1", answer: { text: "Tokyo" } }, { id: "question:2" }] }];
  assert.equal(reviewSubmission(review, false, groups, true), null);
  groups[0].notes[1].answer = { text: "PostgreSQL" };
  assert.equal(reviewSubmission(review, false, groups, false), null);
  assert.match(reviewSubmission(review, false, groups, true).comment, /saved Architecture answers/);
  assert.match(reviewSubmission({ ...review, answerStage: "ER" }, false, groups, true).comment, /saved ER answers/);
});

test("section editing requires both the project role and the named assignment", () => {
  const system = { status: "active", currentUserRoles: ["business_owner"], raw: {
    review_gate_roles: { requirements: ["business_owner", "reviewer"] },
    review_gate_approvers: { requirements: ["owner"] },
  } };
  const owner = { user_id: "owner" };
  assert.equal(canEditSection(system, owner, "requirement_baseline"), true);
  assert.equal(canEditSection(system, { user_id: "someone-else", is_workspace_admin: true }, "requirement_baseline"), false);
  assert.equal(canEditSection({ ...system, currentUserRoles: [] }, owner, "requirement_baseline"), false);
  assert.equal(canEditSection({ ...system, status: "archived" }, owner, "requirement_baseline"), false);
  assert.equal(canEditSection(system, null, "requirement_baseline"), false);
});
