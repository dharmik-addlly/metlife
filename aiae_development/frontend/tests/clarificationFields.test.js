import assert from "node:assert/strict";
import test from "node:test";
import {
  answerFromDraft, answerOptions, clarificationSourceFiles, readClarificationList,
  selectedOptions, toggleOption, updatedAnswer,
} from "../src/Components/System/Context/clarificationFields.js";

test("one choice replaces another and remains editable", () => {
  const q = { id: "a", ...answerOptions({ question_answer_mode: "single_choice", suggested_answers_text: "One record\nAll records" }) };
  const draft = toggleOption(q, "One record", "All records");
  assert.equal(draft, "All records");
  assert.deepEqual(answerFromDraft(q, draft), { question_id: "a", selected_answers: ["All records"] });
  assert.equal(toggleOption(q, draft, "All records"), "");
  assert.deepEqual(answerFromDraft(q, "One record\nAll records"), { question_id: "a", custom_answer: "One record\nAll records" });
  assert.deepEqual(answerFromDraft(q, "Not sure"), { question_id: "a", not_sure: true });
});

test("multiple selections submit together and a custom edit keeps all written detail", () => {
  const q = { id: "b", ...answerOptions({ answer_mode: "multiple_choice", suggested_answers: ["Email", "Phone"] }) };
  const draft = toggleOption(q, "Phone", "Email");
  assert.deepEqual(answerFromDraft(q, draft), { question_id: "b", selected_answers: ["Email", "Phone"] });
  assert.equal(updatedAnswer(q, draft, "Email\nPhone"), null);
  assert.equal(toggleOption(q, draft, "Phone"), "Email");
  const custom = draft + " by request";
  assert.deepEqual(selectedOptions(q, custom), []);
  assert.deepEqual(updatedAnswer(q, custom, draft), { question_id: "b", custom_answer: custom });
});

test("legacy, free text and incomplete options keep a normal text field", () => {
  for (const message of [{}, { answer_mode: "free_text", suggested_answers: ["A", "B"] },
    { answer_mode: "single_choice", suggested_answers: ["A", "A"] }]) {
    assert.deepEqual(answerOptions(message).options, []);
  }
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
  assert.deepEqual(clarificationSourceFiles([
    `[Section 6 | ${first.artifactId}]`,
    `[Table 2 | ${first.artifactId}]`,
    `[Policies.pdf | ${second.artifactId}]`,
    "[Unknown | cccccccc-cccc-cccc-cccc-cccccccccccc]",
  ], [first, second]), [first, second]);
});

test("edits saved choice answers as text and only submits changes", () => {
  const question = { id: "question-1" };
  const saved = "Email\nIn-app";
  assert.equal(updatedAnswer(question, saved, saved), null);
  assert.equal(updatedAnswer(question, "not sure", "Not sure"), null);
  assert.deepEqual(updatedAnswer(question, "Email only", saved), { question_id: "question-1", custom_answer: "Email only" });
  assert.deepEqual(updatedAnswer(question, "Not sure", saved), { question_id: "question-1", not_sure: true });
});
