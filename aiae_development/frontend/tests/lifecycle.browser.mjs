import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { resolve, sep } from "node:path";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const id = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${id}`;

test("upload, approve, observe automatic build recovery, and open handover", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(15000);
    const errors = [];
    let authenticated = true;
    let logoutAttempts = 0;
    page.on("pageerror", (error) => errors.push(error.message));

    const commands = [];
    let lostAnswer;
    let answerReplays = 0;
    const files = [];
    const role = { role: "technical_owner", approver_id: "reviewer" };
    const saved = (artifactId, status = "approved") => ({
      artifact_id: artifactId, revision: 1, conversation_id: `${artifactId}-thread`,
      approvals: [{ ...role, status }],
    });
    const artifacts = {};
    let stage = "intake";
    let runs = [];
    let recovered = false;
    let answerRunVisible = false;
    let releaseAnswerRun;
    const answerRunGate = new Promise((resolve) => { releaseAnswerRun = resolve; });
    const fileId = "a82332b1-25ba-4e8c-a1cd-201fc5335fc7";
    const question = {
      id: "context-question", question_batch_id: "context-batch", message_kind: "clarification_question",
      body: "Who assigns the lead owner?", sequence_no: 1, is_required: true,
      question_topic: "Owner assignment", question_source_references_text: `requirements.txt | ${fileId}`,
    };
    const choices = [
      { ...question, id: "scope", sequence_no: 2, question_topic: "Record scope", body: "Which records are affected?",
        question_answer_mode: "single_choice", suggested_answers_text: "One record\nAll related records" },
      { ...question, id: "channels", sequence_no: 3, question_topic: "Channels", body: "Which channels apply?",
        question_answer_mode: "multiple_choice", suggested_answers_text: "Email\nPhone" },
    ];
    // The order answers were saved must not determine which question a citation opens.
    const ownerId = "6b815e3e-b02e-48a0-bcca-ed97121bc93c";
    const scopeId = "828bc9f8-9ce6-4aa3-855b-7b219292f90d";
    const answers = [
      { id: scopeId, reply_to_message_id: "scope", body: "All related records" },
      { id: ownerId, reply_to_message_id: question.id, body: "A sales manager." },
      { id: "6b55ad71-627e-4f7f-a529-5a328bec3294", reply_to_message_id: "channels", body: "Email\nPhone\n\nCondition: During office hours" },
    ].map((answer, index) => ({ ...answer, sequence_no: index + 4, sender_type: "user",
      question_batch_id: question.question_batch_id, message_kind: "clarification_answer" }));
    const buildMessage = "Check run 1 hit a temporary error. Rerunning checks on the saved code";
    const passedCheck = { purpose: "baseline", exit_code: 0, tests_run: 1, failures: 0, errors: 0,
      skipped: 0, project_sha256: "source-test", runtime_id: "react-fastapi" };

    // Exercise the compiled app and its requests with a deterministic server
    // trace. Worker execution and checkpoint recovery have backend tests.
    await page.route("**/*", async (route) => {
      const request = route.request();
      const { origin: requestOrigin, pathname } = new URL(request.url());
      if (requestOrigin !== origin) return route.abort();
      if (!pathname.startsWith("/api/v1/")) {
        const filename = pathname.startsWith("/assets/")
          ? resolve(dist, `.${pathname}`) : resolve(dist, "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const api = pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });

      if (api === "/auth/logout") {
        logoutAttempts++;
        authenticated = false;
        return json({});
      }
      if (api === "/auth/login") {
        authenticated = true;
        return json({});
      }
      if (api === "/auth/me") {
        if (!authenticated) return route.fulfill({ status: 401, json: {} });
        return json({ principal: { id: "reviewer", user_id: "reviewer",
          name: "Project Owner", is_workspace_admin: true } });
      }
      if (api === "/source-categories") return json([{
        category_key: "business_requirements", label: "Business requirements",
        allowed_extensions: [".txt"], active: true,
      }]);
      if (api === base) return json({
        id, display_name: "Lifecycle browser test", status: "active", current_stage: stage,
        current_user_roles: ["business_owner", "technical_owner", "qa_lead"],
        review_gate_roles: { context: ["business_owner"], build: ["technical_owner"], final_tests: ["qa_lead"] },
        working_version_id: "working",
      });
      if (api === `${base}/lifecycle`) {
        if (runs[0]?.action === "submit_answers" && !answerRunVisible) await answerRunGate;
        if (recovered && stage === "build") {
          stage = "test";
          runs = [{ ...runs[0], status: "succeeded" }];
          artifacts.build_candidate = saved("build-v1");
          artifacts.final_test_report = saved("tests-v1", "pending");
        }
        return json({ current_stage: stage, clarification: null, runs, artifacts });
      }
      if (api === `${base}/artifacts`) {
        if (request.method() === "POST") {
          assert.match(request.postData(), /filename="requirements.txt"/);
          assert.match(request.postData(), /name="source_category_key"\r\n\r\nbusiness_requirements/);
          const file = { id: fileId, system_id: id, kind: "source_document",
            introduced_in_version_id: "working", original_filename: "requirements.txt",
            file_extension: ".txt", scan_status: "clean", extraction_status: "ready",
            source_category: { category_key: "business_requirements", label: "Business requirements" },
            current_object: { storage_status: "available", size_bytes: 42 } };
          files.push(file);
          return json(file);
        }
        return json({ items: files, total: files.length });
      }
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        const command = request.postDataJSON();
        if (command.action === "submit_answers" && lostAnswer) {
          assert.equal(request.headers()["idempotency-key"], lostAnswer.key);
          assert.deepEqual(command, lostAnswer.command);
          answerReplays += 1;
          return json({ ...lostAnswer.run, reused: true });
        }
        commands.push(command);
        const run = { id: `run-${commands.length}`, action: command.action,
          status: "succeeded", conversation_id: "context-v1-thread" };
        if (command.action === "start_context") {
          stage = "context";
          run.status = "waiting_human";
          run.current_stage = "clarification";
        } else if (command.action === "submit_answers") {
          assert.equal(command.question_batch_id, question.question_batch_id);
          run.status = "queued";
          run.current_stage = "queued";
          run.current_message = "Preparing the context package";
        } else if (command.action === "decide_context_package") {
          assert.match(request.headers()["idempotency-key"], /^approval-[0-9a-f]{64}$/);
          assert.equal(command.package_artifact_id, "context-v1");
          assert.equal(command.decision, "approve");
          artifacts.context_package = saved("context-v1");
          stage = "requirements";
        } else if (command.action === "decide_final_tests") {
          assert.match(request.headers()["idempotency-key"], /^approval-[0-9a-f]{64}$/);
          assert.equal(command.artifact_id, "tests-v1");
          assert.equal(command.decision, "approve");
          artifacts.final_test_report = saved("tests-v1");
        } else {
          assert.fail(`Unexpected command ${command.action}`);
        }
        runs = [run];
        if (command.action === "submit_answers") {
          // The server committed the answers, but the connection broke before the reply.
          lostAnswer = { command, run, key: request.headers()["idempotency-key"] };
          assert.match(lostAnswer.key, /^answers-[0-9a-f]{64}$/);
          return route.abort("connectionreset");
        }
        return json(run);
      }
      if (api.includes("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api.startsWith(`${base}/agent-runs/`)) return json(runs[0]);
      if (api.endsWith("/conversations/context-v1-thread")) {
        const items = [question, ...choices, ...(artifacts.context_package ? answers : [])];
        return json({ id: "context-v1-thread", stage_key: "context", messages: { items, total: items.length } });
      }
      if (api.endsWith("/versions")) {
        const kind = api.split("/").at(-2);
        return json(artifacts[kind] ? [artifacts[kind]] : []);
      }
      if (api.endsWith("/artifacts/context-v1/content")) {
        return route.fulfill({ contentType: "text/plain", body: [
          "# Context Package", "", "## Project Scope", "",
          "- **Supported:** Permission · Sales manager · assign · lead owner [source 2]",
          `- **Supported:** Include all related records. [source 1] [Conversation answer | ${scopeId}]`,
          "", "## Shared sources", "",
          "- **Supported:** Keep the assignment. [source 1] [source 2]",
          "- **Supported:** Retain the owner. [source 2] [source 1]",
          "", "## Source register", "",
          `- Source: [source 1] [requirements.txt | ${fileId}]`,
          `- Formal answer: [source 2] [Conversation answer | ${ownerId}]`,
          `- Formal answer: [Conversation answer | ${scopeId}]`,
        ].join("\n") });
      }
      if (api.endsWith("/github")) return json({ connected: stage === "build", pat_enabled: true, build_repository_required: true });
      if (api.endsWith("/build/task-activity")) return json({ tasks: [{
        task_id: "TASK-001", title: "Assign leads", description: "Save the selected owner.",
        status: recovered ? "completed" : "in_progress", requirement_ids: ["REQ-001"],
        depends_on: [], logs: [{ at: "2026-01-01T00:00:00Z", message: buildMessage, sequence: 1 }],
      }] });
      if (api.endsWith("/artifacts/build-v1/content")) {
        return json({ status: "checks_passed", checks: [passedCheck], reviews: [] });
      }
      if (api.endsWith("/artifacts/tests-v1/content")) return json({
        build_artifact_id: "build-v1", source_sha256: "source-test", source_kind: "checked_build",
        passed: true, passed_cases: 1, failed_cases: 0, not_run_cases: 0,
        latency_ms: 1000, cases: [{ test_id: "TC-001", test_name: "Save a lead owner",
          requirement_ids: ["REQ-001"], automated_result: "passed", diagnostics: [] }],
        check: passedCheck,
      });
      if (api.endsWith("/handover-preview")) return json({ files: [{ path: "README.md" }] });
      if (api.endsWith("/members") || api.endsWith("/conversations") || api === "/systems") {
        return json({ items: [], total: 0 });
      }
      return json([]);
    });

    await page.goto(`${origin}${base}/context/inputs`);
    const canvas = page.locator("main.chat-content");
    await page.getByRole("button", { name: "Expand navigation" }).waitFor();
    const originalWidth = (await canvas.boundingBox()).width;
    await page.getByRole("button", { name: "Expand navigation" }).click();
    await page.getByRole("button", { name: "Collapse navigation" }).waitFor();
    await page.waitForFunction(() => {
      const sidebar = document.querySelector("#app-system-sidebar").getBoundingClientRect();
      const content = document.querySelector("main.chat-content").getBoundingClientRect();
      return sidebar.width >= 263 && content.left >= sidebar.right - 1
        && content.right <= window.innerWidth + 1;
    });
    assert.ok((await canvas.boundingBox()).width < originalWidth);
    await page.getByRole("button", { name: "Collapse navigation" }).click();
    assert.ok(page.url().endsWith("/context/inputs"));
    assert.ok(await page.getByRole("button", { name: "Continue to clarification" }).isDisabled());
    await page.getByRole("button", { name: /^Business requirements \(BRD\)/ }).click();
    await page.getByLabel("Business requirements (BRD) uploads").locator('input[type="file"]').setInputFiles({
      name: "requirements.txt", mimeType: "text/plain", buffer: Buffer.from("Each lead needs an owner."),
    });
    await page.getByRole("button", { name: "Preview requirements.txt" }).waitFor();
    assert.equal(commands.length, 0);
    await page.getByRole("link", { name: "Continue to clarification" }).click();
    await page.waitForURL("**/context/clarification");
    const clarification = page.getByRole("textbox", { name: /Who assigns the lead owner/ });
    await clarification.fill("A sales manager.");
    assert.equal(await clarification.inputValue(), "A sales manager.");
    const why = page.locator("#cq-context-question");
    await why.locator("summary").click();
    const source = why.getByRole("link", { name: "requirements.txt" });
    assert.equal(new URL(await source.getAttribute("href"), origin).searchParams.get("source"), fileId);
    const select = (name) => page.getByRole("button", { name, exact: true });
    assert.equal(await select("One record").getAttribute("aria-pressed"), "false");
    await select("One record").click();
    await select("All related records").press("Enter");
    assert.equal(await select("One record").getAttribute("aria-pressed"), "false");
    assert.equal(await select("All related records").getAttribute("aria-pressed"), "true");
    assert.equal(await page.getByRole("textbox", { name: /Which records.*Condition/ }).inputValue(), "");
    await select("Email").click();
    await select("Phone").click();
    await page.getByRole("textbox", { name: /Which channels.*Condition/ }).fill("During office hours");
    const destinations = [];
    page.on("framenavigated", (frame) => {
      if (frame === page.mainFrame()) destinations.push(new URL(frame.url()).pathname);
    });
    const submitAnswers = page.getByRole("button", { name: "Submit answers", exact: true });
    await Promise.all([
      page.waitForResponse((response) => response.url().endsWith("/agent-runs") &&
        response.request().method() === "POST" && response.request().postDataJSON().action === "submit_answers"),
      submitAnswers.click(),
    ]).catch(async (error) => {
      throw new Error("Clarification submission did not reach the worker. Commands: " +
        JSON.stringify(commands.map((command) => command.action)) + ". Visible content: " +
        await page.locator("main").innerText(), { cause: error });
    });
    await page.getByRole("button", { name: "Checking answers…" }).waitFor();
    assert.equal(answerReplays, 1);
    assert.deepEqual(commands.at(-1).answers, [
      { question_id: "context-question", custom_answer: "A sales manager." },
      { question_id: "scope", selected_answers: ["All related records"] },
      { question_id: "channels", selected_answers: ["Email", "Phone"], selection_condition: "During office hours" },
    ]);
    assert.ok(page.url().endsWith("/context/clarification"));
    answerRunVisible = true;
    runs = [{ ...runs[0], status: "running", current_stage: "context_package" }];
    releaseAnswerRun();
    await page.waitForURL("**/context/package");
    assert.ok(!destinations.includes(`${base}/context/inputs`));
    runs = [{ ...runs[0], status: "completed", current_stage: "context_package" }];
    artifacts.context_package = saved("context-v1", "pending");
    await page.reload();
    const register = page.getByRole("region", { name: "Sources", exact: true });
    const ownerLabel = "Q1 · Owner assignment";
    const scopeLabel = "Q2 · Record scope";
    await register.getByRole("button", { name: ownerLabel }).waitFor();
    await register.getByRole("button", { name: scopeLabel }).waitFor();
    assert.equal(await register.getByText("Clarification answer", { exact: true }).count(), 0);
    const answerDrawer = page.getByRole("dialog", { name: "Clarification answer" });
    const scope = page.getByRole("region", { name: "Project Scope" });
    const point = scope.getByRole("listitem").filter({ hasText: "Include all related records." }).first();
    await point.getByText("Sources for this point").click();
    await point.getByRole("button", { name: scopeLabel }).waitFor();
    assert.equal(await point.getByRole("button", { name: ownerLabel }).count(), 0);
    const shared = page.getByRole("region", { name: "Shared sources" });
    await shared.getByText("2 sources").click();
    await shared.getByRole("button", { name: ownerLabel }).waitFor();
    assert.equal(await shared.getByText("Sources for this point").count(), 0);
    await scope.getByRole("button", { name: ownerLabel }).press("Enter");
    await answerDrawer.getByText(question.body, { exact: true }).waitFor();
    await answerDrawer.getByText("A sales manager.", { exact: true }).waitFor();
    await answerDrawer.getByRole("button", { name: /requirements\.txt/ }).waitFor();
    await page.keyboard.press("Escape");
    await answerDrawer.waitFor({ state: "hidden" });
    await register.getByRole("button", { name: scopeLabel }).click();
    await answerDrawer.getByText(choices[0].body, { exact: true }).waitFor();
    await answerDrawer.getByText("All related records", { exact: true }).waitFor();
    assert.equal(await answerDrawer.getByText("A sales manager.", { exact: true }).count(), 0);
    await answerDrawer.getByRole("button", { name: "Close" }).click();
    await answerDrawer.waitFor({ state: "hidden" });
    await page.getByRole("button", { name: "Approve Context package" }).click();
    await page.waitForURL("**/requirements/review");

    stage = "planning";
    runs = [{ id: "plan-run", current_stage: "planning", action: "start_planning", status: "running" }];
    await page.goto(`${origin}${base}/plan/plan`);
    await page.getByRole("link", { name: "Connect GitHub for build" }).click();
    await page.getByLabel("GitHub personal access token").waitFor();
    assert.ok(page.url().endsWith("/settings#system-settings-repository"));

    // The intervening approved deliverables are represented by the build stage
    // fixture. The test observes one build run across recovery and completion.
    stage = "build";
    runs = [{ id: "build-run", current_stage: "build", action: "start_build",
      status: "running", message: buildMessage }];
    artifacts.implementation_plan = saved("plan-v1");
    await page.goto(`${origin}${base}/build/tasks?buildTab=activity`);
    await page.getByText(buildMessage, { exact: true }).first().waitFor();
    assert.equal(await page.locator("[data-run-progress]").count(), 0);
    assert.equal(await page.locator("[data-content-page] [inert]").count(), 0);
    await page.getByRole("tab", { name: "Tasks", exact: true }).click();
    await page.getByRole("button", { name: "Stop Build", exact: true }).waitFor();
    recovered = true;
    await page.getByRole("tab", { name: "Tasks", exact: true }).click();
    await page.getByRole("progressbar", { name: "Completed build tasks" })
      .and(page.locator('progress[value="1"]')).waitFor();
    await page.getByRole("link", { name: "Application testing", exact: true }).last().click();
    await page.waitForURL("**/test/final");
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await page.waitForURL("**/test/handover");
    await page.getByRole("heading", { name: "Project documents", exact: true }).waitFor();
    const download = page.getByRole("link", { name: "Download complete ZIP" });
    assert.match(await download.getAttribute("href"), /\/builds\/build-v1\/handover\.zip$/);
    assert.deepEqual(commands.map(({ action }) => action), [
      "start_context", "submit_answers", "decide_context_package", "decide_final_tests",
    ]);
    const account = page.getByRole("button", { name: "Account", exact: true });
    const confirm = page.getByRole("dialog", { name: "Sign out" });
    await account.click();
    await page.getByText("Sign out", { exact: true }).click();
    await confirm.getByRole("button", { name: "Cancel" }).click();
    await confirm.waitFor({ state: "hidden" });
    assert.equal(logoutAttempts, 0);
    await account.click();
    await page.getByText("Sign out", { exact: true }).click();
    await confirm.getByRole("button", { name: "Sign out", exact: true }).click();
    await page.getByRole("heading", { name: "Sign in to AIAE" }).waitFor();
    assert.equal(logoutAttempts, 1);
    await page.goto(origin + base + "/test/handover");
    await page.getByLabel("Email or username", { exact: true }).fill("reviewer");
    await page.locator('input[name="password"]').fill("test-password");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await page.waitForURL("**/systems");
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test("a new required clarification can be answered while replacing a pending Context draft", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(7000);
    const conversation = { id: "context-v1-thread", created_by_id: "author", system_version_id: "working",
      stage_key: "context", view_key: "clarification" };
    const question = {
      id: "permission", message_kind: "clarification_question", question_batch_id: "permission-batch",
      question_answer_mode: "free_text", is_required: true, sequence_no: 4, question_topic: "Permission scope",
      body: "What permission does the 'Employee' role have to 'update'?",
    };
    const messages = [
      { id: "scope", message_kind: "clarification_question", question_batch_id: "initial", sequence_no: 1,
        is_required: true, body: "What is in scope?" },
      { id: "answer", message_kind: "clarification_answer", question_batch_id: "initial", sequence_no: 2,
        reply_to_message_id: "scope", body: "Task management" },
      { id: "understanding", message_kind: "understanding", sequence_no: 3, body: "Employees manage tasks." },
      question,
    ];
    const draft = { artifact_id: "context-v1", revision: 1, conversation_id: conversation.id,
      approvals: [{ role: "business_owner", status: "pending", requested_by_id: "author" }] };
    const run = { id: "edit-run", action: "submit_answers", status: "waiting_human", current_stage: "clarification",
      current_step: "waiting_for_answers", replaces_package_id: draft.artifact_id, conversation_id: conversation.id };
    await page.route("**/*", (route) => {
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
      if (api === "/auth/me") return json({ principal: { user_id: "author", name: "Draft author" } });
      if (api === base) return json({
        id, display_name: "Context replacement", status: "active", current_stage: "context",
        working_version_id: "working", current_user_roles: ["business_owner"],
        review_gate_roles: { context: ["business_owner"] },
      });
      if (api === `${base}/lifecycle`) return json({
        current_stage: "context", clarification: { required: 1, answered: 0 },
        runs: [run], artifacts: { context_package: draft },
      });
      if (api.endsWith("/conversations")) return json({ items: [conversation], total: 1 });
      if (api.endsWith(`/conversations/${conversation.id}`)) {
        return json({ ...conversation, messages: { items: messages, total: messages.length } });
      }
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        return json({ id: "answer-run", action: "submit_answers", status: "queued", conversation_id: conversation.id });
      }
      return json({ items: [], total: 0 });
    });
    await page.goto(origin + base + "/context/package");
    await page.waitForURL(origin + base + "/context/clarification");
    const name = /What permission does the 'Employee'/;
    await page.getByRole("heading", { name }).waitFor();
    const field = page.getByRole("textbox", { name });
    assert.ok(await field.isVisible(), await page.locator("main").innerText());
    assert.ok(await field.isEditable());
    const answer = "Employees can update assigned tasks.";
    await field.fill(answer);
    assert.equal(await page.getByRole("button", { name: "Edit answers" }).count(), 0);
    const [submitted] = await Promise.all([
      page.waitForRequest((request) => request.url().endsWith("/agent-runs") && request.method() === "POST"),
      page.getByRole("button", { name: "Submit answers", exact: true }).click(),
    ]);
    assert.deepEqual(submitted.postDataJSON(), {
      action: "submit_answers", conversation_id: conversation.id, question_batch_id: question.question_batch_id,
      answers: [{ question_id: question.id, custom_answer: answer }],
    });
  } finally {
    await browser.close();
  }
});

test("task validation shows the saved failure and clears it after a successful retry", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(15000);
    let retryPassed = false;
    const diagnosis = { category: "application", explanation: "A lead owner was missing from the saved record." };
    const passedCheck = { purpose: "baseline", exit_code: 0, tests_run: 1, failures: 0, errors: 0,
      skipped: 0, timed_out: false, project_sha256: "source-test", runtime_id: "react-fastapi",
      acceptance_boundary: "isolated_http" };

    await page.route("**/*", async (route) => {
      const { origin: requestOrigin, pathname } = new URL(route.request().url());
      if (requestOrigin !== origin) return route.abort();
      if (!pathname.startsWith("/api/v1/")) {
        const filename = pathname.startsWith("/assets/") ? resolve(dist, `.${pathname}`) : resolve(dist, "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const api = pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: {
        id: "reviewer", user_id: "reviewer", name: "Project Owner", is_workspace_admin: true,
      } });
      if (api === base) return json({
        id, display_name: "Build validation test", status: "active", current_stage: "build",
        current_user_roles: ["technical_owner"], review_gate_roles: { build: ["technical_owner"] },
        working_version_id: "working",
      });
      if (api === `${base}/lifecycle`) return json({
        current_stage: "build",
        runs: [{ id: "build-run", current_stage: "build", action: "start_build", status: "running" }],
        artifacts: { implementation_plan: { artifact_id: "plan-v1", revision: 1, approvals: [
          { role: "technical_owner", approver_id: "reviewer", status: "approved" },
        ] } },
      });
      if (api.endsWith("/events/stream") || api === "/notifications/events") {
        return route.fulfill({ contentType: "text/event-stream", body: "" });
      }
      if (api.endsWith("/github")) return json({ connected: true });
      if (api.endsWith("/build/task-activity")) return json({ tasks: [{
        task_id: "TASK-001", title: "Assign leads", description: "Save the selected owner.",
        status: retryPassed ? "completed" : "awaiting_repair",
        artifact_id: retryPassed ? "task-passed" : "task-failed", requirement_ids: ["REQ-001"], depends_on: [], logs: [],
      }] });
      if (api.endsWith("/build-tasks/task-failed")) return json({
        status: "checks_failed", checks: [{ ...passedCheck, exit_code: 1, failures: 1 }], diagnoses: [diagnosis],
      });
      if (api.endsWith("/build-tasks/task-passed")) return json({
        status: "checks_passed", checks: [passedCheck], diagnoses: [diagnosis],
      });
      return json([]);
    });
    await page.goto(`${origin}${base}/build/tasks?buildTab=checks`);
    const failure = page.getByRole("heading", { name: "Why validation stopped" });
    await failure.waitFor();
    assert.equal(await page.getByText(diagnosis.explanation).count(), 1);
    retryPassed = true;
    await page.getByRole("region", { name: "Build check results" }).getByText("Passed", { exact: true }).first().waitFor();
    assert.equal(await failure.count(), 0);
  } finally {
    await browser.close();
  }
});

test("Test cases show drawer summaries and keep the shared filter toolbar compact", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1512, height: 860 } });
    page.setDefaultTimeout(6000);
    const longWorkflow = "Authentication and session lifecycle across desktop and mobile devices";
    const scenario = "A new customer can create an account with valid details.";
    const description = "Check the session expires for an inactive account.";
    const cases = Array.from({ length: 27 }, (_, i) => [
      "## TC-" + String(i + 1).padStart(3, "0") + " · " + (i ? "Sign in with an existing account" : "Create an account"),
      "- **Category:** positive", "- **Requirements:** REQ-001",
      "- **Audience:** " + (i === 2 ? "technical" : "business"),
      "- **Mandatory:** " + (i === 1 ? "No" : "Yes"),
      i === 1 ? "- **Description:** " + description : "",
      i === 2 ? "" : "- **Business workflow:** " + (i ? longWorkflow : "Account registration"),
      ...(i === 0 ? [
        "- **Business UAT:** " + JSON.stringify({ scenario, steps: ["Create an account."], expected_result: "The account is saved." }),
        "- **Preconditions:**", "- No existing account.",
        "- **Steps:**", "1. Submit valid account details.",
        "- **Expected result:** The account is saved.",
      ] : []),
    ].join("\n")).join("\n\n");
    const artifact = { artifact_id: "cases", revision: 1, approvals: [
      { role: "business_owner", approver_id: "reviewer", status: "pending" },
    ] };
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const asset = decodeURIComponent(url.pathname);
        const path = resolve(dist, asset.startsWith("/assets/") || asset.endsWith(".png") ? "." + asset : "index.html");
        assert.ok(path.startsWith(dist + sep));
        return route.fulfill({ path });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { user_id: "reviewer", name: "Case Reviewer" } });
      if (api === base) return json({ id, display_name: "Todo", status: "active", current_stage: "test_cases",
        working_version_id: "working", current_user_roles: ["business_owner"] });
      if (api.endsWith("/lifecycle")) return json({ current_stage: "test_cases", runs: [],
        artifacts: { test_case_baseline: artifact } });
      if (api.endsWith("/test_case_baseline/versions")) return json([artifact]);
      if (api.endsWith("/artifacts/cases/content")) return json("# Test cases\n\n" + cases);
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      return json({ items: [], total: 0 });
    });
    await page.goto(origin + base + "/cases/cases");
    const trigger = page.getByRole("button", { name: /^Filter\b/ });
    const panel = page.getByRole("dialog", { name: "Filter" });
    const select = async (field, option) => {
      await panel.getByRole("button", { name: field }).click();
      await page.getByRole("menuitemradio", { name: option }).click();
    };
    await trigger.waitFor();
    await page.getByRole("button", { name: "View details for TC-001", exact: true }).click();
    const drawer = page.getByRole("dialog", { name: "Test case details", exact: true });
    const summary = drawer.locator('[aria-label="Test case summary"]');
    await summary.getByRole("heading", { name: "Create an account", exact: true }).waitFor();
    await summary.getByText("Description", { exact: true }).waitFor();
    await summary.getByText(scenario, { exact: true }).waitFor();
    await summary.getByText("Review status", { exact: true }).waitFor();
    await summary.getByText("For review", { exact: true }).waitFor();
    assert.equal(await drawer.locator("details[open]").count(), 0);
    await drawer.getByText("Technical steps and traceability").click();
    assert.equal(await drawer.getByText("Create an account", { exact: true }).count(), 1);
    assert.equal(await drawer.getByText(scenario, { exact: true }).count(), 1);
    await drawer.getByText("Create an account.", { exact: true }).waitFor();
    await drawer.getByRole("button", { name: "Close", exact: true }).click();
    await drawer.waitFor({ state: "hidden" });
    for (const caseId of ["TC-002", "TC-003"]) {
      await page.getByRole("button", { name: "View details for " + caseId, exact: true }).click();
      await summary.getByRole("heading", { name: "Sign in with an existing account", exact: true }).waitFor();
      assert.equal(await drawer.getByText("Sign in with an existing account", { exact: true }).count(), 1);
      assert.equal(await drawer.getByText(description, { exact: true }).count(), caseId === "TC-002" ? 1 : 0);
      assert.equal(await summary.getByText("Description", { exact: true }).count(), caseId === "TC-002" ? 1 : 0);
      await drawer.getByRole("button", { name: "Close", exact: true }).click();
      await drawer.waitFor({ state: "hidden" });
    }
    const toolbar = trigger.locator("xpath=ancestor::section[1]/*[1]");
    assert.ok((await toolbar.boundingBox()).height < 80);
    await trigger.click();
    await panel.waitFor();
    await panel.getByRole("button", { name: "Audience" }).press("Enter");
    await page.getByRole("menu", { name: "Audience" }).waitFor();
    await page.keyboard.press("Escape");
    assert.ok(await panel.isVisible());
    await select("Audience", "Business");
    await select("Mandatory or optional", "Optional");
    await select("Business workflow", longWorkflow);
    await page.getByText("1 of 27 test cases", { exact: true }).waitFor();
    assert.match(await trigger.innerText(), /^Filter\s*3$/);
    await page.keyboard.press("Escape");
    await panel.waitFor({ state: "hidden" });
    assert.ok(await trigger.evaluate((element) => element === document.activeElement));
    await page.getByRole("button", { name: "Clear filters" }).click();
    await page.getByText("27 test cases", { exact: true }).waitFor();
    await page.setViewportSize({ width: 320, height: 720 });
    await trigger.click();
    await panel.waitFor();
    const bounds = await panel.boundingBox();
    assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= 320);
    await select("Audience", "Technical");
    assert.ok((await toolbar.boundingBox()).height < 80);
    await select("Business workflow", "Account registration");
    await page.getByText("No test cases match these filters.").waitFor();
    await panel.getByRole("button", { name: "Reset" }).click();
    await page.getByText("27 test cases", { exact: true }).waitFor();
  } finally {
    await browser.close();
  }
});

test("prototype version changes reuse only the matching preview and gate approval on its load", async () => {
  const browser = await chromium.launch();
  const latest = Promise.withResolvers();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(7000);
    const stage = "interactive_prototype";
    const versions = [2, 1].map((revision) => ({
      artifact_id: "preview-" + revision, revision, conversation_id: "proposal",
      approvals: [{ role: "business_owner", assigned_user_id: "reviewer", status: "pending" }],
    }));
    const reads = [];
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const path = resolve(dist, url.pathname.startsWith("/assets/") ? "." + url.pathname : "index.html");
        assert.ok(path.startsWith(dist + sep));
        return route.fulfill({ path });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", is_workspace_admin: true } });
      if (api === base) return json({ id, display_name: "Prototypes", status: "active", current_stage: stage,
        working_version_id: "working", current_user_roles: ["business_owner"], review_gate_roles: { prototype: ["business_owner"] } });
      if (api === base + "/lifecycle") return json({ current_stage: stage, runs: [], artifacts: { html_prototype: versions[0] } });
      if (api.endsWith("/html_prototype/versions")) return json(versions);
      const version = versions.find((v) => api === base + "/prototypes/" + v.artifact_id + "/review");
      if (version) {
        reads.push(version.revision);
        if (version === versions[0]) await latest.promise;
        return json({ plan: { screens: [{ screen_id: "SCR-001", title: "Home" }] },
          preview: "<h1>Preview " + version.revision + "</h1>" });
      }
      if (api === base + "/artifacts") return json({ items: [], total: 0 });
      return json([]);
    });
    const preview = page.frameLocator('iframe[title="Interactive prototype"]');
    const approve = page.getByRole("button", { name: "Approve", exact: true });
    const select = async (name) => {
      await page.getByRole("button", { name: "Version history" }).click();
      await page.getByRole("menuitemradio", { name, exact: true }).click();
    };
    await page.goto(origin + base + "/interactive-prototype/prototype?version=1");
    await preview.getByText("Preview 1").waitFor();
    await select("Version 2 (latest)");
    await approve.waitFor();
    assert.equal(await approve.isEnabled(), false);
    assert.equal(await page.locator('iframe[title="Interactive prototype"]').count(), 0);
    latest.resolve();
    await preview.getByText("Preview 2").waitFor();
    assert.equal(await approve.isEnabled(), true);
    await select("Version 1");
    await preview.getByText("Preview 1").waitFor();
    assert.equal(await approve.count(), 0);
    await select("Version 2 (latest)");
    await preview.getByText("Preview 2").waitFor();
    assert.deepEqual(reads, [1, 2]);
  } finally {
    latest.resolve();
    await browser.close();
  }
});

test("signing out ends a batch before any queued documents can be sent", async () => {
  const browser = await chromium.launch();
  const gate = Promise.withResolvers();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(7000);
    await page.addInitScript(() => {
      window.uploadsStarted = window.uploadsFinished = 0;
      const open = XMLHttpRequest.prototype.open;
      XMLHttpRequest.prototype.open = function (method, url, ...rest) {
        if (method.toUpperCase() === "POST" && url.endsWith("/artifacts")) {
          window.uploadsStarted++;
          this.addEventListener("loadend", () => window.uploadsFinished++, { once: true });
        }
        return open.call(this, method, url, ...rest);
      };
    });
    let signedOut = false;
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const filename = resolve(dist, url.pathname.startsWith("/assets/") ? "." + url.pathname : "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = value => route.fulfill({ json: value });
      if (api === "/auth/logout") { signedOut = true; return json({}); }
      if (api === "/auth/me") return signedOut ? route.fulfill({ status: 401, json: {} })
        : json({ principal: { user_id: "editor", name: "Editor" } });
      if (api === "/source-categories") return json([{ category_key: "business_requirements",
        label: "Business requirements", allowed_extensions: [".txt"], active: true }]);
      if (api === base) return json({ id, display_name: "Upload test", status: "active", current_stage: "intake",
        working_version_id: "working", current_user_roles: ["business_owner"], review_gate_roles: { context: ["business_owner"] } });
      if (api === base + "/lifecycle") return json({ current_stage: "intake", artifacts: {}, runs: [] });
      if (api === base + "/artifacts" && request.method() === "POST") {
        await gate.promise;
        return json({ id: "saved" });
      }
      if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
      return json({ items: [], total: 0 });
    });
    await page.goto(origin + base + "/context/inputs");
    await page.getByLabel("Business requirements (BRD) uploads").locator('input[type="file"]:enabled').setInputFiles(
      Array.from({ length: 5 }, (_, i) => ({ name: `rule-${i}.txt`, mimeType: "text/plain", buffer: Buffer.from("Test rule") })),
    );
    await page.waitForFunction(() => window.uploadsStarted === 3);
    await page.getByRole("button", { name: "Account", exact: true }).click();
    await page.getByText("Sign out", { exact: true }).click();
    await page.getByRole("dialog", { name: "Sign out" }).getByRole("button", { name: "Sign out", exact: true }).click();
    await page.getByRole("heading", { name: "Sign in to AIAE" }).waitFor();
    gate.resolve();
    await page.waitForFunction(() => window.uploadsFinished >= 3);
    assert.equal(await page.evaluate(() => window.uploadsStarted), 3);
  } finally {
    gate.resolve();
    await browser.close();
  }
});
