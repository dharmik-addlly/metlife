import { reviewChatTurn, suggestedReviewAnswer } from "../src/Components/System/Lifecycle/reviewNoteAnswers.js";
import { reviewNoteContext } from "../src/Components/System/Lifecycle/requirementNotes.js";
import { reviewNoteGroups, supportsReviewNotes } from "../src/Components/System/Lifecycle/reviewNotes.js";
import { reviewStatus, reviewSubmission, stageReview } from "../src/Components/System/Lifecycle/stageReviewState.js";
import assert from "node:assert/strict";
import test from "node:test";
import { applyReviewAnswers, composeReviewReply, reviewCounts } from "../src/Components/System/Lifecycle/reviewNoteAnswers.js";

const groups = [{ title: "Open questions", notes: [{ label: "Question 1", text: "Who approves it?" }] }];
const record = { id: "answer", conversation_id: "thread", stage_key: "requirements", created_at: "2026-12-09T08:00:00Z",
  body: "Question 3 · Field mapping version 2\nWho approves it?\n\nResponse:\nThe Data Owner." };

test("Architecture holds approval until the published revision has resolved its questions", () => {
  const artifact = { artifact_id: "a", conversation_id: "t", requires_architecture_answers: true,
    approvals: [{ status: "pending", role: "technical_owner" }] };
  const view = { kind: "architecture_design", action: "architecture", stage: "solution_design" };
  const state = { current_stage: view.stage, artifacts: {} };
  const system = { currentUserRoles: ["technical_owner"] };
  const review = stageReview({ artifact, state, view, system, user: { user_id: "u" } });
  assert.equal(supportsReviewNotes(view.kind), true);
  const notes = reviewNoteGroups({ unresolved_inputs: ["Who approves it?", "Where is it hosted?", "Who approves it?"] }, view.kind);
  assert.deepEqual(notes[0].notes.map((note) => note.label), ["Question 1", "Question 2"]);
  assert.equal(review.answerArtifactId, "a");
  assert.equal(review.canApprove, false);
  assert.equal(reviewStatus(review, {}).label, "Architecture answers required");
  assert.equal(reviewSubmission(review, false, applyReviewAnswers(notes, [record]), true), null);
  const answered = applyReviewAnswers(notes, [record, { ...record, body: "Question 2 · Architecture version 1\nWhere is it hosted?\n\nResponse:\nA local server." }]);
  assert.equal(reviewSubmission(review, false, answered, false), null);
  assert.match(reviewSubmission(review, false, answered, true).comment, /architecture/i);
});

test("BRD sign-off status stays out of open questions without losing answers or application decisions", () => {
  const signoff = "Has the draft Todo_Application_BRD.docx received formal approval (name, date, and signature) from both the Business Owner and the Project Representative?";
  const items = [{ title: "Open questions", notes: [
    { label: "Question 1", text: signoff },
    { label: "Question 2", text: "Who approves task deletion?" },
    { label: "Question 3", text: "Should the app block publishing until the BRD is signed?" },
    { label: "Question 4", text: "Has the BRD been approved, and which fields must be stored?" },
    { label: "Question 5", text: "Formal approval (name, date, and signature) of the draft Business Requirements Document from both the Business Owner and the Project Representative is required to confirm agreement with the scope, capabilities, rules, and acceptance criteria." },
  ] }];
  const visible = applyReviewAnswers(items, []);
  assert.deepEqual(visible[0].notes.map((note) => note.label), ["Question 2", "Question 3", "Question 4"]);
  const history = applyReviewAnswers(items, [{ ...record, body: record.body.replace("Who approves it?", signoff) }]);
  assert.deepEqual(reviewCounts(history), { open: 3, answered: 1, notes: 0 });
});

test("stage questions keep the latest shared answer and leave unrelated questions open", () => {
  const rows = applyReviewAnswers([
    ...groups, { title: "Open questions", notes: [
      ...groups[0].notes, { label: "Question 2", text: "Who approves this exception?" },
    ] },
  ], [record, { ...record, body: record.body.replace("The Data Owner.", "An older answer.") }]);
  assert.equal(rows[0].notes[0].answer.text, "The Data Owner.");
  assert.equal(rows[1].notes[0].answer.text, "The Data Owner.");
  assert.equal(rows[1].notes[1].answer, undefined);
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

test("copies the proposed decision without owner reminders or reasoning", () => {
  const question = "When should a session end?";
  const decision = "Expire it after 30 minutes of inactivity.";
  const reply = "Question: " + question + "\nSuggested answer: " + decision;
  assert.equal(suggestedReviewAnswer(reply + "\nReason: Protect privacy.", question), decision);
  assert.equal(suggestedReviewAnswer(reply + " This is a suggestion for the owner to confirm, as it protects privacy.", question), decision);
  const condition = " Only apply this when the account is active.";
  assert.equal(suggestedReviewAnswer(reply + condition, question), decision + condition);
});
