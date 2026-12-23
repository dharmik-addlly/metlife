import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import { Linter } from "eslint";

// Existing functions above 50 may shrink. New functions use the default limit.
const limits = new Map([
  ["Components/Layout/PageHeader.jsx:PageHeader", 52],
  ["Components/Layout/SystemLayout.jsx:SystemLayoutContent", 212],
  ["Components/NotificationBell.jsx:NotificationBell", 57],
  ["Components/System/Build/LiveBuildTasks.jsx:LiveBuildTasks", 64],
  ["Components/System/CodeEditor/CodeEditor.jsx:CodeEditor", 82],
  ["Components/System/Context/ClarificationQuestions.jsx:ClarificationQuestionsContent", 135],
  ["Components/System/ConversationPanel.jsx:ConversationPanel", 182],
  ["Components/System/ConversationPanel.jsx:ChatChangeStatus", 95],
  ["Components/System/ConversationReviewNotes.jsx:ConversationReviewNotes", 51],
  ["Components/System/Lifecycle/LifecycleStage.jsx:LifecycleStage", 402],
  ["Components/System/Lifecycle/ReviewDocument.jsx:ReviewTable", 60],
  ["Components/System/SystemSettings.jsx:SystemSettings", 97],
  ["features/notifications/workflowFeedback.js:followRun", 52],
  ["util/Dropdown.jsx:Dropdown", 54],
]);

test("production functions stay within complexity limits", () => {
  const src = fileURLToPath(new URL("../src/", import.meta.url));
  const linter = new Linter();
  const config = {
    languageOptions: { parserOptions: { ecmaFeatures: { jsx: true } } },
    rules: { complexity: ["error", 50] },
  };
  const violations = [];
  for (const file of readdirSync(src, { recursive: true })) {
    if (!/\.jsx?$/.test(file)) continue;
    const source = readFileSync(join(src, file), "utf8");
    for (const { message, line } of linter.verify(source, config)) {
      const key = file.replaceAll("\\", "/") + ":" + message.match(/'([^']+)'/)?.[1];
      const score = Number(message.match(/complexity of (\d+)/)?.[1]);
      if (score <= (limits.get(key) ?? 50)) continue;
      violations.push(file + ":" + line + " " + message);
    }
  }
  assert.deepEqual(violations, []);
});
