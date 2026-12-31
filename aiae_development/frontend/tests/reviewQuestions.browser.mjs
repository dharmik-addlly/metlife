import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${project}`;
const questions = [
  "What time window should the dashboard use for tasks due soon?",
  "Which roles can archive a task?",
  "Which time zone should the dashboard use?",
];
const plainAnswer = "Show tasks due within the next three calendar days.";
const directAnswer = "Only managers can archive a task.";

test("Data flow change requests upload, remove and send only the chosen files", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1366, height: 860 } });
    page.setDefaultTimeout(5000);
    const artifacts = Object.fromEntries(["context_package", "requirement_baseline", "data_source_catalog",
      "data_mapping_feasibility", "data_flow_design"].map((kind) => [kind, {
      artifact_id: kind, revision: 1, conversation_id: "design-thread",
      approvals: [{ role: "data_owner", status: kind === "data_flow_design" ? "pending" : "approved" }],
    }]));
    const commands = [];
    const retryKeys = [];
    let uploads = 0;
    let canUpload = true;
    const pending = Promise.withResolvers();
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const path = resolve(dist, url.pathname.startsWith("/assets/") ? "." + url.pathname : "index.html");
        assert.ok(path.startsWith(dist + sep));
        return route.fulfill({ path });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { user_id: "owner", is_workspace_admin: true } });
      if (api === base) return json({ id: project, display_name: "Flow", status: "active", current_stage: "data_design",
        working_version_id: "working", current_user_roles: ["data_owner"],
        review_gate_roles: { data_flow: ["data_owner"], context: canUpload ? ["data_owner"] : [] } });
      if (api === base + "/lifecycle") return json({ artifacts, runs: [], current_stage: "data_design" });
      if (api.endsWith("/data-flows/data_flow_design/review")) return json({ start_step_id: "STEP-001",
        scenario_paths: [{ scenario_id: "REQ-001-SC-01", trigger_step_id: "STEP-001", result_step_ids: ["STEP-001"] }],
        steps: [{ step_id: "STEP-001", name: "Save the record", kind: "outcome", transitions: [] }] });
      if (api === base + "/artifacts" && request.method() === "POST") {
        uploads++;
        if (uploads === 1) await pending.promise;
        const name = uploads === 1 ? "old.txt" : "flow.txt";
        assert.ok(request.postDataBuffer().includes(Buffer.from(name)));
        return json({ id: "file-" + uploads, original_filename: name });
      }
      if (api === base + "/agent-runs" && request.method() === "POST") {
        commands.push(request.postDataJSON());
        retryKeys.push(await request.headerValue("idempotency-key"));
        if (commands.length === 1) return route.fulfill({ status: 409, json: { detail: "Please retry." } });
        return json({ id: "request", status: "queued", action: "chat" });
      }
      if (api.endsWith("/agent-runs/request")) return json({ id: "request", status: "queued", action: "chat" });
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
      return json([]);
    });
    const open = async () => {
      await page.goto(origin + base + "/data/flow");
      await page.getByRole("button", { name: "Request changes", exact: true }).click();
    };
    const composerHeight = async () => {
      const button = page.getByRole("button", { name: "Attach a file" });
      return button.evaluate((clip) => {
        const row = clip.parentElement;
        const bounds = row.getBoundingClientRect();
        const icon = clip.getBoundingClientRect();
        return { height: bounds.height, top: icon.top - bounds.top, bottom: bounds.bottom - icon.bottom };
      });
    };
    await page.goto(origin + base + "/data/flow");
    await page.getByRole("button", { name: "Conversation", exact: true }).click();
    const chat = await composerHeight();
    assert.equal(chat.top, chat.bottom);
    await open();
    const form = page.getByLabel("Linked change request");
    const attach = form.getByRole("button", { name: "Attach a file" });
    const send = form.getByRole("button", { name: "Send change request" });
    assert.deepEqual(await composerHeight(), chat);
    const draft = form.getByPlaceholder("Describe the change…");
    await draft.fill("First line\nSecond line");
    assert.ok((await composerHeight()).height > chat.height);
    await draft.fill("Add the fallback path.");
    assert.deepEqual(await composerHeight(), chat);
    const pick = async (name) => {
      const picker = page.waitForEvent("filechooser", { timeout: 5000 });
      await attach.click();
      await (await picker).setFiles({ name, mimeType: "text/plain", buffer: Buffer.from("Route to review.") });
    };
    assert.equal(await attach.count(), 1);
    await pick("blocked.exe");
    await form.getByRole("alert").filter({ hasText: "not accepted" }).waitFor();
    assert.ok(await send.isDisabled());
    await form.getByRole("button", { name: "Dismiss" }).click();
    await pick("old.txt");
    await form.getByText("Uploading…").waitFor();
    assert.ok(await send.isDisabled());
    await form.getByPlaceholder("Describe the change…").press("Enter");
    assert.equal(commands.length, 0);
    pending.resolve();
    await form.getByRole("button", { name: "Remove old.txt from this message" }).click();
    await pick("flow.txt");
    await form.getByText("flow.txt", { exact: true }).waitFor();
    await send.click();
    await form.getByRole("alert").waitFor();
    assert.ok(await form.getByText("flow.txt", { exact: true }).isVisible());
    await send.click();
    await form.waitFor({ state: "hidden" });
    assert.equal(commands.length, 2);
    assert.deepEqual(commands[1], commands[0]);
    assert.ok(retryKeys[0]);
    assert.equal(retryKeys[1], retryKeys[0]);
    assert.equal(commands[0].section_kind, "data_flow_design");
    assert.equal(commands[0].message, "Request changes to Data flow: Add the fallback path.");
    assert.deepEqual(commands[0].artifact_ids, ["file-2"]);
    canUpload = false;
    await open();
    assert.ok(await attach.isDisabled());
    await form.getByText(/Only.*Context reviewer/).waitFor();
    assert.equal(uploads, 2);
    await page.goto(origin + base + "/data/flow");
    await page.getByRole("button", { name: "Choose item to change" }).click();
    await page.getByRole("menuitem", { name: "REQ-001-SC-01" }).click();
    await form.getByPlaceholder("Describe the change…").fill("Rename the saved outcome.");
    const submitted = page.waitForRequest((r) => r.method() === "POST" && r.url().endsWith("/agent-runs"));
    await send.click();
    const scoped = (await submitted).postDataJSON();
    assert.equal(scoped.action, "decide_data_design");
    assert.equal(scoped.artifact_id, "data_flow_design");
    assert.equal(scoped.target_id, "REQ-001-SC-01");
    assert.equal(scoped.revise_after_request, true);
  } finally {
    await browser.close();
  }
});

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
    const conflict = "Unresolved conflict: Can a task be created without a deadline?";
    stages.context_package.revision = 2;
    const thread = "review-thread";
    const separate = "separate-thread";
    const separateMessages = [];
    const answers = [];
    const messages = [];
    const commands = [];
    const runs = new Map();
    const first = Promise.withResolvers();
    const second = Promise.withResolvers();
    const save = Promise.withResolvers();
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
        working_version_id: "working", review_gate_roles: { context: ["business_owner"], data_mapping: ["data_owner"], requirements: ["business_owner"] },
        review_gate_approvers: { data_mapping: ["reviewer"] },
      });
      if (api === `${base}/lifecycle`) return json({ artifacts: stages, runs: [], current_stage: "data_design" });
      if (api.endsWith("/versions")) {
        const artifact = stages[api.split("/").at(-2)];
        return json(artifact ? [artifact] : []);
      }
      if (api.endsWith("/artifacts/data_mapping_feasibility/content")) return json({
        mappings: [], target_entities: [], unresolved_questions: [...questions, "Has the draft BRD been approved?"], assumptions: ["The project uses a single time zone."],
      });
      if (api.endsWith("/artifacts/data_source_catalog/content")) return json({ sources: [] });
      if (api.endsWith("/artifacts/context_package/content")) return json([
        "# Context Package", "", "## Tasks", "",
        "- **Supported:** Require a future deadline. [source 1]",
        `- **Open item:** ${conflict} [source 2] [Conversation answer | 00000000-0000-4000-8000-000000000003] [source 1]`,
        "", "## Source register", "",
        "- Source: [source 1] [Rules.md | 00000000-0000-4000-8000-000000000001]",
        "- Source: [source 2] [Cases.md | 00000000-0000-4000-8000-000000000002]",
      ].join("\n"));
      if (api.endsWith("/artifacts/requirement_baseline/content")) {
        return json("# Business requirements\n\n## REQ-001 Task management\nUsers can manage their own tasks.");
      }
      if (api.endsWith("/review-answers")) return json(answers);
      if (api === `${base}/review-questions`) errors.push("Unexpected project questions request");
      const defaultThread = { id: thread, view_key: "project-conversation", status: "open",
        stage_key: "data_design", system_version_id: "working" };
      if (api === `${base}/conversations`) {
        assert.equal(url.searchParams.get("view_key"), "project-conversation");
        assert.equal(url.searchParams.get("version_id"), "working");
        return json({ items: [defaultThread], total: 1 });
      }
      if (api === `${base}/conversations/${thread}`) return json({
        ...defaultThread, messages: { items: messages, total: messages.length },
      });
      if (api === `${base}/conversations/${separate}`) return json({
        ...defaultThread, id: separate, view_key: "project-conversation:separate",
        messages: { items: separateMessages, total: separateMessages.length },
      });
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        const command = request.postDataJSON();
        commands.push(command);
        const target = command.view_key === "project-conversation:separate" ? separate : thread;
        const run = { id: `run-${commands.length}`, status: "completed", conversation_id: target, action: "chat" };
        runs.set(run.id, run);
        if (command.section_kind === "context_package" && command.review_intent === "suggest") {
          run.status = "failed";
          run.created_at = "2026-12-31T09:10:12Z";
          run.current_message = "Open the latest version of this review question.";
          return json(run);
        }
        if (run.id === "run-4") {
          run.status = "failed";
          run.current_message = "Suggestion temporarily unavailable.";
          return json(run);
        }
        const message = { id: `user-${commands.length}`, sender_type: "user", body: command.message };
        const inferred = command.review_artifact_id === "data_mapping_feasibility" && command.message === directAnswer;
        const batch = command.message.startsWith("Review answers\n")
          ? JSON.parse(command.message.slice("Review answers\n".length)) : [];
        const recorded = inferred
          ? `Question 2 · Field mapping version 1\n${questions[1]}\n\nResponse:\n${command.message}`
          : command.review_intent === "answer" && !batch.length ? message.body.replace("Discussion:", "Response:") : null;
        const transcript = target === separate ? separateMessages : messages;
        transcript.push(message, { id: `reply-${commands.length}`, sender_type: "agent", reply_to_message_id: message.id,
          body: command.review_intent === "suggest"
            ? run.id === "run-5" ? "The evidence does not show whether this is confirmed. Has it been approved?"
            : command.message.includes(questions[1]) ? `Question: ${questions[1]} Suggested answer: ${directAnswer}`
            : command.message.includes(questions[2]) ? `Question: ${questions[2]}\nSuggested answer: Use the local time zone.\n\nReason: This keeps the display consistent.`
            : `Question: ${questions[0]} Suggested answer: ${plainAnswer} Reason: This gives staff time to act.\n\nSources: [BRD.docx | source-id]`
            : batch.length ? "Answers saved." : recorded ? "Answer saved." : `Question: ${questions[1]} Suggested answer: ${directAnswer}\n\nManagers own the archive review.` });
        for (const item of batch) answers.push({ id: message.id, conversation_id: thread, stage_key: "data_design",
          body: item.replace("Discussion:", "Response:") });
        if (recorded) answers.unshift({ id: message.id, conversation_id: thread, stage_key: "data_design", body: recorded });
        return json(run);
      }
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api.startsWith(`${base}/agent-runs/`)) {
        const id = api.split("/").at(-1);
        if (id === "run-1") await first.promise;
        if (id === "run-2") await second.promise;
        if (id === "run-3") await save.promise;
        return json(runs.get(id));
      }
      return json({ items: [], total: 0 });
    });

    await page.goto(origin + base + "/data/mapping");
    await page.getByRole("button", { name: "Request changes", exact: true }).click();
    const requestDraft = page.getByRole("textbox", { name: "Describe the requested changes" });
    await requestDraft.fill("Keep this separate change request draft.");
    await page.getByRole("button", { name: /open questions/i }).click();
    const pane = page.getByRole("complementary", { name: "Conversation about Question review" });
    await pane.getByRole("heading", { name: "Open questions" }).waitFor();
    assert.equal(await pane.getByRole("button", { name: "Questions (3)" }).getAttribute("aria-pressed"), "true");
    await pane.getByRole("button", { name: questions[0] }).click();
    const answer = pane.getByRole("textbox", { name: "Your answer" });
    await answer.waitFor();
    assert.ok(await answer.isEnabled(), "an attached change request must not lock scope answers");
    await answer.fill(plainAnswer);
    assert.ok(await pane.getByRole("button", { name: "Submit answers", exact: true }).isEnabled());
    await answer.fill("");
    assert.equal(await pane.getByText("No messages yet").isVisible(), false);
    assert.equal(await pane.getByRole("list", { name: "Attached review notes" }).isVisible(), false);
    assert.equal(await pane.getByRole("link", { name: "Field mapping · Version 1" }).getAttribute("href"), `${base}/data/mapping?version=1`);
    const ask = pane.getByRole("button", { name: "Ask AIAE" });
    await ask.click();
    assert.ok(await ask.isDisabled());
    await pane.getByRole("button", { name: "Chat", exact: true }).click();
    assert.equal(await requestDraft.inputValue(), "Keep this separate change request draft.");
    await pane.getByRole("button", { name: "Remove Field mapping attachment" }).click();
    await pane.getByRole("button", { name: "Questions (3)" }).click();
    await pane.getByRole("button", { name: questions[2] }).click();
    await answer.fill("Draft before suggestion");
    const submitted = page.waitForResponse((response) =>
      response.url().endsWith("/agent-runs") && response.request().method() === "POST"
      && response.request().postDataJSON().message?.includes(questions[2]));
    await ask.click();
    await submitted;
    await pane.getByText("Suggestion queued", { exact: true }).waitFor();
    assert.ok(await ask.isDisabled());
    await pane.getByRole("button", { name: questions[0] }).click();
    assert.equal(commands.length, 2);
    first.resolve();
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
    assert.equal(commands.length, 2);
    const submit = pane.getByRole("button", { name: "Submit answers" });
    await pane.getByRole("button", { name: questions[2] }).click();
    assert.equal(await answer.inputValue(), "Draft before suggestion");
    second.resolve();
    await useSuggestion.waitFor();
    await pane.getByText("This keeps the display consistent.", { exact: true }).waitFor();
    assert.equal(await answer.inputValue(), "Draft before suggestion");
    await useSuggestion.click();
    assert.equal(await answer.inputValue(), "Use the local time zone.");
    await answer.fill("TBD");
    assert.ok(await submit.isDisabled());
    await answer.fill("Use the task owner's time zone.");
    await pane.getByRole("button", { name: questions[0] }).click();
    assert.equal(await answer.inputValue(), plainAnswer);
    await pane.getByText("2 of 3 filled").waitFor();
    assert.equal(answers.length, 0);
    await submit.click();
    assert.equal(await pane.getByRole("button", { name: questions[1] }).getAttribute("aria-expanded"), "true");
    assert.ok(await ask.isEnabled());
    await ask.click();
    await pane.getByText("Suggestion queued", { exact: true }).waitFor();
    await answer.fill("My next decision");
    assert.ok(await submit.isEnabled());
    save.resolve();
    await pane.getByRole("status").filter({ hasText: "Answers saved." }).waitFor();
    assert.equal(answers.length, 2);
    assert.equal(await answer.inputValue(), "My next decision");
    assert.ok(await answer.evaluate((el) => document.activeElement === el));
    await pane.getByRole("alert").filter({ hasText: "Suggestion temporarily unavailable." }).waitFor();
    await ask.click();
    const again = pane.getByRole("button", { name: "Ask AIAE again" });
    await again.waitFor();
    assert.equal(await useSuggestion.count(), 0);
    assert.equal(await answer.inputValue(), "My next decision");
    await again.click();
    await useSuggestion.waitFor();
    assert.equal(await answer.inputValue(), "My next decision");
    assert.ok(answers[1].body.endsWith("Use the task owner's time zone."));
    await pane.getByRole("button", { name: "Questions (1)" }).waitFor();
    assert.equal(await pane.getByRole("button", { name: questions[1] }).getAttribute("aria-expanded"), "true");
    await pane.getByText("Answered (2)", { exact: true }).click();
    await pane.getByText(plainAnswer, { exact: true }).filter({ visible: true }).waitFor();
    assert.deepEqual(commands.map((command) => command.review_intent), ["suggest", "suggest", "answer", "suggest", "suggest", "suggest"]);
    assert.ok(commands.every((command) => command.conversation_id === thread));
    assert.ok(commands.every((command) => command.review_artifact_id === "data_mapping_feasibility"));
    assert.match(answers[0].body, /Response:\nShow tasks due within the next three calendar days\./);
    assert.equal(await pane.getByRole("button", { name: "Answer in chat" }).count(), 0);
    await pane.getByRole("button", { name: "Chat", exact: true }).click();
    const chatInput = pane.getByRole("textbox", { name: "Ask AIAE about this system" });
    const longMessage = "Review these rules.\n" + "承認の流れ\n".repeat(2000) + "Who should archive tasks?";
    assert.equal(await chatInput.getAttribute("maxlength"), null);
    await chatInput.fill(longMessage);
    assert.equal(await chatInput.inputValue(), longMessage);
    await pane.getByRole("button", { name: "Send", exact: true }).click();
    await pane.getByText("Suggested answer", { exact: true }).last().waitFor();
    await pane.getByText(directAnswer, { exact: true }).last().waitFor();
    await pane.getByText("Managers own the archive review.", { exact: true }).waitFor();
    assert.equal(commands[6].message, longMessage);
    assert.equal(await pane.getByRole("button", { name: "Questions (1)" }).count(), 1);
    await pane.getByRole("button", { name: "Send", exact: true }).waitFor();
    await chatInput.fill(directAnswer);
    const compact = (await pane.boundingBox()).width;
    await pane.getByRole("button", { name: "Expand conversation" }).click();
    await page.waitForFunction(() => document.querySelector(".conversation-panel").getAnimations().length === 0);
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
    await page.waitForFunction((width) => document.querySelector(".conversation-panel").getBoundingClientRect().width === width, compact);
    assert.equal(await chatInput.inputValue(), directAnswer);
    await pane.getByRole("button", { name: "Send", exact: true }).click();
    await pane.getByRole("button", { name: "Questions", exact: true }).waitFor();
    assert.equal(commands[7].review_intent, undefined);
    assert.equal(commands[7].review_artifact_id, "data_mapping_feasibility");
    assert.equal(commands[7].message, directAnswer);
    await pane.getByRole("button", { name: "Questions", exact: true }).click();
    await pane.getByText("No open questions for this version.").waitFor();
    await pane.getByText("Answered (3)", { exact: true }).waitFor();
    await page.setViewportSize({ width: 390, height: 700 });
    assert.ok(await pane.evaluate((el) => el.scrollWidth <= el.clientWidth));
    assert.equal(await pane.getByRole("button", { name: "Expand conversation" }).isVisible(), false);
    if (process.env.AIAE_QUESTIONS_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_QUESTIONS_SCREENSHOT_DIR, "aiae-questions-mobile.png") });
    }
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(`${origin}${base}/requirements/review`);
    await page.getByRole("button", { name: "Conversation", exact: true }).click();
    await pane.getByText(plainAnswer, { exact: true }).filter({ visible: true }).first().waitFor();
    await pane.getByText("Project activity", { exact: true }).click();
    const requirements = pane.getByRole("link", { name: /approved.*business requirements/i });
    assert.equal(await requirements.getAttribute("href"), `${base}/requirements/review?version=1`);
    const submitChat = (text) => page.waitForResponse((response) =>
      response.url().endsWith(`${base}/agent-runs`)
        && response.request().method() === "POST"
        && response.request().postDataJSON().message === text);
    await chatInput.fill("Summarize the Business Requirements.");
    await Promise.all([
      submitChat("Summarize the Business Requirements."),
      pane.getByRole("button", { name: "Send", exact: true }).click(),
    ]);
    await pane.getByRole("button", { name: "Send", exact: true }).waitFor();
    assert.equal(commands[8].conversation_id, thread);
    assert.equal(commands[8].section_kind, "requirement_baseline");
    assert.equal(commands[8].stage_key, "requirements");
    await pane.getByRole("button", { name: "Start a new conversation", exact: true }).click();
    await pane.getByText("No messages yet").waitFor();
    await chatInput.fill("Start a separate discussion.");
    await Promise.all([
      submitChat("Start a separate discussion."),
      pane.getByRole("button", { name: "Send", exact: true }).click(),
    ]);
    await pane.getByText("Start a separate discussion.", { exact: true }).waitFor();
    assert.equal(commands[9].view_key, "project-conversation:separate");
    assert.equal(commands[9].conversation_id, undefined);
    await page.goto(`${origin}${base}/context/package`);
    await page.getByRole("button", { name: /review 1 open decisions/i }).click();
    await pane.getByRole("heading", { name: "Open decisions" }).waitFor();
    await pane.getByRole("button", { name: conflict, exact: true }).waitFor();
    await pane.getByRole("button", { name: "Close conversation" }).click();
    await pane.waitFor({ state: "detached" });
    await page.getByRole("button", { name: "Decision needed" }).click();
    await ask.click();
    const staleError = pane.getByText("Open the latest version of this review question.");
    await staleError.waitFor();
    // A retry in another session completes while this panel remains open.
    messages.push(
      { id: "saved-question", sender_type: "user", created_at: "2026-12-31T09:22:05Z",
        body: commands.at(-1).message },
      { id: "saved-suggestion", sender_type: "agent", reply_to_message_id: "saved-question",
        body: `Question: ${conflict}\nSuggested answer: Require a future deadline.` },
    );
    await page.evaluate(() => window.dispatchEvent(new Event("focus")));
    await pane.getByRole("button", { name: "Use suggestion" }).click();
    assert.equal(await staleError.count(), 0);
    assert.equal(await answer.inputValue(), "Require a future deadline.");
    await pane.getByRole("button", { name: "Submit answer", exact: true }).click();
    await pane.getByText("Answered (1)").waitFor();
    assert.equal(commands.at(-1).section_kind, "context_package");
    assert.equal(commands.at(-1).review_artifact_id, "context_package");
    assert.equal(commands.at(-1).review_intent, "answer");
    assert.equal(commands.at(-1).message,
      `Question 1 · Context review version 2\n${conflict}\n\nDiscussion:\nRequire a future deadline.`);
    await page.reload();
    await page.getByRole("button", { name: "Answer saved", exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Decision needed" }).count(), 0);
    await page.goto(`${origin}${base}/context/clarification`);
    await page.getByRole("button", { name: "Conversation", exact: true }).waitFor();
    assert.equal(await page.getByRole("button", { name: "Project questions" }).count(), 0);
    assert.deepEqual(errors, []);
  } catch (error) {
    console.info(errors, page.url(), (await page.locator("body").innerText()).slice(0, 1600));
    throw error;
  } finally {
    await browser.close();
  }
});
