import assert from "node:assert/strict";
import test from "node:test";
import { applyReviewAnswers } from "../src/Components/System/Lifecycle/reviewNoteAnswers.js";

const groups = [{ title: "Open questions", notes: [{ label: "Question 1", text: "Who approves it?" }] }];
const record = { id: "answer", conversation_id: "thread", stage_key: "requirements", created_at: "2026-12-09T08:00:00Z",
  body: "Question 3 · Field mapping version 2\nWho approves it?\n\nResponse:\nThe Data Owner." };

test("links a saved matching answer to the exact message across stages", () => {
  const [{ notes: [{ answer }] }] = applyReviewAnswers(groups, [record]);
  assert.deepEqual(answer, { text: "The Data Owner.", savedAt: record.created_at, id: "answer", conversationId: "thread", stage: "requirements" });
});

test("keeps an unanswered question open, including an explicit unresolved reply", () => {
  const missing = applyReviewAnswers(groups, [record].map((item) => ({ ...item, body: item.body.replace("Who approves it?", "Who wrote it?") })));
  assert.equal(missing[0].notes[0].answer, undefined);
  const reopened = applyReviewAnswers(groups, [{ ...record, body: record.body.replace("The Data Owner.", "Not sure.") }, record]);
  assert.equal(reopened[0].notes[0].answer, undefined);
});
