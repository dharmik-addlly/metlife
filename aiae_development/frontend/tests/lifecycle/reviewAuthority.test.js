import assert from "node:assert/strict";
import test from "node:test";

import { canApproveReview, canReview, namedReviewerIds } from "../../src/Components/System/Lifecycle/Shared/state/reviewAuthority.js";

test("only active project roles on the named list can decide a named review", () => {
  const review = { role: "data_owner", assigned_user_ids: ["first", "second"] };
  assert.equal(canReview(review, "first", ["data_owner"]), true);
  assert.equal(canReview(review, "second", ["reviewer"]), true);
  assert.equal(canReview(review, "first", ["workspace_admin"]), false);
  assert.equal(canReview(review, "outsider", ["reviewer", "data_owner"]), false);
  assert.equal(canReview(review, "second", []), false);
});

test("old single-user and role-only reviews retain their scope", () => {
  const review = { role: "qa_lead", assigned_user_id: "legacy" };
  assert.deepEqual(namedReviewerIds(review), ["legacy"]);
  assert.equal(canReview(review, "legacy", ["qa_lead"]), true);
  assert.equal(canReview(review, "another", ["qa_lead"]), false);
  assert.equal(canReview({ role: "qa_lead" }, "legacy", ["reviewer"]), false);
  assert.equal(canReview({ role: "qa_lead" }, "legacy", ["qa_lead"]), true);
});

test("workspace admins and project reviewers must both hold the named assignment", () => {
  const review = { role: "data_owner", assigned_user_ids: ["assigned"] };
  assert.equal(canApproveReview(review, { user_id: "admin", is_workspace_admin: true }, ["data_owner"]), false);
  assert.equal(canApproveReview(review, { user_id: "assigned", is_workspace_admin: true }, ["reviewer"]), true);
  assert.equal(canApproveReview(review, { user_id: "another" }, ["data_owner"]), false);
  assert.equal(canApproveReview(review, { user_id: "assigned" }, ["reviewer"]), true);
  assert.equal(canApproveReview(review, null, []), false);
});
