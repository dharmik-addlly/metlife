import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = fileURLToPath(new URL("../dist", import.meta.url));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${project}`;
const questions = [
  "What time window should the dashboard use for tasks due soon?",
  "Which roles can archive a task?",
];
const plainAnswer = "Show tasks due within the next three calendar days.";
const directAnswer = "Only managers can archive a task.";

test("review questions can be answered in place without duplicate attachments", async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  try {
    page.setDefaultTimeout(8000);
    page.on("pageerror", (error) => errors.push(error.message));
    const stages = Object.fromEntries(["context_package", "requirement_baseline", "data_source_catalog", "data_mapping_feasibility"].map(
      (kind) => [kind, { artifact_id: kind, revision: 1, conversation_id: `${kind}-thread`,
        approvals: [{ role: "data_owner", approver_id: "reviewer", status: kind === "data_mapping_feasibility" ? "pending" : "approved" }] }],
    ));
    const thread = "review-thread";
    const answers = [];
    const messages = [];
    const commands = [];
    const runs = new Map();
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const path = decodeURIComponent(url.pathname);
        const file = path.startsWith("/assets/") || path.endsWith(".png")
          ? resolve(dist, `.${path}`) : resolve(dist, "index.html");
        assert.ok(file.startsWith(dist + sep));
        return route.fulfill({ path: file });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: {
        id: "reviewer", user_id: "reviewer", name: "Project Owner", is_workspace_admin: true,
      } });
      if (api === base) return json({ id: project, display_name: "Question review", status: "active",
        current_stage: "data_design", current_user_roles: ["business_owner", "data_owner", "technical_owner"],
        working_version_id: "working", review_gate_roles: { data_mapping: ["data_owner"] },
        review_gate_approvers: { data_mapping: ["reviewer"] },
      });
      if (api === `${base}/lifecycle`) return json({ artifacts: stages, runs: [], current_stage: "data_design" });
      if (api.endsWith("/versions")) {
        const artifact = stages[api.split("/").at(-2)];
        return json(artifact ? [artifact] : []);
      }
      if (api.endsWith("/artifacts/data_mapping_feasibility/content")) return json({
        mappings: [], target_entities: [], unresolved_questions: questions, assumptions: ["The project uses a single time zone."],
      });
      if (api.endsWith("/artifacts/data_source_catalog/content")) return json({ sources: [] });
      if (api.endsWith("/review-answers")) return json(answers);
      if (api === `${base}/review-questions`) return json({
        answers, unavailable: [], clarification: [],
        groups: [
          { artifact_id: "data_mapping_feasibility", kind: "data_mapping_feasibility", stage: "data_design",
            title: "Field mapping", revision: 1, notes: questions.map((text, index) =>
              ({ id: `question:${index + 1}`, label: `Question ${index + 1}`, text })) },
          { artifact_id: "requirement_baseline", kind: "requirement_baseline", stage: "requirements",
            title: "Business requirements", revision: 1, notes: [
              { id: "question:1", label: "Question 1", text: questions[0] },
            ] },
          { artifact_id: "data_source_catalog", kind: "data_source_catalog", stage: "data_design",
            title: "Data sources", revision: 1, notes: [
              { id: "question:1", label: "Question 1", text: "Which workbook supplies consent?" },
            ] },
        ],
      });
      if (api === `${base}/conversations/${thread}`) return json({
        id: thread, view_key: "project-conversation:data_mapping_feasibility", status: "open",
        stage_key: "data_design", system_version_id: "working", messages: { items: messages, total: messages.length },
      });
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        const command = request.postDataJSON();
        commands.push(command);
        const run = { id: `run-${commands.length}`, status: "completed", conversation_id: thread, action: "chat" };
        runs.set(run.id, run);
        const message = { id: `user-${commands.length}`, sender_type: "user", body: command.message };
        const inferred = command.review_artifact_id === "data_mapping_feasibility" && command.message === directAnswer;
        const recorded = inferred
          ? `Question 2 · Field mapping version 1\n${questions[1]}\n\nResponse:\n${command.message}`
          : command.review_intent === "answer" ? message.body.replace("Discussion:", "Response:") : null;
        messages.push(message, { id: `reply-${commands.length}`, sender_type: "agent", reply_to_message_id: message.id,
          body: command.review_intent === "suggest"
            ? `Question: ${questions[0]} Suggested answer: ${plainAnswer} Reason: This gives staff time to act.\n\nSources: [BRD.docx | source-id]`
            : recorded ? "Answer saved." : `Question: ${questions[1]} Suggested answer: ${directAnswer}\n\nManagers own the archive review.` });
        if (recorded) answers.unshift({ id: message.id, conversation_id: thread, stage_key: "data_design", body: recorded });
        return json(run);
      }
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api.startsWith(`${base}/agent-runs/`)) return json(runs.get(api.split("/").at(-1)));
      return json({ items: [], total: 0 });
    });

    await page.goto(origin + base + "/data/mapping");
    await page.getByRole("button", { name: /open questions/i }).click();
    const pane = page.getByRole("complementary", { name: "Conversation about Question review" });
    await pane.getByRole("heading", { name: "Open questions" }).waitFor();
    assert.equal(await pane.getByRole("button", { name: "Questions (2)" }).getAttribute("aria-pressed"), "true");
    await pane.getByRole("button", { name: questions[0] }).click();
    const answer = pane.getByRole("textbox", { name: "Your answer" });
    await answer.waitFor();
    assert.equal(await pane.getByText("No messages yet").isVisible(), false);
    assert.equal(await pane.getByRole("list", { name: "Attached review notes" }).isVisible(), false);
    assert.equal(await pane.getByRole("link", { name: "Field mapping · Version 1" }).getAttribute("href"), `${base}/data/mapping?version=1`);
    await pane.getByRole("button", { name: "Ask AIAE" }).click();
    const useSuggestion = pane.getByRole("button", { name: "Use suggestion" });
    await useSuggestion.waitFor();
    if (process.env.AIAE_QUESTIONS_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_QUESTIONS_SCREENSHOT_DIR, "aiae-questions-desktop.png") });
    }
    await useSuggestion.click();
    await pane.getByText("Suggestion added. Review it before saving.").waitFor();
    assert.equal(await useSuggestion.count(), 0);
    assert.equal(await answer.inputValue(), plainAnswer);
    assert.equal(answers.length, 0);
    assert.equal(commands.length, 1);
    await pane.getByRole("button", { name: "Save answer" }).click();
    await pane.getByText("Answer saved. Next question is ready.").waitFor();
    await pane.getByRole("button", { name: "Questions (1)" }).waitFor();
    assert.equal(await pane.getByRole("button", { name: questions[1] }).getAttribute("aria-expanded"), "true");
    await pane.getByText("Answered (1)", { exact: true }).click();
    await pane.getByText(plainAnswer, { exact: true }).filter({ visible: true }).waitFor();
    assert.deepEqual(commands.map((command) => command.review_intent), ["suggest", "answer"]);
    assert.match(answers[0].body, /Response:\nShow tasks due within the next three calendar days\./);
    assert.equal(await pane.getByRole("button", { name: "Answer in chat" }).count(), 0);
    await pane.getByRole("button", { name: "Chat", exact: true }).click();
    const chatInput = pane.getByRole("textbox", { name: "Ask AIAE about this system" });
    const longMessage = "Review these rules.\n" + "承認の流れ\n".repeat(2000) + "Who should archive tasks?";
    assert.equal(await chatInput.getAttribute("maxlength"), null);
    await chatInput.fill(longMessage);
    assert.equal(await chatInput.inputValue(), longMessage);
    await pane.getByRole("button", { name: "Send", exact: true }).click();
    await pane.getByText("Suggested answer", { exact: true }).waitFor();
    await pane.getByText(directAnswer, { exact: true }).waitFor();
    await pane.getByText("Managers own the archive review.", { exact: true }).waitFor();
    assert.equal(commands[2].message, longMessage);
    assert.equal(await pane.getByRole("button", { name: "Questions (1)" }).count(), 1);
    await pane.getByRole("button", { name: "Send", exact: true }).waitFor();
    await chatInput.fill(directAnswer);
    const compact = (await pane.boundingBox()).width;
    await pane.getByRole("button", { name: "Expand conversation" }).click();
    assert.ok((await pane.boundingBox()).width > compact + 120);
    assert.equal(await chatInput.inputValue(), directAnswer);
    const content = page.locator(".dock-content");
    const [mainBox, chatBox] = await Promise.all([content.boundingBox(), pane.boundingBox()]);
    assert.ok(mainBox.x + mainBox.width <= chatBox.x + 1);
    if (process.env.AIAE_QUESTIONS_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_QUESTIONS_SCREENSHOT_DIR, "aiae-conversation-wide.png") });
    }
    await page.keyboard.press("Escape");
    await pane.getByRole("button", { name: "Expand conversation" }).waitFor();
    assert.equal((await pane.boundingBox()).width, compact);
    assert.equal(await chatInput.inputValue(), directAnswer);
    await pane.getByRole("button", { name: "Send", exact: true }).click();
    await pane.getByRole("button", { name: "Questions", exact: true }).waitFor();
    assert.equal(commands[3].review_intent, undefined);
    assert.equal(commands[3].review_artifact_id, "data_mapping_feasibility");
    assert.equal(commands[3].message, directAnswer);
    await pane.getByRole("button", { name: "Questions", exact: true }).click();
    await pane.getByText("No open questions for this version.").waitFor();
    await pane.getByText("Answered (2)", { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 700 });
    assert.ok(await pane.evaluate((el) => el.scrollWidth <= el.clientWidth));
    assert.equal(await pane.getByRole("button", { name: "Expand conversation" }).isVisible(), false);
    if (process.env.AIAE_QUESTIONS_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_QUESTIONS_SCREENSHOT_DIR, "aiae-questions-mobile.png") });
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${origin}${base}/context/clarification`);
    await page.getByRole("button", { name: "Project questions" }).click();
    await page.getByRole("heading", { name: "Open questions (1)" }).waitFor();
    await page.getByText("Answered (2)", { exact: true }).click();
    await page.getByRole("button", { name: "Business requirements · Version 1" }).waitFor();
    await page.getByRole("button", { name: "Data sources · Version 1" }).click();
    await pane.getByRole("link", { name: "Data sources · Version 1" }).waitFor();
    const sourceAnswer = pane.getByRole("textbox", { name: "Your answer" });
    await sourceAnswer.fill("Use the synthetic consent workbook.");
    await pane.getByRole("button", { name: "Save answer" }).click();
    await pane.getByRole("status").filter({ hasText: "Answer saved." }).waitFor();
    assert.equal(commands.at(-1).review_artifact_id, "data_source_catalog");
    assert.equal(commands.at(-1).section_kind, "data_source_catalog");
    assert.deepEqual(errors, []);
  } catch (error) {
    console.info(errors, page.url(), (await page.locator("body").innerText()).slice(0, 1600));
    throw error;
  } finally {
    await browser.close();
  }
});
