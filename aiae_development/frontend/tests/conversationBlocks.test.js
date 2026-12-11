import { test } from "node:test";
import assert from "node:assert/strict";
import { conversationBlocks } from "../src/Components/System/Lifecycle/conversationBlocks.js";

test("long answers keep their headings and render Markdown rows as a table", () => {
  const blocks = conversationBlocks("## Lead handoff\n\n| Field | Notes |\n\n|---|---|\n\n| status | Waiting \\| Accepted |\n\n| owner | Adviser |\n\n2. Check the owner\n3. Review the status");
  assert.deepEqual(blocks, [
    { type: "heading", level: 2, text: "Lead handoff" },
    { type: "table", header: ["Field", "Notes"], rows: [["status", "Waiting | Accepted"], ["owner", "Adviser"]] },
    { type: "ordered", start: 2, items: ["Check the owner", "Review the status"] },
  ]);
});

test("diagram and streaming code are kept as inert blocks", () => {
  const content = "```mermaid\nerDiagram\nLEAD ||--o{ REVIEW\n```\n\nReady for review.\n\n```text\n<p>";
  assert.deepEqual(conversationBlocks(content), [
    { type: "code", language: "mermaid", lines: "erDiagram\nLEAD ||--o{ REVIEW" },
    { type: "paragraph", text: "Ready for review." },
    { type: "code", language: "text", lines: "<p>" },
  ]);
});

test("a suggested answer separates the question and answer while preserving its rationale", () => {
  const rationale = "Keep all reminders in one place.";
  const content = `Question: Which channels? Suggested answer: Use in-app notifications only.\n\n${rationale}`;
  assert.deepEqual(conversationBlocks(content), [
    { type: "suggestion", question: "Which channels?", answer: "Use in-app notifications only." },
    { type: "paragraph", text: rationale },
  ]);
  assert.deepEqual(conversationBlocks("**Question:** Which channels?\n\n**Suggested answer:** In-app only."), [
    { type: "suggestion", question: "Which channels?", answer: "In-app only." },
  ]);
  assert.deepEqual(conversationBlocks("Question: Which channels?\nSuggested answer:"), [
    { type: "paragraph", text: "Question: Which channels? Suggested answer:" },
  ]);
});
