import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { resolve, sep } from "node:path";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = fileURLToPath(new URL("../dist", import.meta.url));
const id = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${id}`;

test("upload, approve, observe automatic build recovery, and open handover", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(15000);
    const errors = [];
    let authenticated = true;
    page.on("pageerror", (error) => errors.push(error.message));

    const commands = [];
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
    const question = {
      id: "context-question", question_batch_id: "context-batch", message_kind: "clarification_question",
      body: "Who assigns the lead owner?", sequence_no: 1, is_required: true,
    };
    const choices = [
      { ...question, id: "scope", sequence_no: 2, body: "Which records are affected?",
        question_answer_mode: "single_choice", suggested_answers_text: "One record\nAll related records" },
      { ...question, id: "channels", sequence_no: 3, body: "Which channels apply?",
        question_answer_mode: "multiple_choice", suggested_answers_text: "Email\nPhone" },
    ];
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
          const file = { id: "input-v1", system_id: id, kind: "source_document",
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
          assert.equal(command.package_artifact_id, "context-v1");
          assert.equal(command.decision, "approve");
          artifacts.context_package = saved("context-v1");
          stage = "requirements";
        } else if (command.action === "decide_final_tests") {
          assert.equal(command.artifact_id, "tests-v1");
          assert.equal(command.decision, "approve");
          artifacts.final_test_report = saved("tests-v1");
        } else {
          assert.fail(`Unexpected command ${command.action}`);
        }
        runs = [run];
        return json(run);
      }
      if (api.includes("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      if (api.startsWith(`${base}/agent-runs/`)) return json(runs[0]);
      if (api.endsWith("/conversations/context-v1-thread")) {
        return json({ id: "context-v1-thread", stage_key: "context", messages: { items: [question, ...choices], total: 3 } });
      }
      if (api.endsWith("/versions")) {
        const kind = api.split("/").at(-2);
        return json(artifacts[kind] ? [artifacts[kind]] : []);
      }
      if (api.endsWith("/artifacts/context-v1/content")) {
        return route.fulfill({ contentType: "text/plain", body: "# Project Scope\n\nAssign an owner to each lead." });
      }
      if (api.endsWith("/repository-connection")) return json({ connected: true });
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
    const select = (name) => page.getByRole("button", { name, exact: true });
    assert.equal(await select("One record").getAttribute("aria-pressed"), "false");
    await select("One record").click();
    await select("All related records").press("Enter");
    assert.equal(await select("One record").getAttribute("aria-pressed"), "false");
    assert.equal(await select("All related records").getAttribute("aria-pressed"), "true");
    assert.equal(await page.getByRole("textbox", { name: /Which records/ }).inputValue(), "All related records");
    await select("Email").click();
    await select("Phone").click();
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
    assert.deepEqual(commands.at(-1).answers, [
      { question_id: "context-question", custom_answer: "A sales manager." },
      { question_id: "scope", selected_answers: ["All related records"] },
      { question_id: "channels", selected_answers: ["Email", "Phone"] },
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
    await page.getByRole("button", { name: "Approve Context package" }).click();
    await page.waitForURL("**/requirements/review");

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
    await page.getByRole("button", { name: "Account", exact: true }).click();
    await page.getByText("Sign out", { exact: true }).click();
    await page.getByRole("heading", { name: "Sign in to AIAE" }).waitFor();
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
      if (api.endsWith("/repository-connection")) return json({ connected: true });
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

test("Test cases use the shared filter panel and keep the toolbar compact", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1512, height: 860 } });
    page.setDefaultTimeout(6000);
    const longWorkflow = "Authentication and session lifecycle across desktop and mobile devices";
    const cases = Array.from({ length: 27 }, (_, i) => [
      "## TC-" + String(i + 1).padStart(3, "0") + " · " + (i ? "Sign in with an existing account" : "Create an account"),
      "- **Category:** positive", "- **Requirements:** REQ-001",
      "- **Audience:** " + (i === 2 ? "technical" : "business"),
      "- **Mandatory:** " + (i === 1 ? "No" : "Yes"),
      i === 2 ? "" : "- **Business workflow:** " + (i ? longWorkflow : "Account registration"),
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
