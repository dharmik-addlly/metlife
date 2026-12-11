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
      current_stage: "synthetic_data", message: "Generating Version 2", conversation_id: "data-thread" };
    const revised = { ...saved, artifact_id: "data-v2", revision: 2,
      approvals: [{ role: "data_owner", status: "pending" }] };
    let finished = false;
    let commands = 0;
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
    const history = page.getByRole("button", { name: "Version history", exact: true });
    await history.click();
    await page.getByRole("menuitemradio", { name: "Version 1 (saved)", exact: true }).click();
    await page.waitForURL("**/synthetic-data/data?version=1");
    await page.getByText("Version 1 saved row", { exact: true }).waitFor();
    await page.locator("[data-run-progress]").waitFor({ state: "detached" });
    assert.equal(await page.locator("[data-content-page] [inert]").count(), 0);
    await page.waitForFunction(() => window.workflowStreams.length === 1);
    await page.evaluate(() => window.workflowStreams[0].dispatchEvent(new MessageEvent("workflow_progress", {
      data: JSON.stringify({ sequence: 1, payload: { message: "Checking Version 2 relationships" } }),
    })));
    assert.equal(await page.evaluate(() => Boolean(window.workflowStreams[0].closed)), false);
    await history.click();
    await page.getByRole("menuitemradio", { name: "In progress", exact: true }).click();
    await page.waitForURL(`**${base}/synthetic-data/data`);
    await page.locator("[data-run-progress]").getByText("Checking Version 2 relationships", { exact: true }).first().waitFor();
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

test("a failed worker event stops the progress panel before lifecycle polling catches up", async () => {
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
      if (api === base) return json({ id, display_name: "Progress test", status: "active", current_stage: "synthetic_data", working_version_id: "working", current_user_roles: ["data_owner"], review_gate_roles: { synthetic_data: ["data_owner"] } });
      if (api === `${base}/lifecycle`) {
        const failed = terminalSent;
        if (failed) { terminalRefetches += 1; await gate; }
        return json({ current_stage: "synthetic_data", clarification: null, artifacts: {}, runs: [failed ? { ...run, status: "failed", error_code: "provider_invalid_response" } : run] });
      }
      if (api === `${base}/artifacts` || api === "/systems" || api.endsWith("/members")) return json({ items: [], total: 0 });
      return json([]);
    });

    await page.goto(`${origin}${base}/synthetic-data/data`);
    const panel = page.getByRole("region", { name: "Synthetic test data", exact: true });
    await panel.getByText("AIAE working", { exact: true }).waitFor();
    await panel.getByRole("button", { name: "Stop", exact: true }).waitFor();
    await page.waitForFunction(() => window.workflowStream);
    terminalSent = true;
    await page.evaluate(() => {
      const send = (type, sequence, message) => window.workflowStream.dispatchEvent(new MessageEvent(type, {
        data: JSON.stringify({ sequence, payload: { message } }),
      }));
      send("workflow_progress", 1, "Checking fixture counts");
      send("workflow_failed", 2, "The AI response could not be validated.");
    });
    await panel.getByText("Run stopped", { exact: true }).waitFor();
    assert.equal(await panel.getAttribute("aria-busy"), "false");
    assert.equal(await panel.getByRole("button", { name: "Stop", exact: true }).count(), 0);
    assert.equal(await panel.getByText("The AI response could not be validated.", { exact: true }).count(), 1);
    assert.equal(await page.evaluate(() => window.workflowStream.closed), true);
    releaseMissingStatus();
    await panel.waitFor({ state: "hidden" });
    await page.getByRole("button", { name: "Retry", exact: true }).waitFor();
    assert.ok(terminalRefetches > 0);
  } finally {
    releaseMissingStatus();
    await browser.close();
  }
});
