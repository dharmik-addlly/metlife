import { reviewChatTurn, suggestedReviewAnswer } from "../src/Components/System/Lifecycle/reviewNoteAnswers.js";
import { reviewNoteContext } from "../src/Components/System/Lifecycle/requirementNotes.js";
import assert from "node:assert/strict";
import test from "node:test";
import { applyReviewAnswers, composeReviewReply, projectQuestionRows, reviewCounts } from "../src/Components/System/Lifecycle/reviewNoteAnswers.js";

const groups = [{ title: "Open questions", notes: [{ label: "Question 1", text: "Who approves it?" }] }];
const record = { id: "answer", conversation_id: "thread", stage_key: "requirements", created_at: "2026-12-09T08:00:00Z",
  body: "Question 3 · Field mapping version 2\nWho approves it?\n\nResponse:\nThe Data Owner." };

test("project questions merge identical items and retain stage links and the latest answer", () => {
  const notes = [{ id: "q1", label: "Question 1", text: "Who approves it?" }];
  const rows = projectQuestionRows([
    { artifact_id: "mapping", kind: "data_mapping_feasibility", notes },
    { artifact_id: "flow", kind: "data_flow_design", notes: [
      ...notes, { id: "q2", label: "Question 2", text: "Who approves this exception?" },
    ] },
  ], [record, { ...record, body: record.body.replace("The Data Owner.", "An older answer.") }]);
  assert.equal(rows.length, 2);
  assert.deepEqual(rows[0].sources.map((source) => source.artifact_id), ["mapping", "flow"]);
  assert.equal(rows[0].answer.text, "The Data Owner.");
  assert.equal(rows[1].answer, undefined);
});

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

test("a Business requirements chat answer closes the question and links to the saved reply", () => {
  const body = record.body.replace("Field mapping version 2", "Business requirements version 1");
  const [{ notes: [note] }] = applyReviewAnswers(groups, [{ ...record, body }]);
  assert.equal(note.answer?.text, "The Data Owner.");
  assert.equal(note.answer?.conversationId, "thread");
});

test("attached chat preserves the actual reply until the server records the decision", () => {
  const context = reviewNoteContext([{ ...groups[0].notes[0], revision: 1 }]);
  for (const text of ["use it", "yep go with your suggestion", "suggest anything", "why?", "3 days"]) {
    const body = composeReviewReply(context, text);
    assert.equal(body, "Question 1 · Requirements version 1\nWho approves it?\n\nDiscussion:\n" + text);
    assert.equal(applyReviewAnswers(groups, [{ body }])[0].notes[0].answer, undefined);
    assert.equal(composeReviewReply("", text), text);
  }
});

test("counts actionable questions separately from notes in the reviewed version", () => {
  const question = groups[0].notes[0];
  const items = [{ notes: [
    question, { ...question, label: "Question 2", text: "Who archives tasks?" },
    { label: "Clarification 1", text: "Role permissions await a decision." },
  ] }];
  assert.deepEqual(reviewCounts(applyReviewAnswers(items, [record])), { open: 1, answered: 1, notes: 1 });
});

test("a suggestion is usable only for its exact attached question", () => {
  const reply = "Question: When  are tasks due soon?\nSuggested answer: Use three calendar days.";
  assert.equal(suggestedReviewAnswer(reply, "When are tasks due soon?"), "Use three calendar days.");
  assert.equal(suggestedReviewAnswer(reply, "Who can archive a task?"), "");
  assert.equal(suggestedReviewAnswer("Use three calendar days.", "When are tasks due soon?"), "");
});

test("inline suggestions copy only the answer for the selected question", () => {
  const question = "Formal sign-off on the BRD (Version 1.0) is pending.";
  const answer = "Keep sign-off pending until the owner confirms.";
  const reply = "Question: " + question + " Suggested answer: " + answer +
    " Reason: The approval fields are blank.\n\nSources: [BRD.docx | source-id]";
  assert.equal(suggestedReviewAnswer(reply, question), answer);
  assert.equal(suggestedReviewAnswer(reply, "Who can approve?"), "");
  assert.equal(suggestedReviewAnswer(reply + "\n\n" + reply, question), "");
  const sourceAnswer = "Use this data source: the approved workbook.";
  assert.equal(suggestedReviewAnswer("Question: Which file? Suggested answer: " + sourceAnswer +
    " Sources: [BRD.docx | source-id]", "Which file?"), sourceAnswer);
  assert.equal(suggestedReviewAnswer("**Question:** " + question + "\r\n\r\n**Suggested answer:** " + answer +
    "\r\nReason: Pending confirmation.", question), answer);
});

test("review-linked chat shows only the user's text with a separate question reference", () => {
  assert.deepEqual(reviewChatTurn(record.body), {
    heading: "Question 3 · Field mapping version 2", question: "Who approves it?", text: "The Data Owner.",
  });
  assert.equal(reviewChatTurn("Discussion:\nWhat is mapped?"), null);
  assert.equal(reviewChatTurn(record.body.replace("Who approves it?", "Who approves it?\n\nQuestion 4 · Field mapping version 2\nWho runs review?")), null);
});
