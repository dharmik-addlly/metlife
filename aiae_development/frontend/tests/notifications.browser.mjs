import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${project}`;
const notice = (id, version, state, read = false) => ({
  id, kind: "approval_required", title: "Review and approval required: Business requirements",
  section: "Business requirements", section_revision: version, state,
  requires_action: state === "active", system_id: project, project_name: "Lead management",
  occurred_at: "2026-12-11T10:00:00Z", read_at: read ? "2026-12-11T10:00:00Z" : null,
  notification_ids: [id], opens_details: true, section_count: 1,
});

async function verifyLiveNotificationReads(page, reads) {
  await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now()) + 500));
  const expected = reads();
  const expectRefresh = async (milliseconds, message) => {
    const [count, list] = await Promise.all([
      page.waitForResponse((response) => response.url().endsWith("/notifications/unread-count")),
      page.waitForResponse((response) => new URL(response.url()).pathname === "/api/v1/notifications"),
      page.clock.runFor(milliseconds),
    ]);
    await Promise.all([count.finished(), list.finished()]);
    await page.clock.runFor(500);
    expected.count += 1;
    expected.list += 1;
    assert.deepEqual(reads(), expected, message);
  };

  await page.evaluate(() => window.dispatchEvent(new Event("aiae:workflow-changed")));
  await page.clock.runFor(65000);
  assert.deepEqual(reads(), expected, "a healthy stream needs no workflow or idle refresh");
  const setHidden = (hidden) => page.evaluate((value) => {
    Object.defineProperty(document, "hidden", { configurable: true, value });
    document.dispatchEvent(new Event("visibilitychange"));
  }, hidden);
  const connections = await page.evaluate(() => window.notificationConnections);
  await setHidden(true);
  await page.evaluate(() => window.dispatchEvent(new Event("aiae:workflow-changed")));
  await page.clock.runFor(65000);
  assert.equal(await page.evaluate(() => window.notificationStream.readyState), 2);
  assert.equal(await page.evaluate(() => window.notificationConnections), connections);
  assert.deepEqual(reads(), expected, "a hidden tab does not poll or reconnect");
  await setHidden(false);
  await expectRefresh(500, "returning to the tab reconciles missed notices once");
  assert.equal(await page.evaluate(() => window.notificationConnections), connections + 1);
  await page.evaluate(() => {
    for (let i = 0; i < 5; i++) window.notificationStream.dispatchEvent(new Event("notifications-changed"));
  });
  await page.clock.runFor(199);
  assert.deepEqual(reads(), expected, "a burst waits for the refresh window");
  await expectRefresh(1, "one burst refreshes the badge and open inbox once");

  for (const failure of ["notifications-offline", "error"]) {
    await page.evaluate((type) => {
      if (type === "error") window.notificationStream.onerror();
      else window.notificationStream.dispatchEvent(new Event(type));
    }, failure);
    await page.clock.runFor(500);
    await expectRefresh(31000, `${failure} restores fallback polling`);
    await page.evaluate(() => window.notificationStream.dispatchEvent(new Event("notifications-ready")));
    await expectRefresh(500, "recovery reconciles missed notices once");
    await page.clock.runFor(65000);
    assert.deepEqual(reads(), expected, "polling stops again after recovery");
  }
  await page.clock.resume();
}

test("notification inbox updates live and opens a current review directly", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, timezoneId: "Asia/Kolkata" });
    page.setDefaultTimeout(10000);
    await page.clock.install();
    await page.addInitScript(() => {
      window.notificationConnections = 0;
      window.EventSource = class extends EventTarget {
        static CLOSED = 2;
        constructor(url, options) {
          super();
          window.notificationStream = this;
          window.notificationConnections++;
          this.url = url;
          this.options = options;
          queueMicrotask(() => this.dispatchEvent(new Event("notifications-ready")));
        }
        close() { this.readyState = this.constructor.CLOSED; }
      };
    });
    const errors = [];
    const requests = [];
    let countReads = 0;
    page.on("pageerror", (error) => errors.push(error.message));
    let responseGate;
    let failList = false;
    let admin = true;
    let buildAlerts = [
      { system_id: project, project: "Lead management", run_id: "build-1", section: "Code build", path: "build/tasks?buildTab=activity" },
      { system_id: "synthetic-project", project: "Customer outreach", run_id: "data-1", section: "Synthetic test data", path: "synthetic-data/data" },
    ];
    let buildAlertsCalls = 0;
    const deferList = () => {
      let release;
      responseGate = new Promise((done) => { release = done; });
      return () => { responseGate = null; release(); };
    };
    const current = { ...notice("review-v3", 3, "active"), section: "Data flow", notification_ids: ["review-v3", "review-v3-alt"] };
    const reviewTarget = `${base}/data/flow?version=3`;
    const artifacts = Object.fromEntries(
      ["context_package", "requirement_baseline", "data_source_catalog", "data_mapping_feasibility", "data_flow_design"].map((kind) => [
        kind, { artifact_id: kind, revision: kind === "data_flow_design" ? 3 : 1, conversation_id: `${kind}-thread`,
          approvals: [{ role: "data_owner", approver_id: "reviewer", status: kind === "data_flow_design" ? "pending" : "approved" }] },
      ]),
    );
    let markPayload;
    const resolved = notice("review-v2", 2, "resolved");
    const archived = notice("review-v1", 1, "superseded", true);
    const earlierIssue = { ...archived, id: "old-build", kind: "workflow_attention", title: "Earlier issue in Code build", section: "Code build", section_revision: null };
    const pending = [current, resolved];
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
      const json = (value, status = 200) => route.fulfill({ json: value, status });
      if (api === "/auth/me") return json({
        principal: { id: "reviewer", user_id: "reviewer", name: "Project Owner", is_workspace_admin: admin },
      });
      if (api === "/workspace/workflow-alerts") {
        buildAlertsCalls += 1;
        return json({ success: true, data: buildAlerts });
      }
      if (api === base) return json({
        id: project, display_name: "Lead management", status: "active", current_stage: "requirements",
        current_user_roles: ["business_owner"], working_version_id: "working",
      });
      if (api === `${base}/lifecycle`) return json({ artifacts, runs: [], current_stage: "data_design" });
      if (api.endsWith("/data-flows/data_flow_design/review")) return json({
        start_step_id: "STEP-001",
        steps: [
          { step_id: "STEP-001", name: "Check classification confidence", kind: "decision",
            description: "Send low-confidence leads for human review.", requirement_ids: ["REQ-004"],
            rules: ["Continue when confidence is at least 0.60."],
            transitions: [
              { condition: "Confidence at least 0.60", to_step_id: "STEP-002" },
              { condition: "Confidence below 0.60", to_step_id: "STEP-003" },
            ] },
          { step_id: "STEP-002", name: "Continue nurturing", kind: "outcome", transitions: [] },
          { step_id: "STEP-003", name: "Request human review", kind: "outcome", transitions: [] },
        ],
      });
      if (api.endsWith("/review-answers") || api.endsWith("/change-requests")) return json([]);
      if (api.endsWith("/versions")) {
        const artifact = artifacts[api.split("/").at(-2)];
        return json(artifact ? [artifact] : []);
      }
      if (api === "/notifications/unread-count") {
        countReads += 1;
        const items = pending.filter((item) => !url.searchParams.get("system_id") || item.system_id === url.searchParams.get("system_id"));
        return json({ unread: items.filter((item) => !item.read_at).length, needs_action: 1 });
      }
      if (api === "/notifications") {
        requests.push(url.searchParams);
        if (responseGate) await responseGate;
        if (failList) return json({ message: "Temporary error" }, 503);
        const items = url.searchParams.get("view") === "history" ? [archived, earlierIssue]
          : url.searchParams.get("unread_only") === "true" ? pending.filter((item) => !item.read_at) : pending;
        const scoped = items.filter((item) => !url.searchParams.get("system_id") || item.system_id === url.searchParams.get("system_id"));
        return json({ items: scoped, total: scoped.length, limit: 20, offset: 0 });
      }
      if (api === "/notifications/read-all" && request.method() === "POST") {
        pending.forEach((item) => { item.read_at = new Date().toISOString(); });
        return route.fulfill({ status: 204 });
      }
      if (api === "/notifications/review-v3") return json({
        ...current, href: reviewTarget, message: "Please review the data flow.", guidance: "Review the revision.",
        sections: [{ label: current.section, revision: 3, href: reviewTarget }],
      });
      if (api === "/notifications/review-v3/read") {
        markPayload = request.postDataJSON();
        current.read_at = new Date().toISOString();
        return route.fulfill({ status: 204 });
      }
      if (api === "/notifications/review-v2") return json({
        ...resolved, title: "Business requirements approved", message: "The review was completed.",
        guidance: "Continue to Data design.", sections: [{ label: resolved.section, revision: 2 }],
      });
      if (api === "/notifications/review-v2/read") {
        resolved.read_at = new Date().toISOString();
        return route.fulfill({ status: 204 });
      }
      return json({ items: [], total: 0 });
    });

    await page.goto(`${origin}${base}/context/inputs`);
    const bell = page.getByRole("button", { name: /^Notifications/ });
    await bell.waitFor();
    await page.waitForFunction(() => window.notificationStream);
    assert.deepEqual(await page.evaluate(() => ({
      url: new URL(window.notificationStream.url, location.origin).pathname,
      options: window.notificationStream.options,
    })), { url: "/api/v1/notifications/events", options: { withCredentials: true } });
    // A push updates the badge before the panel is opened, without fetching the list.
    await page.getByRole("button", { name: "Notifications, 2 unread" }).waitFor();
    assert.equal(countReads, 1, "the initial stream handshake reads the count once");
    const incoming = notice("new-review", 4, "active");
    pending.unshift(incoming);
    const push = () => page.evaluate(() => {
      window.notificationStream.dispatchEvent(new Event("notifications-changed"));
    });
    await push();
    await page.getByRole("button", { name: "Notifications, 3 unread" }).waitFor();
    assert.equal(requests.length, 0);
    pending.shift();
    await push();
    await page.getByRole("button", { name: "Notifications, 2 unread" }).waitFor();
    const releaseInitial = deferList();
    await bell.click();
    const inbox = page.getByRole("dialog", { name: "Notifications", exact: true });
    await inbox.getByRole("status").getByText("Loading notifications").waitFor();
    assert.equal(await inbox.getByRole("listitem").count(), 0);
    releaseInitial();
    await inbox.getByText(/Version 3/).waitFor();
    assert.equal(await inbox.getByRole("listitem").count(), 2);
    assert.equal(await inbox.getByText(/Review and approval required/).count(), 0);
    await verifyLiveNotificationReads(page, () => ({ count: countReads, list: requests.length }));
    pending.unshift(incoming);
    await push();
    await inbox.getByText(/Version 4/).waitFor();
    pending.shift();
    await push();
    await inbox.getByText(/Version 4/).waitFor({ state: "hidden" });
    if (process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR, "aiae-notifications-desktop.png") });
    }

    const releaseRefresh = deferList();
    const refresh = inbox.getByRole("button", { name: "Refresh notifications" });
    await refresh.click();
    await page.waitForFunction(() => document.querySelector('[aria-label="Refresh notifications"]').disabled);
    assert.equal(await inbox.getByRole("listitem").count(), 2);
    assert.equal(await inbox.getByRole("status").count(), 0);
    failList = true;
    releaseRefresh();
    await inbox.getByRole("alert").getByText("Could not refresh. Showing the last update.").waitFor();
    assert.equal(await inbox.getByRole("listitem").count(), 2);
    failList = false;
    await inbox.getByRole("button", { name: "Retry" }).click();
    await inbox.getByRole("alert").waitFor({ state: "hidden" });

    await inbox.getByRole("button", { name: "Notification project scope" }).click();
    await page.getByRole("menuitemradio", { name: "Current project" }).click();
    await inbox.getByText(/Version 3/).waitFor();
    assert.ok(requests.some((request) => request.get("system_id") === project));
    const otherProject = { ...notice("other-project-review", 1, "active"), system_id: "other-project", project_name: "Other project", section: "Other project review" };
    pending.push(otherProject);
    await push();
    await page.getByRole("button", { name: "Notifications, 3 unread" }).waitFor();
    assert.equal(await inbox.getByText("Other project review", { exact: true }).count(), 0);
    await inbox.getByRole("button", { name: "Close notifications" }).click();
    const anotherProject = { ...otherProject, id: "another-project-review" };
    pending.push(anotherProject);
    await push();
    await page.getByRole("button", { name: "Notifications, 4 unread" }).waitFor();
    await bell.click();
    await inbox.getByText(/Version 3/).waitFor();
    assert.equal(await inbox.getByText("Other project review", { exact: true }).count(), 0);
    await inbox.getByRole("button", { name: "Notification project scope" }).click();
    await page.getByRole("menuitemradio", { name: "All my projects" }).click();
    await inbox.getByText("Other project review", { exact: true }).first().waitFor();
    await page.getByRole("button", { name: "Notifications, 4 unread" }).waitFor();
    await inbox.getByRole("button", { name: "Notification project scope" }).click();
    await page.getByRole("menuitemradio", { name: "Current project" }).click();
    pending.splice(pending.indexOf(otherProject), 2);
    await push();
    await page.getByRole("button", { name: "Notifications, 2 unread" }).waitFor();
    await inbox.getByRole("button", { name: "History", exact: true }).click();
    await inbox.getByText(/Version 1/).waitFor();
    await inbox.getByText("Earlier issue in Code build").waitFor();
    assert.equal(await inbox.getByRole("button", { name: "Mark as unread: Earlier issue in Code build" }).count(), 0);
    assert.equal(await inbox.getByText(/Version 3/).count(), 0);

    await page.setViewportSize({ width: 390, height: 700 });
    await inbox.getByRole("button", { name: "Unread", exact: true }).click();
    await inbox.getByText(/Version 2/).waitFor();
    const bounds = await inbox.boundingBox();
    assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= 390 && bounds.y + bounds.height <= 700);
    const scope = inbox.getByRole("button", { name: "Notification project scope" });
    assert.ok(await scope.getByText("Current project").evaluate((label) => label.scrollWidth <= label.clientWidth));
    if (process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR, "aiae-notifications-mobile.png") });
    }
    await inbox.getByRole("button", { name: /Business requirements.*Version 2/ }).click();
    await inbox.getByText("The review was completed.").waitFor();
    await inbox.getByRole("heading", { name: "Business requirements", exact: true }).waitFor();
    assert.equal(await page.getByRole("dialog").count(), 1);
    assert.equal(await page.locator(".workspace-drawer:visible").count(), 0);
    assert.ok(resolved.read_at);
    const back = inbox.getByRole("button", { name: "Back to notifications" });
    assert.equal(await back.evaluate((element) => element === document.activeElement), true);
    if (process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR) {
      await page.screenshot({ animations: "disabled", path: resolve(process.env.AIAE_NOTIFICATION_SCREENSHOT_DIR, "aiae-notifications-summary.png") });
    }
    await page.keyboard.press("Escape");
    await inbox.getByRole("button", { name: "Unread", exact: true }).waitFor();
    assert.equal(await inbox.getByRole("button", { name: "Unread", exact: true }).getAttribute("aria-pressed"), "true");
    assert.equal(await inbox.getByText("The review was completed.").count(), 0);
    await inbox.getByRole("button", { name: /Data flow.*Version 3/ }).click();
    await page.waitForURL(`${origin}${reviewTarget}`);
    await page.getByRole("region", { name: "Application data flow" }).waitFor();
    assert.equal(await page.getByRole("dialog", { name: /review and approval required: data flow/i }).count(), 0);
    assert.deepEqual(markPayload, { notification_ids: current.notification_ids, is_read: true });
    const stepDetails = page.getByRole("button", { name: "View details for Check classification confidence" });
    const stepDialog = page.getByRole("dialog", { name: "Check classification confidence" });
    await stepDetails.click({ timeout: 4000 });
    await stepDialog.getByText("Continue when confidence is at least 0.60.").waitFor();
    await stepDialog.getByRole("button", { name: "Close" }).click();
    await page.locator("dialog.flow-details").waitFor({ state: "detached" });
    await stepDetails.press("Enter");
    await stepDialog.waitFor();
    await page.keyboard.press("Escape");
    await stepDialog.waitFor({ state: "hidden" });
    await bell.and(page.getByRole("button", { name: "Notifications", exact: true })).waitFor();
    pending.unshift(incoming);
    await push();
    await bell.and(page.getByRole("button", { name: "Notifications, 1 unread", exact: true })).waitFor();
    await bell.click();
    await inbox.getByRole("button", { name: "Mark all as read" }).click();
    await bell.and(page.getByRole("button", { name: "Notifications", exact: true })).waitFor();
    await page.goto(origin + "/settings");
    const activeBuilds = page.getByRole("region", { name: "Workflows requiring engineering review" });
    const projectLink = activeBuilds.getByRole("link", { name: "Lead management · Code build" });
    await projectLink.waitFor();
    assert.equal(await projectLink.getAttribute("href"), `${base}/build/tasks?buildTab=activity`);
    assert.equal(await activeBuilds.getByRole("link", { name: "Customer outreach · Synthetic test data" }).getAttribute("href"), "/systems/synthetic-project/synthetic-data/data");
    await projectLink.click();
    await page.waitForURL((url) => url.pathname === `${base}/build/tasks`);
    buildAlerts = [];
    await Promise.all([
      page.waitForResponse((r) => r.url().endsWith("/workspace/workflow-alerts")),
      page.goto(origin + "/settings"),
    ]);
    await activeBuilds.waitFor({ state: "hidden" });
    admin = false;
    buildAlerts = [{ system_id: project, project: "Restricted project", run_id: "build-2" }];
    const callsBeforeBusinessVisit = buildAlertsCalls;
    await page.reload();
    await page.waitForURL(origin + "/systems");
    await page.locator("#app-sidebar").getByRole("link", { name: "Approvals" }).waitFor();
    assert.equal(await page.getByRole("link", { name: "Workspace settings" }).count(), 0);
    assert.equal(await activeBuilds.count(), 0);
    assert.equal(buildAlertsCalls, callsBeforeBusinessVisit);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
