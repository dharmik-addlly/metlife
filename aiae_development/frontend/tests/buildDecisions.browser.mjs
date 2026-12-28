import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const id = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${id}`;

test("the implementation plan shows why a task is blocked and where to review its tests", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(8000);
    const blocker = "No approved acceptance test verifies this task when it completes.";
    const tasks = [
      { task_id: "TASK-003", title: "Personal workspace isolation", description: "Show tasks owned by the signed-in user.",
        requirement_ids: ["REQ-003"], depends_on: [], readiness: "blocked", blockers: [blocker], test_ids: [] },
      { task_id: "TASK-004", title: "Task creation", description: "Create task records.",
        requirement_ids: ["REQ-004"], depends_on: ["TASK-003"], readiness: "proposed", test_ids: ["TC-009"] },
    ];
    const artifacts = Object.fromEntries(["context_package", "requirement_baseline", "architecture_design", "test_case_baseline",
      "html_prototype", "synthetic_dataset", "implementation_plan"].map((kind) => [kind, {
      artifact_id: kind, revision: 1, conversation_id: `${kind}-thread`,
      approvals: [{ role: "technical_owner", status: kind === "implementation_plan" ? "pending" : "approved" }],
    }]));
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const filename = resolve(dist, url.pathname.startsWith("/assets/") ? `.${url.pathname}` : "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", is_workspace_admin: true } });
      if (api === base) return json({ id, display_name: "Task planning", status: "active", current_stage: "planning",
        working_version_id: "working", current_user_roles: ["technical_owner"],
        review_gate_roles: { implementation_planning: ["technical_owner"] } });
      if (api === `${base}/lifecycle`) return json({ current_stage: "planning", artifacts, runs: [] });
      if (api.endsWith("/artifacts/implementation_plan/content")) return json({ plan: { tasks }, test_dependencies: [
        { test_id: "TC-009", status: "mapped", required_task_ids: ["TASK-003", "TASK-004"] },
      ] });
      if (api.endsWith("/implementation_plan/versions")) return json([artifacts.implementation_plan]);
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      return json([]);
    });

    await page.goto(`${origin}${base}/plan/plan`);
    const blocked = page.getByRole("row").filter({ hasText: "TASK-003" }).filter({ hasText: "Personal workspace isolation" });
    await blocked.getByText(blocker, { exact: true }).waitFor();
    await blocked.getByText("Tests that need this task are scheduled under TASK-004.").waitFor();
    assert.equal(await blocked.getByRole("link", { name: "Review test cases" }).getAttribute("href"), `${base}/cases/cases`);
    await page.getByRole("row").filter({ hasText: "Task creation" }).getByText("Waiting for TASK-003.").waitFor();
    await blocked.getByRole("button", { name: "View details for TASK-003" }).click();
    await page.getByRole("dialog", { name: "Task details" }).getByText(blocker, { exact: true }).waitFor();
  } finally {
    await browser.close();
  }
});

async function mockBuild(page, runs, taskActivity = () => ({ tasks: [] }), admin = true) {
  const artifact = { artifact_id: "plan", revision: 1,
    approvals: [{ role: "technical_owner", approver_id: "reviewer", status: "approved" }] };
  const artifacts = Object.fromEntries([
    "context_package", "requirement_baseline", "data_source_catalog",
    "data_mapping_feasibility", "data_flow_design", "entity_relationship_design",
    "architecture_design", "test_case_baseline", "html_prototype", "synthetic_dataset",
    "implementation_plan",
  ].map((kind) => [kind, { ...artifact, artifact_id: kind }]));
  await page.route("**/*", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (url.origin !== origin) return route.abort();
    if (!url.pathname.startsWith("/api/v1/")) {
      const filename = url.pathname.startsWith("/assets/")
        ? resolve(dist, `.${url.pathname}`) : resolve(dist, "index.html");
      assert.ok(filename.startsWith(dist + sep));
      return route.fulfill({ path: filename });
    }
    const api = url.pathname.slice("/api/v1".length);
    const json = (value) => route.fulfill({ json: value });
    if (api === "/auth/me") return json({ principal: {
      id: "reviewer", user_id: "reviewer", name: "Project Owner", is_workspace_admin: admin,
    } });
    if (api === base) return json({ id, display_name: "Decision review", status: "active",
      current_stage: "build", working_version_id: "working",
      current_user_roles: ["business_owner", "technical_owner"],
      review_gate_roles: { build: ["technical_owner"] },
      review_gate_approvers: { build: ["reviewer"] },
    });
    if (api === `${base}/lifecycle`) return json({
      current_stage: "build", artifacts,
      runs,
    });
    if (api.endsWith("/build/task-activity")) return json(taskActivity());
    if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
    return json({ items: [], total: 0 });
  });
}

test("Build chat records a pasted reply and keeps the unmatched part editable", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(8000);
    const replies = [];
    const scope = "build-decisions-0000000000000001";
    const first = "1. Use the existing telemetry service.";
    const second = "2. Include TC-004 in the plan.";
    const decision = { id: "DEC-0000000000000002", question: "Which telemetry service should we use?" };
    let answer = null;
    await mockBuild(page, [{ id: "build", action: "start_build", status: "failed", current_stage: "build" }]);
    await page.route("**/api/v1/**", async (route) => {
      const request = route.request();
      const api = new URL(request.url()).pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      const records = () => ({ scope_key: scope, can_answer: true, blocking_decision_ids: [],
        decisions: [{ ...decision, answer }] });
      if (api === `${base}/build/decisions`) return json(records());
      if (api === `${base}/build/decisions/reply`) {
        replies.push(request.postDataJSON());
        answer = first.slice(3);
        return json({ ...records(), handled: true, matched_count: 1, resumed: false,
          unsaved_parts: [second] });
      }
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        assert.fail("Build answers should not be sent to general chat.");
      }
      return route.fallback();
    });

    await page.goto(`${origin}${base}/build/tasks`);
    await page.getByRole("heading", { name: "Implementation tasks", exact: true }).waitFor();
    await page.getByRole("button", { name: "Conversation", exact: true }).click();
    const pane = page.getByRole("complementary", { name: "Conversation about Decision review" });
    await pane.getByText("Build decisions", { exact: true }).click();
    await pane.getByText(decision.question).waitFor();
    const draft = pane.getByRole("textbox", { name: "Ask AIAE about this system" });
    await draft.fill(`${first}\n\n${second}`);
    await pane.getByRole("button", { name: "Send", exact: true }).click();
    await pane.getByRole("status").filter({ hasText: "1 Build answer saved." }).waitFor();
    assert.equal(await draft.inputValue(), second);
    assert.deepEqual(replies, [{ scope_key: scope, message: `${first}\n\n${second}` }]);
    await pane.getByText(answer, { exact: false }).filter({ hasText: "Saved answer" }).waitFor();
  } finally {
    await browser.close();
  }
});

test("a running Build does not present unreviewed plan notes as open questions", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(8000);
    await mockBuild(page, [{ id: "build", action: "start_build", status: "running", current_stage: "build" }]);
    await page.route(`**${base}/build/decisions`, (route) => route.fulfill({ json: {
      scope_key: "scope", can_answer: true, blocking_decision_ids: [],
      decisions: [
        { id: "answered", question: "Who owns the report?", answer: "The reporting manager." },
        { id: "draft", question: "Which date field should be reviewed?", answer: null },
      ],
    } }));

    await page.goto(`${origin}${base}/build/tasks`);
    await page.getByRole("heading", { name: "Implementation tasks", exact: true }).waitFor();
    await page.getByRole("button", { name: "Conversation", exact: true }).click();
    const pane = page.getByRole("complementary", { name: "Conversation about Decision review" });
    await pane.getByText("Build decisions", { exact: true }).click();
    await pane.getByText("Who owns the report?").waitFor();
    assert.equal(await pane.getByText("Which date field should be reviewed?").count(), 0);
  } finally {
    await browser.close();
  }
});

test("a compound Build revision polls task activity and preserves earlier delivery receipts", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(10000);
    let nextStep = false;
    const previous = { at: "2026-12-13T08:00:00Z", run_id: "previous", sequence: 1,
      earlier_attempt: true, message: "The generated output did not pass validation in this attempt." };
    const task = { task_id: "TASK-001", title: "Intake", depends_on: [], requirement_ids: [],
      status: "in_progress", artifact_id: "earlier", last_merged_artifact_id: "earlier", logs: [previous],
      implementation_completed: true, revision_selected: true };
    const tasks = Array.from({ length: 12 }, (_, i) => i === 0 ? task : ({
      ...task, task_id: `TASK-${String(i + 1).padStart(3, "0")}`, title: `Feature ${i + 1}`,
      status: i < 5 ? "pending" : "completed", revision_selected: i < 5, logs: [],
      artifact_id: "discarded-draft", last_merged_artifact_id: "verified-delivery",
    }));
    await mockBuild(page, [
      { id: "decision", action: "decide_build", status: "completed", current_stage: "build", is_build_execution: false },
      { id: "correction", action: "decide_build", status: "running", current_stage: "build", is_build_execution: true },
      { id: "previous", action: "start_build", status: "completed", current_stage: "build", is_build_execution: true },
    ], () => ({ tasks, logs: nextStep ? [{
      at: "2026-12-13T08:03:00Z", run_id: "correction", sequence: 2, message: "Rechecking the corrected intake",
    }] : [] }));
    await page.goto(`${origin}${base}/build/tasks`);
    const workspace = page.getByRole("region", { name: "Code build" });
    await workspace.getByText("Build in progress", { exact: true }).waitFor();
    await workspace.getByRole("row", { name: /TASK-001/ }).getByText("Previously merged", { exact: true }).waitFor();
    await workspace.getByText("12 / 12", { exact: true }).waitFor();
    await workspace.getByText("tasks implemented", { exact: true }).waitFor();
    await workspace.getByText("Current revision · 0 / 5 selected tasks revalidated", { exact: true }).waitFor();
    const revision = workspace.getByRole("progressbar", { name: "Current revision progress" });
    assert.equal(await revision.getAttribute("max"), "5");
    assert.equal(await revision.getAttribute("value"), "0");
    const earlierTask = workspace.getByRole("row", { name: /TASK-006/ });
    await earlierTask.getByText("Previously passed", { exact: true }).waitFor();
    const evidenceRequest = page.waitForRequest((request) => request.url().includes("/build-tasks/"));
    await earlierTask.getByRole("button", { name: "View checks TASK-006" }).click();
    assert.ok((await evidenceRequest).url().endsWith("/build-tasks/verified-delivery"));
    await page.getByRole("button", { name: "Close", exact: true }).click();
    await page.getByRole("tab", { name: "Build activity" }).click();
    const timeline = page.getByRole("region", { name: "Build activity" });
    const history = timeline.getByRole("listitem").filter({ hasText: "did not pass validation" });
    await history.getByText("TASK-001 · Earlier attempt", { exact: true }).waitFor();
    assert.equal(await history.locator(".build-timeline__message").getAttribute("data-severity"), "neutral");
    nextStep = true;
    await timeline.getByText("Rechecking the corrected intake", { exact: true }).waitFor();
  } finally {
    await browser.close();
  }
});

test("a rejected repair identifies the current task and the next actor without asking a project question", async () => {
  const browser = await chromium.launch();
  try {
    for (const admin of [false, true]) {
      const page = await browser.newPage();
      page.setDefaultTimeout(8000);
      const run = { id: "failed-run", action: "start_build", status: "failed", current_stage: "build",
        error_code: "provider_invalid_response", technical_pause: true, is_build_execution: true,
        message: "Private diagnosis and source details" };
      const task = { task_id: "TASK-004", title: "Administrator setup", status: "needs_attention",
        requirement_ids: [], depends_on: [], logs: ["diagnosis", "task_needs_repair"].map((step, sequence) => ({
          step, sequence, run_id: run.id, at: "2026-12-13T08:00:00Z", message: "Checking task",
        })) };
      const previous = { ...task, task_id: "TASK-002", status: "stopped", logs: [] };
      await mockBuild(page, [run], () => ({ tasks: [previous, task] }), admin);
      await page.route(`**${base}/build/decisions`, (route) => route.fulfill({ json: {
        scope_key: "scope", can_answer: true, blocking_decision_ids: [],
        decisions: [{ id: "old", question: "Already answered?", answer: "Yes" },
          { id: "draft", question: "Unrelated plan question?" }],
      } }));
      await page.goto(`${origin}${base}/build/tasks?buildTab=tasks`);
      const workspace = page.getByRole("region", { name: "Code build" });
      const notice = workspace.getByRole("status").filter({ hasText: "No project decision is needed." });
      await notice.getByText(/generated output failed validation/i).waitFor();
      assert.match(await notice.innerText(), /TASK-004.*Administrator setup/);
      assert.match(await notice.innerText(), /Diagnosis/);
      assert.match(await notice.innerText(), admin ? /retry/i : /workspace administrator/i);
      assert.doesNotMatch(await notice.innerText(), /TASK-002/);
      assert.equal(await page.getByText(/Private diagnosis|View question/).count(), 0);
      assert.equal(await page.getByRole("button", { name: "Retry Build" }).count(), Number(admin));
      await notice.getByRole("button", { name: "View build activity" }).click();
      await page.getByRole("region", { name: "Build activity" }).waitFor();
      await page.getByRole("button", { name: "Conversation", exact: true }).click();
      const pane = page.getByRole("complementary", { name: "Conversation about Decision review" });
      await pane.getByText("Build decisions", { exact: true }).click();
      await pane.getByText("Already answered?").waitFor();
      assert.equal(await pane.getByText("Unrelated plan question?").count(), 0);
      await page.close();
    }
  } finally {
    await browser.close();
  }
});

test("technical Build pauses give business users status and administrators scoped check evidence", async () => {
  const browser = await chromium.launch();
  try {
    const savedId = "3c481bad-f1f7-482b-9879-9766c8b7d024";
    for (const admin of [false, true]) {
      const page = await browser.newPage();
      const run = { id: "stopped", action: "start_build", status: "failed", current_stage: "build",
        error_code: "build_checks_failed", is_build_execution: true, technical_pause: true,
        message: `TASK-002 did not pass its checks or review. Inspect /build-tasks/${savedId}` };
      const log = { at: "2026-12-13T08:00:00Z", sequence: 2, run_id: run.id,
        message: "Build is paused for technical review.", artifact_id: savedId };
      const task = { task_id: "TASK-002", title: "Validation", status: "needs_attention",
        artifact_id: "newer-snapshot", requirement_ids: [], depends_on: [], logs: [log] };
      await mockBuild(page, [run], () => ({ tasks: [task], logs: [] }), admin);
      await page.goto(`${origin}${base}/build/tasks`);
      const workspace = page.getByRole("region", { name: "Code build" });
      await workspace.getByText("The build checks or code review did not pass.", { exact: true }).waitFor();
      assert.equal(await workspace.getByText(/Inspect \/build-tasks/).count(), 0);
      assert.equal(await workspace.getByRole("button", { name: "View task details" }).count(), Number(admin));
      if (!admin) assert.equal(await page.getByRole("button", { name: "Retry Build" }).count(), 0);
      await page.getByRole("tab", { name: "Build activity" }).click();
      const timeline = page.getByRole("region", { name: "Build activity" });
      await timeline.getByText("Build is paused for technical review.", { exact: true }).waitFor();
      const savedChecks = timeline.getByRole("button", { name: "View saved checks" });
      assert.equal(await savedChecks.count(), Number(admin));
      if (admin) {
        const received = page.waitForRequest((r) => r.url().includes(`/build-tasks/${savedId}`));
        await savedChecks.click();
        await received;
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
});

test("a scheduled Build retry shows its eligibility time and supersedes a prior technical pause", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const previous = { id: "stopped", action: "start_build", status: "failed", current_stage: "build",
      error_code: "build_checks_failed", is_build_execution: true, technical_pause: true,
      message: "TASK-002 did not pass its checks or review. Inspect /build-tasks/old" };
    const retry = { id: "retry", action: "retry_current_step", status: "queued", current_stage: null,
      current_step: "build_retry_scheduled", retry_eligible_at: "2099-01-01T00:00:00Z", is_build_execution: true };
    const task = { task_id: "TASK-002", title: "Validation", status: "pending", requirement_ids: [], depends_on: [], logs: [] };
    await mockBuild(page, [retry, previous], () => ({ tasks: [task], logs: [] }), false);
    await page.goto(`${origin}${base}/build/tasks`);
    const workspace = page.getByRole("region", { name: "Code build" });
    await workspace.getByText("Retry scheduled", { exact: true }).waitFor();
    await workspace.getByText(/^Automatic retry eligible from /).waitFor();
    assert.equal(await workspace.getByText(/paused for technical review|Inspect \/build-tasks/i).count(), 0);
    assert.equal(await workspace.getByRole("button", { name: "View task details" }).count(), 0);
    assert.equal(await page.getByRole("button", { name: "Retry Build" }).count(), 0);
  } finally {
    await browser.close();
  }
});

test("a cancelled build keeps project progress and retry available", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(11000);
    const cancelled = { id: "old", action: "retry_current_step", status: "cancelled",
      current_stage: "build", is_build_execution: true };
    const tasks = ["TASK-001", "TASK-002"].map((task_id, i) => ({
      task_id, title: i ? "Create tasks" : "Registration", status: i ? "stopped" : "completed",
      requirement_ids: [], depends_on: [], logs: [],
    }));
    await mockBuild(page, [cancelled], () => ({ tasks, logs: [] }));
    await page.goto(`${origin}${base}/build/tasks`);
    const workspace = page.getByRole("region", { name: "Code build", exact: true });
    await workspace.getByText("Build stopped", { exact: true }).waitFor();
    await workspace.getByText("1 / 2", { exact: true }).waitFor();
    await workspace.getByRole("row", { name: /TASK-002/ }).getByText("Stopped", { exact: true }).waitFor();
    await workspace.getByRole("button", { name: "Retry Build" }).waitFor();
  } finally {
    await browser.close();
  }
});

test("Tasks shows the blocking Build questions and offers answers only to the assigned reviewer", async () => {
  const browser = await chromium.launch();
  try {
    const run = { id: "waiting", action: "start_build", status: "waiting_human", current_stage: "build",
      error_code: "build_decision_required", is_build_execution: true };
    const decisions = [
      { id: "draft", question: "Which telemetry service should we use?" },
      { id: "pending", question: "Who approves high-value transfers?" },
      { id: "saved", question: "What currency should the report use?", answer: "USD" },
      { id: "reopened", question: "Which payment method should be the default?", answer: "Card" },
    ];
    for (const canAnswer of [true, false]) {
      const page = await browser.newPage();
      page.setDefaultTimeout(8000);
      await mockBuild(page, [run]);
      await page.route(`**${base}/build/decisions`, (route) => route.fulfill({ json: {
        scope_key: "scope", can_answer: canAnswer, blocking_decision_ids: ["pending", "reopened"], decisions,
      } }));
      await page.goto(`${origin}${base}/build/tasks?buildTab=tasks`);
      const questions = page.getByRole("region", { name: "Required Build decisions" });
      await questions.getByText(decisions[1].question).waitFor();
      await questions.getByText(decisions[3].question).waitFor();
      assert.equal(await questions.getByRole("listitem").count(), 2);
      const answer = questions.getByRole("button", { name: "Answer in conversation" });
      if (canAnswer) {
        await answer.click();
        const chat = page.getByRole("complementary", { name: "Conversation about Decision review" });
        await chat.getByText(decisions[1].question, { exact: false }).waitFor();
        await chat.getByRole("button", { name: "Update answer" }).waitFor();
      } else {
        await questions.getByText(/assigned Build reviewer/).waitFor();
        assert.equal(await answer.count(), 0);
      }
      await page.close();
    }
  } finally {
    await browser.close();
  }
});

test("Tasks handles unavailable Build questions without promoting draft questions", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(8000);
    await mockBuild(page, [{ id: "waiting", action: "start_build", status: "waiting_human", current_stage: "build",
      error_code: "build_decision_required", is_build_execution: true }]);
    let failed = true;
    await page.route(`**${base}/build/decisions`, (route) => failed ? route.fulfill({ status: 503, json: {} })
      : route.fulfill({ json: { scope_key: "scope", can_answer: true, blocking_decision_ids: [],
        decisions: [{ id: "draft", question: "Which telemetry service should we use?" }] } }));
    await page.goto(`${origin}${base}/build/tasks?buildTab=tasks`);
    const error = page.getByRole("alert").filter({ hasText: "Could not load the required Build questions." });
    await error.waitFor();
    failed = false;
    await error.getByRole("button", { name: "Retry" }).click();
    await page.getByText("No pending Build questions are available.").waitFor();
    assert.equal(await page.getByText("Which telemetry service should we use?").count(), 0);
    assert.equal(await page.getByRole("button", { name: "Answer in conversation" }).count(), 0);
  } finally {
    await browser.close();
  }
});
