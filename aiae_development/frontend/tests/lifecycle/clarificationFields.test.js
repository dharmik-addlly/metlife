import assert from "node:assert/strict";
import test from "node:test";
import {
  answerFromDraft, answerOptions, clarificationEvidence, clarificationSourceFiles, readClarificationList,
  editableDraft, fillRecommendations, toggleChoiceDraft, updatedAnswer,
} from "../../src/Components/System/Lifecycle/Requirements/clarificationFields.js";

test("recommendations fill only blank fields and preserve custom answers", () => {
  const choice = { answer_mode: "single_choice", suggested_answers: ["A", "B"], recommended_answer: "B" };
  const questions = [
    { id: "a", ...answerOptions(choice) },
    { id: "b", ...answerOptions({ answer_mode: "free_text", recommended_answer: "24 hours" }) },
    { id: "c", ...answerOptions({ ...choice, recommended_answer: "C" }) },
    { id: "d", ...answerOptions(choice) },
  ];
  const drafts = { a: "A", b: " ", d: "Not sure" };
  const filled = fillRecommendations(questions, drafts);
  assert.deepEqual(filled, { a: "A", b: "24 hours", d: "Not sure" });
  assert.equal(drafts.b, " ");
  assert.deepEqual(answerFromDraft(questions[1], filled.b), { question_id: "b", custom_answer: "24 hours" });
});

test("one choice replaces another and remains editable", () => {
  const q = { id: "a", ...answerOptions({ question_answer_mode: "single_choice", suggested_answers_text: "One record\nAll records" }) };
  const draft = toggleChoiceDraft(q, editableDraft(q, "One record"), "All records");
  assert.deepEqual(draft.choices, ["All records"]);
  assert.deepEqual(answerFromDraft(q, draft), { question_id: "a", selected_answers: ["All records"] });
  assert.equal(toggleChoiceDraft(q, draft, "All records"), "");
  assert.deepEqual(answerFromDraft(q, "One record\nAll records"), { question_id: "a", custom_answer: "One record\nAll records" });
  assert.deepEqual(answerFromDraft(q, "Not sure"), { question_id: "a", not_sure: true });
});

test("multiple selections submit together and a custom edit keeps all written detail", () => {
  const q = { id: "b", ...answerOptions({ answer_mode: "multiple_choice", suggested_answers: ["Email", "Phone"] }) };
  const draft = toggleChoiceDraft(q, editableDraft(q, "Phone"), "Email");
  assert.deepEqual(answerFromDraft(q, draft), { question_id: "b", selected_answers: ["Email", "Phone"] });
  assert.equal(updatedAnswer(q, draft, "Email\nPhone"), null);
  assert.deepEqual(toggleChoiceDraft(q, draft, "Phone").choices, ["Email"]);
  const custom = "Email by request";
  assert.deepEqual(updatedAnswer(q, custom, "Email\nPhone"), { question_id: "b", custom_answer: custom });
  assert.deepEqual(answerFromDraft(q, "Email"), { question_id: "b", custom_answer: "Email" });
});

test("legacy, free text and incomplete options keep a normal text field", () => {
  for (const message of [{}, { answer_mode: "free_text", suggested_answers: ["A", "B"] },
    { answer_mode: "single_choice", suggested_answers: ["A", "A"] }]) {
    assert.deepEqual(answerOptions(message).options, []);
  }
});

test("keeps role conditions when selecting, editing, saving and reopening an answer", () => {
  const q = { id: "roles", options: ["Manager", "Operator"], multiple: true };
  const note = "Assigned records only.\nCheck on save.";
  const first = toggleChoiceDraft(q, note, "Operator");
  const both = toggleChoiceDraft(q, first, "Manager");
  assert.deepEqual(answerFromDraft(q, both), { question_id: "roles", selected_answers: ["Manager", "Operator"], selection_condition: note });
  const saved = "Manager\nOperator\n\nCondition: " + note;
  assert.deepEqual(editableDraft(q, saved), both);
  assert.equal(updatedAnswer(q, both, saved), null);
  assert.equal(toggleChoiceDraft(q, first, "Operator"), note);
  assert.deepEqual(answerFromDraft(q, { ...first, condition: " " }), { question_id: "roles", selected_answers: ["Operator"] });
});

test("reads newline references and preserves compatibility with arrays", () => {
  assert.deepEqual(readClarificationList("Section 6: Business Rules\r\nTable 3: FR-02"), ["Section 6: Business Rules", "Table 3: FR-02"]);
  assert.deepEqual(readClarificationList("Email\nIn-app\nEmail"), ["Email", "In-app"]);
  assert.deepEqual(readClarificationList('["Legacy JSON choice"]'), ["Legacy JSON choice"]);
  assert.deepEqual(readClarificationList("", ["Structured choice"]), ["Structured choice"]);
});

test("sends written answers or marks the decision as unresolved", () => {
  const question = { id: "question-1" };
  assert.deepEqual(answerFromDraft(question, "  Teams  "), { question_id: "question-1", custom_answer: "Teams" });
  assert.deepEqual(answerFromDraft(question, " not sure "), { question_id: "question-1", not_sure: true });
  assert.equal(answerFromDraft(question, "  "), null);
  assert.equal(answerFromDraft(question, undefined), null);
});

test("shows one citation for multiple references to the same document", () => {
  const first = { artifactId: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa", name: "Requirements.docx" };
  const second = { artifactId: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb", name: "Policies.pdf", uploadedAt: "2026-12-08T00:00:00Z" };
  assert.deepEqual(clarificationSourceFiles(["Section 6", "Table 2"], [first]), [first]);
  assert.deepEqual(clarificationSourceFiles(["Section 6"], [first, second]), []);
  assert.deepEqual(clarificationSourceFiles(["Section 6"], [first, second], "2026-12-07T00:00:00Z"), [first]);
  assert.deepEqual(clarificationSourceFiles([`Requirements.docx | ${first.artifactId}`], [first, second]), [first]);
  assert.deepEqual(clarificationSourceFiles([`Policies.pdf | ${second.artifactId}`], [first, second], "2026-12-07T00:00:00Z"), []);
  assert.deepEqual(clarificationSourceFiles([`Requirements.docx | ${second.artifactId}`], [first]), []);
  assert.deepEqual(clarificationSourceFiles([
    `[Section 6 | ${first.artifactId}]`,
    `[Table 2 | ${first.artifactId}]`,
    `[Policies.pdf | ${second.artifactId}]`,
    "[Unknown | cccccccc-cccc-cccc-cccc-cccccccccccc]",
  ], [first, second]), [first, second]);
});

test("same-name documents require an exact citation even when other references are unavailable", () => {
  const first = { artifactId: "0de40ebb-09cb-4185-93dd-ce111265b8e2", name: "requirements.txt" };
  const second = { artifactId: "034fa024-0fce-4400-9882-a98c5f9de468", name: first.name };
  const files = [first, second];
  assert.deepEqual(clarificationSourceFiles([first.name], files), []);
  assert.deepEqual(clarificationSourceFiles([first.name], [first]), [first]);
  assert.deepEqual(clarificationSourceFiles([
    `[${second.name} | ${second.artifactId.toUpperCase()}]`,
    "requirements.txt | 158b0859-516b-4528-b551-d09ba9ab0cc4",
    "https://example.com/requirements.txt",
    `${second.name} | ${second.artifactId}`,
  ], files), [second]);
});

test("a citation opens the exact saved reply across batches and revisions", () => {
  const question = { message_kind: "clarification_question", id: "question", question_batch_id: "a",
    sequence_no: 1, question_topic: "Archive scope", body: "Who can archive?" };
  const second = { ...question, id: "second", question_batch_id: "b", sequence_no: 5,
    question_topic: null, body: "What counts as due soon?" };
  const answer = { message_kind: "clarification_answer", id: "old", body: "Manager",
    reply_to_message_id: "question", question_batch_id: "a" };
  const updated = { ...answer, id: "new", body: "Team manager" };
  const replies = clarificationEvidence([second, updated, answer, question,
    { ...answer, id: "wrong", question_batch_id: "b" },
    { ...answer, id: "missing", reply_to_message_id: "unknown" },
    { ...answer, id: "followup", reply_to_message_id: "second", question_batch_id: "b", body: "24 hours" },
  ]);
  assert.equal(replies.size, 3);
  assert.deepEqual(replies.get("old"), { question, answer, label: "Q1 · Archive scope" });
  assert.equal(replies.get("new").answer.body, "Team manager");
  assert.equal(replies.get("followup").label, "Q2 · What counts as due soon?");
});

test("edits saved choice answers as text and only submits changes", () => {
  const question = { id: "question-1" };
  const saved = "Email\nIn-app";
  assert.equal(updatedAnswer(question, saved, saved), null);
  assert.equal(updatedAnswer(question, "not sure", "Not sure"), null);
  assert.deepEqual(updatedAnswer(question, "Email only", saved), { question_id: "question-1", custom_answer: "Email only" });
  assert.deepEqual(updatedAnswer(question, "Not sure", saved), { question_id: "question-1", not_sure: true });
});
