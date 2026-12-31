import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const id = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${id}`;

test("saved Version 1 stays readable while Version 2 continues generating", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(8000);
    await page.addInitScript(() => {
      window.workflowStreams = [];
      window.EventSource = class extends EventTarget {
        constructor(url) {
          super();
          if (url.includes("/agent-runs/")) window.workflowStreams.push(this);
        }
        close() { this.closed = true; }
      };
    });
    const saved = { artifact_id: "data-v1", revision: 1, conversation_id: "data-thread",
      approvals: [{ role: "data_owner", status: "approved" }] };
    const run = { id: "data-v2-run", action: "revise_synthetic_data", status: "running",
      started_at: new Date(Date.now() - 70000).toISOString(),
      current_stage: "synthetic_data", message: "Generating Version 2", conversation_id: "data-thread" };
    const revised = { ...saved, artifact_id: "data-v2", revision: 2,
      approvals: [{ role: "data_owner", status: "pending" }] };
    let finished = false;
    let commands = 0;
    let savedReads = 0;
    let repositoryReads = 0;
    await page.route("**/*", async (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const filename = resolve(dist, url.pathname.startsWith("/assets/") ? `.${url.pathname}` : "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      if (request.method() !== "GET") commands += 1;
      const api = url.pathname.slice("/api/v1".length);
      if (api.endsWith("/artifacts/data-v1/content")) savedReads += 1;
      if (api === `${base}/github`) repositoryReads += 1;
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", is_workspace_admin: true } });
      if (api === base) return json({ id, display_name: "Version history test", status: "active",
        current_stage: "synthetic_data", working_version_id: "working", current_user_roles: ["data_owner"] });
      if (api === `${base}/lifecycle`) return json({ current_stage: "synthetic_data",
        artifacts: { synthetic_dataset: finished ? revised : saved },
        runs: [finished ? { ...run, status: "waiting_human" } : run] });
      if (api.endsWith("/synthetic_dataset/versions")) return json(finished ? [revised, saved] : [saved]);
      if (api.endsWith("/artifacts/data-v1/content")) return json({ title: "Saved Version 1",
        origin: "generated", tables: [{ entity_id: "ENT-001", columns: ["name"], rows: [["Version 1 saved row"]] }],
        scenario_coverage: [], limitations: [] });
      if (api === `${base}/artifacts`) return json({ items: [], total: 0 });
      if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
      return json([]);
    });

    await page.goto(`${origin}${base}/synthetic-data/data`);
    await page.locator("[data-run-progress]").getByText("AIAE working", { exact: true }).waitFor();
    assert.match(await page.getByRole("timer").innerText(), /Elapsed 1m \d+s/);
    await page.locator(`#app-system-sidebar a[href="${base}"]`).click();
    await page.getByRole("region", { name: "Project progress" }).waitFor();
    await page.goBack();
    await page.locator("[data-run-progress]").waitFor();
    const history = page.getByRole("button", { name: "Version history", exact: true });
    await history.click();
    await page.getByRole("menuitemradio", { name: "Version 1 (saved)", exact: true }).click();
    await page.waitForURL("**/synthetic-data/data?version=1");
    await page.getByText("Version 1 saved row", { exact: true }).waitFor();
    assert.equal(savedReads, 1, "the same saved artifact is reused on return");
    assert.equal(repositoryReads, 1, "returning to the same stage reuses its repository check");
    await page.locator("[data-run-progress]").waitFor({ state: "detached" });
    assert.equal(await page.locator("[data-content-page] [inert]").count(), 0);
    await page.waitForFunction(() => window.workflowStreams.length === 1);
    await page.evaluate(() => window.workflowStreams[0].dispatchEvent(new MessageEvent("workflow_progress", {
      data: JSON.stringify({ sequence: 1, payload: { message: "Checking Version 2 relationships", chunks_completed: 2, chunks_total: 5 } }),
    })));
    assert.equal(await page.evaluate(() => Boolean(window.workflowStreams[0].closed)), false);
    await history.click();
    await page.getByRole("menuitemradio", { name: "In progress", exact: true }).click();
    await page.waitForURL(`**${base}/synthetic-data/data`);
    await page.locator("[data-run-progress]").getByText("Checking Version 2 relationships", { exact: true }).first().waitFor();
    const progress = page.getByRole("progressbar", { name: "Current step progress" });
    assert.equal(await progress.getAttribute("value"), "2");
    assert.equal(await progress.getAttribute("max"), "5");
    assert.equal(await page.evaluate(() => window.workflowStreams.length), 1);
    await history.click();
    await page.getByRole("menuitemradio", { name: "Version 1 (saved)", exact: true }).click();
    await page.getByText("Version 1 saved row", { exact: true }).waitFor();
    finished = true;
    await page.evaluate(() => window.workflowStreams[0].dispatchEvent(new MessageEvent("agent_run_waiting", {
      data: JSON.stringify({ sequence: 2, payload: { message: "Version 2 is ready for review" } }),
    })));
    await history.click();
    await page.getByRole("menuitemradio", { name: "Version 2 (latest)", exact: true }).waitFor();
    await page.keyboard.press("Escape");
    assert.ok(page.url().endsWith("?version=1"));
    await page.getByText("Version 1 saved row", { exact: true }).waitFor();
    assert.equal(await page.locator("[data-run-progress]").count(), 0);
    assert.equal(commands, 0);
  } finally {
    await browser.close();
  }
});

async function mockRequirementsRun(page, gate) {
  page.setDefaultTimeout(8000);
  await page.addInitScript(() => {
    window.EventSource = class extends EventTarget {
      constructor(url) {
        super();
        if (url.includes("/agent-runs/")) window.workflowStream = this;
      }
      close() {}
    };
  });
  const run = { id: "requirements-run", action: "decide_context_package", status: "running",
    started_at: new Date(Date.now() - 1800000).toISOString(),
    stage_started_at: new Date(Date.now() - 75000).toISOString(), event_sequence: 44,
    current_stage: "requirements", message: "Saving the completed user stories", conversation_id: "requirements-thread" };
  const saved = { artifact_id: "requirements-v1", revision: 1, conversation_id: run.conversation_id,
    approvals: [{ role: "business_owner", assigned_user_id: "reviewer", status: "pending" }] };
  let terminalSent = false;
  let lifecycleReads = 0;
  await page.route("**/*", async (route) => {
    const { origin: requestOrigin, pathname } = new URL(route.request().url());
    if (requestOrigin !== origin) return route.abort();
    if (!pathname.startsWith("/api/v1/")) {
      const filename = resolve(dist, pathname.startsWith("/assets/") ? `.${pathname}` : "index.html");
      assert.ok(filename.startsWith(dist + sep));
      return route.fulfill({ path: filename });
    }
    const json = (value) => route.fulfill({ json: value });
    const api = pathname.slice("/api/v1".length);
    if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", is_workspace_admin: true } });
    if (api === base) return json({ id, display_name: "Requirements handoff", status: "active",
      current_stage: "requirements", working_version_id: "working", current_user_roles: ["business_owner"],
      review_gate_roles: { requirements: ["business_owner"] } });
    if (api === `${base}/lifecycle`) {
      lifecycleReads += 1;
      const ready = terminalSent;
      if (ready) await gate;
      return json({ current_stage: "requirements", artifacts: ready ? { requirement_baseline: saved } : {},
        runs: [ready ? { ...run, status: "waiting_human" } : run] });
    }
    if (api.endsWith("/requirement_baseline/versions")) return json([saved]);
    if (api.endsWith("/artifacts/requirements-v1/content")) {
      return route.fulfill({ contentType: "text/plain", body: "# Business requirements\n\n## REQ-001 · Save a task\n\nAs a user, I want to save a task, so that I can track it." });
    }
    if (api === `${base}/artifacts`) return json({ items: [], total: 0 });
    if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
    return json([]);
  });

  return {
    run, saved,
    get lifecycleReads() { return lifecycleReads; },
    finish() { terminalSent = true; },
  };
}

test("held Business Requirements show the affected story and allow feedback and a review retry only", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    const fixture = await mockRequirementsRun(page);
    fixture.finish();
    const { saved } = fixture;
    const finding = { item_key: "REQ-001", scenario_id: "REQ-001-SC-08",
      location: "/requirements/0/acceptance_scenarios/7/then", severity: "material",
      issue: "The saved task has no owner.", correction: "Record the owner when the task is saved." };
    saved.review_findings = [finding];
    const requests = [];
    let workingReads = 0;
    let interruptedRun;
    await page.route(`${origin}/api/v1${base}/**`, async (route) => {
      const request = route.request();
      const path = new URL(request.url()).pathname;
      if (path.endsWith("/lifecycle") && interruptedRun) {
        return route.fulfill({ json: { current_stage: "requirements", artifacts: { requirement_baseline: saved },
          runs: [interruptedRun] } });
      }
      if (path.endsWith(`/artifacts/${saved.artifact_id}/content`)) {
        const scenarios = Array.from({ length: 9 }, (_, i) =>
          `### REQ-001-SC-0${i + 1} · Positive · Save task ${i + 1}\n- **Given:** A draft\n- **When:** Saved\n- **Then:** It is recorded.`);
        return route.fulfill({ contentType: "text/plain", body: [
          "# Business requirements", "## REQ-001 · Save a task", "- **Priority:** must",
          "- **Description:** As a user, I want to save a task.", ...scenarios,
        ].join("\n\n") });
      }
      if (path.endsWith("/working-draft")) workingReads++;
      if (request.method() !== "POST") return route.fallback();
      const command = request.postDataJSON();
      requests.push(command);
      if (path.endsWith("/change-requests")) return route.fulfill({ json: command });
      assert.ok(path.endsWith("/agent-runs"));
      return route.fulfill({ json: { id: "recheck", status: "queued", action: command.action } });
    });
    const reviewUrl = `${origin}${base}/requirements/review`;
    await page.goto(reviewUrl);
    const stories = page.getByRole("region", { name: "Business requirements" });
    await stories.getByRole("row", { name: /Save a task/ }).waitFor();
    await page.getByText("Approval on hold", { exact: true }).waitFor();
    const issues = stories.getByRole("list", { name: "Unresolved business requirements issues" });
    await issues.getByText(finding.issue).waitFor();
    await issues.getByText(finding.correction).waitFor();
    assert.equal(await page.getByRole("button", { name: /^(Approve|Edit REQ-001)$/ }).count(), 0);
    await issues.getByRole("button", { name: "View affected story REQ-001 · REQ-001-SC-08" }).click();
    const story = page.getByRole("dialog", { name: "Requirement details" });
    const target = story.getByRole("heading", { name: /REQ-001-SC-08/ });
    await target.waitFor();
    assert.equal(await target.getAttribute("aria-current"), "true");
    await page.waitForFunction((node) => {
      const area = node.closest(".drawer-body").getBoundingClientRect();
      const heading = node.getBoundingClientRect();
      return heading.top >= area.top - 1 && heading.bottom <= area.bottom + 1;
    }, await target.elementHandle());
    assert.equal(await story.getByRole("button", { name: "Edit requirement" }).count(), 0);
    await story.getByRole("button", { name: "Request changes" }).click();
    const form = page.getByLabel("Linked change request");
    await form.getByPlaceholder("Describe the change…").fill("Use the assigned owner.");
    await form.getByRole("button", { name: "Send change request" }).click();
    await form.getByText("Request recorded. No new version was created.").waitFor();
    assert.equal(requests[0].comment, "REQ-001 · Use the assigned owner.");
    assert.equal(requests[0].start_revision, undefined);

    for (const interrupted of [false, true]) {
      saved.review_incomplete = interrupted;
      saved.review_findings = interrupted ? [] : [finding];
      await page.goto(`${reviewUrl}?draft=${saved.artifact_id}`);
      if (interrupted) await page.getByText(/Review interrupted/).waitFor();
      const recheck = page.getByRole("button", { name: interrupted ? "Recheck draft" : "Fix and recheck" });
      await recheck.waitFor();
      assert.equal(await page.getByRole("button", { name: /^(Approve|Submit for review)$/ }).count(), 0);
      await Promise.all([page.waitForResponse(`${origin}/api/v1${base}/agent-runs`), recheck.click()]);
      assert.deepEqual(requests.at(-1), {
        action: "decide_requirements", conversation_id: saved.conversation_id, artifact_id: saved.artifact_id,
        decision: "request_changes", revise_after_request: true,
        comment: "Resolve the outstanding Business Requirements review findings and recheck the affected stories.",
      });
    }
    assert.equal(requests.length, 3);
    saved.approvals[0].status = "changes_requested";
    for (const [status, button, action] of [
      ["waiting_human", "Generate revision", "revise_requirements"],
      ["cancelled", "Retry", "retry_current_step"],
    ]) {
      interruptedRun = { ...fixture.run, action: "decide_requirements", status };
      await page.goto(reviewUrl);
      const resume = page.getByRole("button", { name: button, exact: true });
      await resume.waitFor();
      assert.equal(await page.getByRole("button", { name: /recheck|^(Approve|Edit REQ-001)$/i }).count(), 0);
      await Promise.all([page.waitForResponse(`${origin}/api/v1${base}/agent-runs`), resume.click()]);
      assert.deepEqual(requests.at(-1), { action, conversation_id: saved.conversation_id });
    }
    assert.equal(workingReads, 0, "Held drafts must not load editable copies");
    interruptedRun = undefined;
    saved.approvals[0].status = "pending";
    saved.review_incomplete = false;
    await page.goto(reviewUrl);
    await page.getByRole("button", { name: "Approve", exact: true }).waitFor();
    await stories.getByRole("button", { name: "Edit REQ-001" }).waitFor();
    assert.equal(await page.getByRole("button", { name: /recheck/i }).count(), 0);
  } finally {
    await browser.close();
  }
});

test("Requirements refresh keeps the loading message visible during authentication and project loading", async () => {
  const browser = await chromium.launch();
  const reads = [["/auth/me", Promise.withResolvers()], [base, Promise.withResolvers()]];
  try {
    const page = await browser.newPage();
    const fixture = await mockRequirementsRun(page);
    fixture.finish();
    await page.goto(`${origin}${base}/requirements/review`);
    const requirement = page.getByText("Save a task", { exact: true });
    await requirement.waitFor();
    const loading = page.getByRole("status").filter({ hasText: /^Loading…$/ });
    for (const [path, gate] of reads) {
      const url = `${origin}/api/v1${path}`;
      await page.route(url, async (route) => {
        await gate.promise;
        await route.fallback();
      }, { times: 1 });
      await Promise.all([page.waitForRequest(url), page.reload({ waitUntil: "domcontentloaded" })]);
      for (const viewport of [{ width: 1366, height: 768 }, { width: 390, height: 844 }]) {
        await page.setViewportSize(viewport);
        const bounds = await loading.evaluate(async (status) => {
          // A clipped loader can still have a nonempty layout box.
          const visible = await new Promise((resolve) => {
            const observer = new IntersectionObserver(([entry]) => {
              observer.disconnect();
              resolve(entry.intersectionRatio);
            });
            observer.observe(status);
          });
          const box = status.closest(".content-loader").getBoundingClientRect();
          return { visible, x: box.left + box.width / 2, y: box.top + box.height / 2,
            width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight };
        });
        assert.equal(bounds.visible, 1, `Loading text clipped while waiting for ${url}`);
        assert.ok(Math.abs(bounds.x - viewport.width / 2) <= 1 && Math.abs(bounds.y - viewport.height / 2) <= 1);
        assert.ok(bounds.width <= viewport.width && bounds.height <= viewport.height);
      }
      gate.resolve();
      await requirement.waitFor();
      assert.equal(await loading.count(), 0);
    }
  } finally {
    for (const [, gate] of reads) gate.resolve();
    await browser.close();
  }
});

test("lifecycle follows new workflow milestones and falls back to polling after disconnect", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage();
    await page.clock.install();
    const fixture = await mockRequirementsRun(page);
    const emit = (type, sequence, payload = {}) => page.evaluate(({ type, sequence, payload }) => {
      window.workflowStream.dispatchEvent(new MessageEvent(type, { data: JSON.stringify({ sequence, payload }) }));
    }, { type, sequence, payload });
    const lifecycleResponse = () => page.waitForResponse((response) => response.url().endsWith(`${base}/lifecycle`));

    await page.goto(`${origin}${base}/requirements/review`);
    await page.locator("[data-run-progress]").waitFor();
    await page.waitForFunction(() => window.workflowStream?.onopen);
    await page.evaluate(() => window.workflowStream.onopen());
    assert.equal(fixture.lifecycleReads, 1);
    await page.locator(`#app-system-sidebar a[href="${base}"]`).click();
    await page.getByRole("region", { name: "Project progress" }).waitFor();
    await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now()) + 500));
    assert.equal(fixture.lifecycleReads, 1, "navigation should reuse the project snapshot");

    // The initial lifecycle read already covers all events through sequence 44.
    await emit("agent_run_started", 1, { message: "Work has started" });
    await emit("context_approval_recorded", 44);
    await emit("workflow_progress", 45, { step: "task_completed", message: "Task saved" });
    await page.clock.runFor(35000);
    assert.equal(fixture.lifecycleReads, 1, "replay, task progress and a healthy stream need no lifecycle GETs");

    await emit("requirements_completed", 46);
    await emit("requirements_approval_recorded", 47);
    await page.clock.runFor(200);
    assert.equal(fixture.lifecycleReads, 1, "a burst of changes should wait for a single refresh");
    const [stage] = await Promise.all([lifecycleResponse(), page.clock.runFor(500)]);
    await stage.finished();
    await page.clock.runFor(500);
    assert.equal(fixture.lifecycleReads, 2, "message-free stage events should refresh once");

    await page.evaluate(() => window.workflowStream.onerror());
    const [fallback] = await Promise.all([lifecycleResponse(), page.clock.runFor(6000)]);
    await fallback.finished();
    assert.ok(fixture.lifecycleReads > 2, "disconnect should restore fallback polling");
    await page.evaluate(() => window.workflowStream.onopen());
    await page.clock.runFor(1000);
    const afterRecovery = fixture.lifecycleReads;
    await page.clock.runFor(35000);
    assert.equal(fixture.lifecycleReads, afterRecovery, "reconnecting should stop fallback polling");

    fixture.finish();
    const [terminal] = await Promise.all([
      lifecycleResponse(),
      emit("agent_run_waiting", 48, { message: "Ready for your approval" }),
    ]);
    await terminal.finished();
    await page.clock.runFor(500);
    assert.equal(fixture.lifecycleReads, afterRecovery + 1, "terminal events refresh immediately");
  } finally {
    await browser.close();
  }
});

test("Requirements hand off to review while the previous running snapshot is still visible", async () => {
  const browser = await chromium.launch();
  let releaseLifecycle;
  const gate = new Promise((resolve) => { releaseLifecycle = resolve; });
  try {
    const page = await browser.newPage();
    const fixture = await mockRequirementsRun(page, gate);
    const { run } = fixture;
    await page.goto(`${origin}${base}/requirements/review`);
    const progress = page.locator("[data-run-progress]");
    await progress.getByText("AIAE working", { exact: true }).waitFor();
    assert.match(await progress.getByRole("timer").textContent(), /^Elapsed 1m /);
    await page.evaluate(() => window.workflowStream.dispatchEvent(new MessageEvent("workflow_progress", {
      data: JSON.stringify({ sequence: 12, payload: { stage: "context", message: "Creating the package" } }),
    })));
    await progress.locator("header").getByText(run.message, { exact: true }).waitFor();
    await page.getByRole("button", { name: "Expand navigation" }).click();
    await page.waitForFunction(() => {
      const sidebar = document.querySelector("#app-system-sidebar").getBoundingClientRect();
      const overlay = document.querySelector("[data-run-progress]").getBoundingClientRect();
      return sidebar.width >= 263 && overlay.left >= sidebar.right - 1
        && overlay.right <= window.innerWidth + 1;
    });
    await page.waitForFunction(() => window.workflowStream);
    const refetch = page.waitForRequest((request) => request.url().endsWith(`${base}/lifecycle`));
    fixture.finish();
    await page.evaluate(() => window.workflowStream.dispatchEvent(new MessageEvent("agent_run_waiting", {
      data: JSON.stringify({ sequence: 45, payload: { message: "Ready for your approval" } }),
    })));
    await refetch;
    await page.getByRole("status").filter({ hasText: "Ready for your approval" }).waitFor();
    assert.equal(await page.locator("[data-content-page] [inert]").count(), 0);
    assert.equal(await progress.count(), 0);
    assert.equal(await page.getByRole("complementary", { name: "System" }).getByText("Working", { exact: true }).count(), 0);

    releaseLifecycle();
    const requirement = page.getByText("Save a task", { exact: true });
    await requirement.waitFor();
    const sidebar = page.locator("#app-system-sidebar");
    const sidebarBounds = await sidebar.boundingBox();
    assert.ok((await requirement.boundingBox()).x >= sidebarBounds.x + sidebarBounds.width);
    const approval = page.getByRole("button", { name: "Approve", exact: true });
    await approval.waitFor();
    assert.equal(await approval.isEnabled(), true);
    assert.equal(await progress.count(), 0);
  } finally {
    releaseLifecycle();
    await browser.close();
  }
});

test("a failed worker event stops the progress panel before lifecycle polling catches up", () => checkFailedWorker(false));
test("source indexing shows per-file progress and restores an actionable failure after reload", () => checkFailedWorker(true));

async function checkFailedWorker(indexing) {
  const browser = await chromium.launch();
  let releaseMissingStatus;
  const gate = new Promise((resolve) => { releaseMissingStatus = resolve; });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(10000);
    await page.addInitScript(() => {
      window.EventSource = class extends EventTarget {
        constructor(url) {
          super();
          if (url.includes("/agent-runs/")) window.workflowStream = this;
        }
        close() { this.closed = true; }
      };
    });
    const run = { id: "synthetic-run", action: "start_synthetic_data", status: "running",
      current_stage: "synthetic_data", message: "Work has started", conversation_id: "synthetic-thread" };
    const scope = indexing ? { action: "start_context", current_stage: "clarification" } : {};
    Object.assign(run, scope);
    const stage = indexing ? "context" : "synthetic_data";
    const path = indexing ? "context/clarification" : "synthetic-data/data";
    const code = indexing ? "source_evidence_incomplete" : "provider_invalid_response";
    const failure = indexing ? "AI provider is temporarily unavailable." : "The AI response could not be validated.";
    const role = indexing ? "business_owner" : "data_owner";
    let terminalSent = false;
    let terminalRefetches = 0;
    await page.route("**/*", async (route) => {
      const { origin: requestOrigin, pathname } = new URL(route.request().url());
      if (requestOrigin !== origin) return route.abort();
      if (!pathname.startsWith("/api/v1/")) {
        const filename = resolve(dist, pathname.startsWith("/assets/") ? `.${pathname}` : "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const json = (value) => route.fulfill({ json: value });
      const api = pathname.slice("/api/v1".length);
      if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", is_workspace_admin: true } });
      if (api === base) return json({ id, display_name: "Progress test", status: "active", current_stage: stage, working_version_id: "working", current_user_roles: [role], review_gate_roles: { [stage]: [role] } });
      if (api === `${base}/lifecycle`) {
        const failed = terminalSent;
        if (failed) { terminalRefetches += 1; await gate; }
        return json({ current_stage: stage, clarification: null, artifacts: {}, runs: [failed ? { ...run, status: "failed", error_code: code, message: failure } : run] });
      }
      if (api === `${base}/artifacts` || api === "/systems" || api.endsWith("/members")) return json({ items: [], total: 0 });
      return json([]);
    });

    await page.goto(`${origin}${base}/${path}`);
    const panel = page.locator("[data-run-progress] > section");
    await panel.getByText("AIAE working", { exact: true }).waitFor();
    await panel.getByRole("button", { name: "Stop", exact: true }).waitFor();
    await page.waitForFunction(() => window.workflowStream);
    if (indexing) {
      const update = async (sequence, payload) => page.evaluate(([sequence, payload]) => {
        window.workflowStream.dispatchEvent(new MessageEvent("workflow_progress", { data: JSON.stringify({ sequence, payload }) }));
      }, [sequence, payload]);
      await update(1, { stage: "clarification", step: "indexing_source_sections", message: "Indexed 4 of 12 sections in Rules.pdf", chunks_completed: 4, chunks_total: 12, documents_completed: 36, documents_total: 100 });
      await panel.getByText("Document 37 of 100", {exact: true}).waitFor();
      assert.equal(await panel.getByRole("progressbar", {name: "Source sections indexed"}).getAttribute("value"), "4");
      await update(2, { stage: "clarification", step: "indexing_source_documents", message: "Indexed 100 pages in Rules.pdf", documents_completed: 37, documents_total: 100 });
      await panel.getByText("37 of 100 documents indexed", {exact: true}).waitFor();
      assert.equal(await panel.getByRole("listitem").count(), 1);
    }
    terminalSent = true;
    await page.evaluate(([code, failure, indexing]) => {
      const send = (type, sequence, payload) => window.workflowStream.dispatchEvent(new MessageEvent(type, {
        data: JSON.stringify({ sequence, payload }),
      }));
      if (!indexing) send("workflow_progress", 1, {message: "Checking fixture counts"});
      send("workflow_failed", 3, {error_code: code, message: failure});
    }, [code, failure, indexing]);
    await panel.getByText("Run stopped", { exact: true }).waitFor();
    assert.equal(await panel.getAttribute("aria-busy"), "false");
    assert.equal(await panel.getByRole("button", { name: "Stop", exact: true }).count(), 0);
    const visibleFailure = indexing ? /selected source could not be read or verified.*Inputs.*retry/ : failure;
    await panel.getByText(visibleFailure).waitFor();
    assert.equal(await page.evaluate(() => window.workflowStream.closed), true);
    releaseMissingStatus();
    await panel.waitFor({ state: "hidden" });
    if (indexing) {
      await page.getByRole("button", { name: "Review Inputs", exact: true }).waitFor();
      await page.reload();
      await page.getByText(visibleFailure).waitFor();
      await page.getByRole("button", { name: "Review Inputs", exact: true }).click();
      await page.waitForURL(`**${base}/context/inputs`);
    } else {
      await page.getByRole("button", { name: "Retry", exact: true }).waitFor();
    }
    assert.ok(terminalRefetches > 0);
  } finally {
    releaseMissingStatus();
    await browser.close();
  }
}

test("Data Flow approval hands off directly to ER while the worker starts", () => checkDesignHandoff("flow"));
test("Data Flow opens and refreshes to Complete flow with saved workflows", () => checkDesignHandoff("view"));
test("Field Mapping follows live Data Flow progress before lifecycle refresh", () => checkDesignHandoff("mapping"));
test("a saved Data Flow with unresolved issues stays visible and offers a targeted recheck", () => checkDesignHandoff("flow", [
  { item_key: "STEP-001", issue: "New recipient was not verified.", correction: "Verify the revised address." },
  { item_key: null, issue: "Eligibility relies on outdated facts.", correction: "Save corrected facts first." },
]));
test("an interrupted Data Flow review can be resumed without approval", () => checkDesignHandoff("flow", [
  { item_key: null, issue: "The review did not finish.", correction: "Recheck the saved draft." },
], true));

async function checkDesignHandoff(step, findings, incomplete = false) {
  const mapping = step === "mapping";
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(8000);
    await page.addInitScript(() => {
      localStorage.setItem("aiae-system-sidebar-collapsed", "0");
      window.EventSource = class extends EventTarget {
        constructor(url) {
          super();
          if (url.includes("/agent-runs/")) window.decisionStream = this;
        }
        close() {}
      };
    });
    const routes = [];
    page.on("framenavigated", (frame) => {
      if (frame === page.mainFrame()) routes.push(new URL(frame.url()).pathname);
    });
    const pendingKind = mapping ? "data_mapping_feasibility" : "data_flow_design";
    const source = mapping ? "/data/mapping" : "/data/flow";
    const artifacts = Object.fromEntries(["context_package", "requirement_baseline", "data_source_catalog",
      "data_mapping_feasibility", ...(mapping ? [] : ["data_flow_design"])].map((kind) => [kind, {
      artifact_id: kind, revision: 1, conversation_id: "design-thread",
      approvals: [{ role: "data_owner", status: kind === pendingKind ? "pending" : "approved" }],
    }]));
    if (findings) Object.assign(artifacts.data_flow_design, { review_findings: findings, review_incomplete: incomplete });
    const runs = [];
    const displayLabels = {};
    let verificationReads = 0;
    let lifecycleReads = 0;
    let runReads = 0;
    await page.route("**/*", (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const filename = resolve(dist, url.pathname.startsWith("/assets/") ? `.${url.pathname}` : "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { id: "owner", user_id: "owner", is_workspace_admin: true } });
      if (api === base) return json({ id, display_name: "Flow approval", status: "active", current_stage: "data_design",
        working_version_id: "working", current_user_roles: ["data_owner"], review_gate_roles: { data_mapping: ["data_owner"], data_flow: ["data_owner"] } });
      if (api === `${base}/lifecycle`) {
        lifecycleReads += 1;
        return json({ artifacts, runs, current_stage: "data_design" });
      }
      if (api === `${base}/agent-runs/approve-flow`) {
        runReads += 1;
        return json(runs[0]);
      }
      if (api === `${base}/agent-runs` && request.method() === "POST") {
        const command = request.postDataJSON();
        if (findings) assert.deepEqual(command, {
          action: "decide_data_design", step: "flow", conversation_id: "design-thread", artifact_id: "data_flow_design",
          decision: "request_changes", revise_after_request: true,
          comment: "Resolve the outstanding Data Flow review findings and recheck the affected paths.",
        });
        else assert.equal(command.decision, "approve");
        runs.push({ id: "approve-flow", action: command.action, data_design_step: command.step, status: "queued" });
        return json(runs[0]);
      }
      if (api.endsWith("/artifacts/data_mapping_feasibility/content")) return json({ mappings: [], target_entities: [], feature_feasibility: [], unmapped_fields: [] });
      if (api.endsWith("/artifacts/data_flow_design/design-checks")) {
        verificationReads += 1;
        return json({ groups: [{ check: "independent_review", reused: true, items: ["REQ-001-SC-11"] }] });
      }
      if (api.endsWith("/data-flows/data_flow_design/label")) {
        const edit = request.postDataJSON();
        assert.equal(request.method(), "PUT");
        assert.equal(edit.expected, "Receive the record");
        displayLabels[edit.key] = edit.label;
        return json({ key: edit.key, label: edit.label });
      }
      if (api.endsWith("/data-flows/data_flow_design/review")) return json({
        display_labels: displayLabels, start_step_id: "STEP-001",
        steps: [
          { step_id: "STEP-001", name: "Receive the record", kind: "action",
            transitions: [{ to_step_id: "STEP-002", condition: "Record received" }] },
          { step_id: "STEP-002", name: "Save the record", kind: "outcome", transitions: [] },
        ],
        workflows: [{ label: "Save record", entry_step_id: "STEP-002", branches: [] }],
      });
      if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
      return json([]);
    });
    await page.goto(origin + base + source);
    if (step === "view") {
      const workflow = page.getByRole("button", { name: "Workflow", exact: true });
      const intake = page.locator('.react-flow__node[data-id="STEP-001"]');
      const saved = page.locator('.react-flow__node[data-id="STEP-002"]');
      const checkComplete = async () => {
        await intake.waitFor();
        await saved.waitFor();
        assert.equal(await workflow.innerText(), "Complete flow");
      };
      await checkComplete();
      await page.getByRole("button", { name: "Rename label" }).click();
      await page.getByLabel("Display label").fill("Review incoming record");
      await page.getByRole("button", { name: "Save label" }).click();
      await intake.getByText("Review incoming record").waitFor();
      assert.deepEqual(runs, []);
      await workflow.click();
      await page.getByRole("menuitemradio", { name: "Save record", exact: true }).click();
      await intake.waitFor({ state: "detached" });
      await saved.waitFor();
      assert.equal(await workflow.innerText(), "Save record");
      await page.reload();
      await checkComplete();
      assert.equal(verificationReads, 0);
      await page.getByRole("button", { name: "Version history", exact: true }).click();
      await page.getByRole("menuitemradio", { name: "View verification details" }).click();
      await page.getByText("Independent review · Reused").waitFor();
      await page.getByText("REQ-001-SC-11").waitFor();
      assert.equal(verificationReads, 1);
      return;
    }
    const approve = page.getByRole("button", { name: "Approve", exact: true });
    if (findings) {
      const problems = page.getByRole("list", { name: "Unresolved data flow issues" });
      await problems.waitFor();
      for (const { issue, correction } of findings) {
        await problems.getByText(issue).waitFor();
        await problems.getByText(correction).waitFor();
      }
      await page.getByText("Approval on hold", { exact: true }).waitFor();
      assert.equal(await approve.count(), 0);
      assert.equal(await page.getByText(/One approval required/).count(), 0);
      await page.getByRole("button", { name: "Request changes", exact: true }).waitFor();
      await page.locator(".react-flow__node").first().waitFor();
      await page.getByRole("button", { name: "Full screen", exact: true }).click();
      await page.getByRole("dialog", { name: "Workflow diagram full screen" }).getByText(findings[0].issue).waitFor();
      await page.getByRole("button", { name: "Exit full screen" }).click();
      await page.getByRole("button", { name: incomplete ? "Recheck draft" : "Fix and recheck" }).click();
    } else await approve.click();
    const working = page.locator("#lifecycle-design a").filter({ hasText: "Working" });
    await working.waitFor();
    assert.equal(await working.getAttribute("href"), base + source);
    if (findings) {
      assert.equal(runs.length, 1);
      assert.equal(new URL(page.url()).pathname, base + source);
      return;
    }
    await page.waitForFunction(() => window.decisionStream?.onopen);
    await page.evaluate(() => window.decisionStream.onopen());
    assert.equal(lifecycleReads, 2, "initial snapshot plus one shared submission read");
    if (mapping) {
      // Keep returning the queued lifecycle snapshot while the stream advances.
      await page.evaluate(() => window.decisionStream.dispatchEvent(new MessageEvent("workflow_progress", {
        data: JSON.stringify({ sequence: 14, payload: { stage: "data_flow", step: "drafting", message: "Creating data flow" } }),
      })));
      await page.waitForURL("**/data/flow");
      assert.equal(await working.getAttribute("href"), base + "/data/flow");
      const panel = page.locator("[data-run-progress]");
      await panel.getByRole("heading", { name: "Data flow", exact: true }).waitFor();
      await panel.getByRole("status").getByText("Creating data flow").waitFor();
      assert.equal(runs.length, 1);
      return;
    }
    Object.assign(artifacts.data_flow_design.approvals[0], { status: "approved", approver_id: "owner" });
    Object.assign(runs[0], { status: "running", current_stage: "data_design" });
    await page.evaluate(() => window.decisionStream.dispatchEvent(new MessageEvent("data_design_approval_recorded", {
      data: JSON.stringify({ sequence: 2, payload: { approval_id: "approved-flow" } }),
    })));
    await page.waitForURL("**/data/model");
    assert.equal(await working.getAttribute("href"), base + "/data/model");
    await page.locator("[data-run-progress]").waitFor();
    await page.getByText("Data flow approved", { exact: true }).waitFor();
    assert.equal(lifecycleReads, 3, "the approval toast and stage transition share one lifecycle read");
    assert.equal(runReads, 0, "the lifecycle snapshot already contains the decision run");
    assert.ok(!routes.includes(base + "/data/mapping"));
  } finally {
    await browser.close();
  }
}
