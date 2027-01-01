import assert from "node:assert/strict";
import test from "node:test";
import { clarificationSubmissionKey, lifecycleSubmissionKey } from "../../src/Components/System/Lifecycle/Shared/state/submissionKeys.js";

test("identical answers in separate tabs share a key without exposing answer text", async () => {
  const command = {
    action: "submit_answers", conversation_id: "thread", question_batch_id: "batch",
    answers: [{ question_id: "q1", custom_answer: "担当者 only" }, { question_id: "q2", selected_answers: ["A", "B"] }],
  };
  const duplicate = {
    answers: [{ custom_answer: "担当者 only", question_id: "q1" }, { selected_answers: ["A", "B"], question_id: "q2" }],
    question_batch_id: "batch", conversation_id: "thread", action: "submit_answers",
  };
  const [first, second] = await Promise.all([command, duplicate].map((body) => clarificationSubmissionKey(body)));
  assert.match(first, /^answers-[0-9a-f]{64}$/);
  assert.equal(first, second);
  for (const change of [
    { question_batch_id: "other" }, { conversation_id: "other" }, { replaces_package_id: "draft" },
    { answers: [{ ...command.answers[0], custom_answer: "担当者" }, command.answers[1]] },
    { answers: [...command.answers].reverse() },
    { answers: [command.answers[0], { question_id: "q2", not_sure: true }] },
  ]) {
    assert.notEqual(await clarificationSubmissionKey({ ...command, ...change }), first);
  }
});

test("failed submissions can be resubmitted, explicit workflow retries stay fresh", async () => {
  const command = { action: "submit_answers", conversation_id: "thread", question_batch_id: "batch", answers: [] };
  const failed = { id: "failed", action: "submit_answers", conversation_id: "thread", status: "failed" };
  const first = await clarificationSubmissionKey(command);
  const second = await clarificationSubmissionKey(command, failed);
  assert.notEqual(second, first);
  assert.equal(second, await clarificationSubmissionKey(command, { ...failed }));
  assert.equal(first, await clarificationSubmissionKey(command, { ...failed, conversation_id: "other" }));
  assert.equal(first, await clarificationSubmissionKey(command, { ...failed, status: "queued" }));
  assert.notEqual(second, await clarificationSubmissionKey(command, { ...failed, id: "cancelled", status: "cancelled" }));
  const retry = { action: "retry_current_step", conversation_id: "thread" };
  assert.notEqual(await clarificationSubmissionKey(retry), await clarificationSubmissionKey(retry));
});

const artifact = {
  artifact_id: "draft", conversation_id: "thread", revision: 2,
  approvals: [{ role: "owner", assigned_user_ids: ["user"], status: "pending" }],
};
const decision = {
  action: "decide_data_design", conversation_id: "thread", artifact_id: "draft", step: "mapping", decision: "approve",
};

test("approval keys agree across tabs for the same pending decision and preserve each input", async () => {
  const first = await lifecycleSubmissionKey(decision, artifact, []);
  assert.match(first, /^approval-[0-9a-f]{64}$/);
  assert.equal(first, await lifecycleSubmissionKey(structuredClone(decision), structuredClone(artifact), []));
  const context = {
    action: "decide_context_package", conversation_id: "thread", package_artifact_id: "draft", decision: "approve",
  };
  const contextKey = await lifecycleSubmissionKey(context, artifact, []);
  assert.equal(contextKey, await lifecycleSubmissionKey(context, artifact, []));
  assert.notEqual(first, contextKey);
  for (const [command, current] of [
    [{ ...decision, artifact_id: "new" }, { ...artifact, artifact_id: "new" }],
    [{ ...decision, conversation_id: "new" }, { ...artifact, conversation_id: "new" }],
    [{ ...decision, step: "flow" }, artifact],
    [{ ...decision, comment: "Signed now" }, artifact],
    [decision, { ...artifact, revision: 3 }],
    [decision, { ...artifact, approvals: [...artifact.approvals, { status: "approved", approver_id: "other" }] }],
  ]) assert.notEqual(await lifecycleSubmissionKey(command, current, []), first);
});

test("active approvals join, then failed, cancelled and reopened approvals can proceed", async () => {
  const submitted = { action: decision.action, conversation_id: "thread", id: "attempt", data_design_step: "mapping" };
  const key = (runs) => lifecycleSubmissionKey(decision, artifact, runs);
  const first = await key([]);
  for (const status of ["queued", "running"]) {
    assert.equal(await key([{ ...submitted, status }]), first);
  }
  const refreshed = { id: "refresh", action: "start_data_design", status: "completed" };
  assert.notEqual(first, await key([refreshed]));
  assert.equal(await key([refreshed]), await key([{ action: "chat", id: "chat" }, refreshed]));
  for (const status of ["failed", "cancelled", "completed", "waiting_human"]) {
    const prior = { ...submitted, status };
    const after = await key([prior]);
    assert.notEqual(after, first);
    assert.equal(after, await key([{ ...prior, id: "active", status: "running" }, prior]));
    assert.notEqual(after, await key([{ ...prior, id: "again" }, prior]));
  }
});

test("retries, starts, revisions, change requests and unbound approvals stay independent", async () => {
  for (const action of ["retry_current_step", "start_build", "revise_prototype"]) {
    const request = { action, conversation_id: "thread" };
    assert.notEqual(await lifecycleSubmissionKey(request, artifact, []), await lifecycleSubmissionKey(request, artifact, []));
  }
  for (const [request, current] of [
    [{ ...decision, decision: "request_changes" }, artifact],
    [decision, undefined],
    [decision, { ...artifact, approvals: [] }],
    [decision, { ...artifact, artifact_id: "stale" }],
  ]) assert.notEqual(await lifecycleSubmissionKey(request, current, []), await lifecycleSubmissionKey(request, current, []));
});
