import { reviewChatTurn, suggestedReviewAnswer } from "../../src/Components/System/Lifecycle/Shared/reviewNoteAnswers.js";
import { reviewNoteContext } from "../../src/Components/System/Lifecycle/Requirements/requirementNotes.js";
import { reviewNoteGroups, supportsReviewNotes } from "../../src/Components/System/Lifecycle/Shared/reviewNotes.js";
import { isStageFailure } from "../../src/Components/System/Lifecycle/Shared/stages.js";
import { approvalBlocker, architectureApprovalResolution, ARCHITECTURE_QUESTIONS_BLOCKER, reviewStatus, reviewSubmission, stageReview } from "../../src/Components/System/Lifecycle/Shared/stageReviewState.js";
import assert from "node:assert/strict";
import test from "node:test";
import { applyReviewAnswers, composeReviewReply, reviewCounts } from "../../src/Components/System/Lifecycle/Shared/reviewNoteAnswers.js";

const groups = [{ title: "Open questions", notes: [{ label: "Question 1", text: "Who approves it?" }] }];
const record = { id: "answer", conversation_id: "thread", stage_key: "requirements", created_at: "2026-12-09T08:00:00Z",
  body: "Question 3 · Field mapping version 2\nWho approves it?\n\nResponse:\nThe Data Owner." };

test("Context open items appear as decisions with their saved question identity", () => {
  const kind = "context_package";
  const conflict = "Unresolved conflict: Can a task have no deadline [TD-03]?";
  const citation = "[Conversation answer | 00000000-0000-4000-8000-000000000003]";
  const markdown = [
    "# Context Package", "", "## Tasks", "",
    "- **Supported:** The deadline must be in the future. [source 1]",
    "- **Assumption:** Use the project time zone.",
    `- **Open item:** ${conflict} [source 3] ${citation} [source 1] [source 2]`,
    "", "## Alerts", "", `- **Open item:** ${conflict} [source 1]`,
    "- **Open item:** What happens to alerts? [source 2]",
    "", "## Source register", "", `- Formal answer: ${citation}`,
  ].join("\r\n");
  assert.ok(supportsReviewNotes(kind));
  const decisions = reviewNoteGroups(markdown, kind);
  assert.equal(decisions.length, 1);
  assert.equal(decisions[0].title, "Open decisions");
  const [first, second] = decisions[0].notes;
  assert.deepEqual(decisions[0].notes.map((item) => item.text), [conflict, "What happens to alerts?"]);
  assert.equal(second.label, "Question 2");
  const context = reviewNoteContext([{ ...first, revision: 2, artifactTitle: "Context review" }]);
  assert.equal(context, `Question 1 · Context review version 2\n${conflict}\n\nResponse:\n`);
  const answered = applyReviewAnswers(decisions, [{ body: context + "Require a deadline." }]);
  assert.deepEqual(reviewCounts(answered), { open: 1, answered: 1, notes: 0 });
  const legacy = context.replace(conflict, conflict + " [source 1] [source 2]") + "Keep the deadline.";
  assert.equal(applyReviewAnswers(decisions, [{ body: legacy }])[0].notes[0].answer.text, "Keep the deadline.");
  const unrelated = legacy.replace("Context review", "Field mapping");
  assert.equal(reviewCounts(applyReviewAnswers(decisions, [{ body: unrelated }])).open, 2);
  assert.deepEqual(reviewNoteGroups("## Scope\n- **Supported:** Only tasks.", kind), []);
});

test("Context decisions preserve literal brackets and quoted text while dropping source references", () => {
  const source = "[Todo\\_rules.md | 00000000-0000-4000-8000-000000000003]";
  const [{ notes }] = reviewNoteGroups([
    "## Tasks", `- **Open item:** Use [source 1] in instructions? ${source} [source 2]`,
    `- **Open item:** Display the label &#x5B;source 1] ${source}`,
    "- **Open item:** None recorded",
  ].join("\n"), "context_package");
  assert.deepEqual(notes.map((note) => note.text), [
    "Use [source 1] in instructions?", "Display the label [source 1]",
  ]);
});

test("Approval requires the current project, revision, and complete review content", () => {
  const artifact = { artifact_id: "a", revision: 1 };
  const document = { artifactId: "a", kind: "requirement_baseline", systemId: "project",
    data: "## REQ-001 · Assign an owner" };
  const input = { artifact, kind: document.kind, systemId: "project", document };
  assert.equal(approvalBlocker(input), null);
  assert.match(approvalBlocker({ ...input, loading: true }), /loading/);
  for (const stale of [{ systemId: "other" }, { artifactId: "old" }, { kind: "test_case_baseline" }]) {
    assert.match(approvalBlocker({ ...input, document: { ...document, ...stale } }), /current version/);
  }
  assert.match(approvalBlocker({ ...input, document: { ...document, error: "Offline" } }), /Retry/);
  assert.match(approvalBlocker({ ...input, document: { ...document, data: "# Empty requirements" } }), /complete/);
  assert.match(approvalBlocker({ ...input, artifact: { ...artifact, review_incomplete: true } }), /recheck/);
});

test("Architecture only holds approval for real questions and only offers recheck after saved answers", () => {
  const artifact = { artifact_id: "a", revision: 2 };
  const kind = "architecture_design";
  const data = { views: [{ nodes: [{ node_id: "web" }] }], unresolved_inputs: [" ", "None recorded"] };
  const document = { artifactId: "a", kind, systemId: "project", data };
  const input = { artifact, kind, systemId: "project", document };
  assert.equal(approvalBlocker(input), null);
  data.unresolved_inputs.push(" Who approves it? ", "Who approves it?");
  assert.equal(approvalBlocker(input), ARCHITECTURE_QUESTIONS_BLOCKER);
  for (const state of [{ loading: true }, { error: true }, { answers: [] }]) {
    assert.equal(architectureApprovalResolution({ ...input, ...state }).canRecheck, false);
  }
  assert.equal(architectureApprovalResolution({ ...input, answers: [record] }).canRecheck, true);
  assert.equal(approvalBlocker(input), ARCHITECTURE_QUESTIONS_BLOCKER);
});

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

test("a pending test coverage hold permits revision and blocks approval", () => {
  const artifact = { artifact_id: "cases", conversation_id: "thread", test_approval_blocker: "Resolve blocked scenarios.",
    approvals: [{ status: "pending", role: "technical_owner" }] };
  const view = { kind: "test_case_baseline", action: "test_cases", stage: "test_cases" };
  const input = { artifact, view, state: { current_stage: view.stage, artifacts: {} },
    system: { currentUserRoles: ["technical_owner"] }, user: { user_id: "owner" } };
  const held = stageReview(input);
  const failed = { status: "failed", action: "decide_test_cases", conversation_id: "thread", message: held.testBlocker };
  assert.equal(isStageFailure(failed, null, held.testBlocker, "thread"), false);
  assert.equal(isStageFailure({ ...failed, action: "retry_current_step", message: "The workflow has no failed agent step to retry." }, null, held.testBlocker, "thread"), false);
  assert.equal(isStageFailure({ ...failed, message: "Revision failed." }, null, held.testBlocker, "thread"), true);
  assert.equal(held.canApprove, false);
  assert.equal(held.canDecide, true);
  assert.equal(reviewStatus(held, {}).label, "Required test coverage is blocked");
  assert.equal(stageReview({ ...input, artifact: { ...artifact, test_approval_blocker: null } }).canApprove, true);
});
