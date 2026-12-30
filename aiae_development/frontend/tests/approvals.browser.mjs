import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const target = `/systems/${project}/requirements/review?version=2`;
const person = { id: "reviewer", name: "Project Reviewer" };
const review = {
  id: "requirements-review",
  project_id: project,
  project_name: "Task management",
  project_version: 1,
  section: "Business requirements",
  revision: 2,
  status: "pending",
  occurred_at: "2026-12-11T10:00:00Z",
  requested_by: { id: "owner", name: "Project Owner" },
  reviewers: [person],
  href: target,
};

test("workspace inbox loads, filters and opens the exact review, then refreshes decisions", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(10000);
    await page.addInitScript(() => {
      window.EventSource = class extends EventTarget {
        constructor() {
          super();
          window.approvalStream = this;
        }
        close() {}
      };
    });
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    const ledger = {
      for_you: [review, { ...review, id: "test-review", project_id: "another", project_name: "Japan Leads", section: "Test cases" }],
      waiting: [{ ...review, id: "design-review", section: "Architecture", reviewers: [{ id: "architect", name: "Project Architect" }] }],
      completed: [],
    };
    let firstRequest = true;
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const filename = url.pathname.startsWith("/assets/")
          ? resolve(dist, `.${url.pathname}`) : resolve(dist, "index.html");
        assert.ok(filename.startsWith(dist + sep));
        return route.fulfill({ path: filename });
      }
      const path = url.pathname.slice("/api/v1".length);
      const json = (value, status = 200) => route.fulfill({ json: value, status });
      if (path === "/auth/me") return json({ principal: { user_id: person.id, name: person.name } });
      if (path === "/workspace/approvals") {
        if (firstRequest) {
          firstRequest = false;
          return json({ message: "Temporary error" }, 503);
        }
        return json(ledger);
      }
      if (path === `/systems/${project}`) return json({
        id: project, display_name: review.project_name, status: "active",
        current_stage: "requirements", current_user_roles: ["business_owner"],
      });
      if (path.endsWith("/lifecycle")) return json({
        current_stage: "requirements", runs: [],
        artifacts: { requirement_baseline: { artifact_id: "req", revision: 2, approvals: [] } },
      });
      if (path.endsWith("/artifacts/requirement_baseline/content") || path.endsWith("/working-draft")) return json({});
      if (path.endsWith("/versions") || path.endsWith("/review-answers")) return json([]);
      if (path === "/notifications/unread-count") return json({ unread: 0, needs_action: 0 });
      return json({ items: [], total: 0 });
    });

    await page.goto(`${origin}/approvals`);
    await page.getByRole("alert").filter({ hasText: "Couldn’t load approvals" }).getByRole("button", { name: "Retry" }).click();
    const main = page.getByRole("article").filter({ has: page.getByRole("heading", { name: "Approvals", exact: true }) });
    const list = main.getByRole("table");
    await list.getByText("Business requirements").waitFor();
    const approvalNavigation = page.locator("#app-sidebar").getByRole("link", { name: "Approvals, 3 pending approvals" });
    await approvalNavigation.waitFor();
    assert.equal(await list.getByRole("row").count(), 3);
    await main.getByLabel("Project", { exact: true }).selectOption("another");
    assert.equal(await list.getByRole("row").count(), 2);
    await list.getByText("Test cases").waitFor();
    await main.getByRole("button", { name: "Clear filters" }).click();
    await main.getByRole("searchbox", { name: "Search reviews" }).fill("no match");
    await list.getByText("No approvals match these filters.").waitFor();
    await main.getByRole("button", { name: "Clear filters" }).click();
    await main.getByRole("button", { name: /Waiting for others/ }).click();
    await list.getByText("Project Architect").waitFor();
    assert.equal(await list.getByRole("link", { name: /^Review/ }).count(), 0);
    await main.getByRole("button", { name: /Completed/ }).click();
    await main.getByText("No decisions recorded yet").waitFor();
    await main.getByRole("button", { name: /For you/ }).click();
    const link = list.getByRole("link", { name: /^Review Business requirements/ });
    assert.equal(await link.getAttribute("href"), target);
    await link.click();
    await page.waitForURL(`${origin}${target}`);
    await page.goBack();
    await main.getByRole("button", { name: "For you 2" }).waitFor();
    ledger.for_you.shift();
    ledger.completed.push({ ...review, status: "approved", decided_by: person });
    await page.waitForFunction(() => Boolean(window.approvalStream));
    await page.evaluate(() => window.approvalStream.dispatchEvent(new Event("notifications-changed")));
    await main.getByRole("button", { name: "For you 1" }).waitFor();
    await page.locator("#app-sidebar").getByRole("link", { name: "Approvals, 2 pending approvals" }).waitFor();
    await main.getByRole("button", { name: "Completed 1" }).click();
    await list.getByText("Approved", { exact: true }).waitFor();
    assert.equal(await list.getByRole("link", { name: /^View Business requirements/ }).getAttribute("href"), target);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
