import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));

test("workspace navigation reserves its width on desktop and overlays content on mobile", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(10000);
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        const asset = url.pathname.startsWith("/assets/")
          ? resolve(dist, "." + url.pathname)
          : resolve(dist, "index.html");
        assert.ok(asset.startsWith(dist + sep));
        return route.fulfill({ path: asset });
      }
      if (url.pathname === "/api/v1/auth/me") {
        return route.fulfill({ json: { principal: { user_id: "reviewer", name: "Reviewer", is_workspace_admin: true } } });
      }
      if (url.pathname === "/api/v1/workspace/members") {
        const items = ["active", "revoked"].map((status) => ({
          assignment_id: status, user_id: status, email: status + "@example.test", role_key: "technical_owner", status,
        }));
        return route.fulfill({ json: { items, total: items.length } });
      }
      if (url.pathname === "/api/v1/systems") {
        return route.fulfill({ json: {
          items: [{ id: "test-project", display_name: "Lead nurturing", status: "active", current_stage: "intake" }],
          total: 1,
        } });
      }
      if (url.pathname.endsWith("/events")) {
        return route.fulfill({ contentType: "text/event-stream", body: "" });
      }
      return route.fulfill({ json: { items: [], total: 0 } });
    });
    const sidebar = page.locator("#app-sidebar");
    const main = page.getByRole("main");
    const waitForLayout = (width) => page.waitForFunction((expectedWidth) => {
      const nav = document.querySelector("#app-sidebar")?.getBoundingClientRect();
      const content = document.querySelector("main")?.getBoundingClientRect();
      return nav && content && Math.abs(nav.width - expectedWidth) < 1
        && Math.abs(content.left - nav.right) < 1
        && content.right <= window.innerWidth + 1;
    }, width, { timeout: 4000 });

    await page.goto(`${origin}/systems`);
    await main.getByRole("heading", { name: "Projects", exact: true }).waitFor();
    await waitForLayout(64);
    await page.getByRole("button", { name: "Expand navigation" }).click();
    await waitForLayout(264);

    await sidebar.getByRole("link", { name: "Workspace settings" }).click();
    await main.getByRole("heading", { name: "Workspace settings" }).waitFor();
    const revoke = (status) => main.getByRole("row").filter({ hasText: status + "@example.test" })
      .getByRole("button", { name: /^Revoke / });
    assert.ok(await revoke("active").isEnabled());
    assert.ok(await revoke("revoked").isDisabled());
    await waitForLayout(264);
    await page.getByRole("button", { name: "Collapse navigation" }).click();
    await waitForLayout(64);
    await page.reload();
    await waitForLayout(64);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("button", { name: "Open navigation" }).click();
    const close = sidebar.getByRole("button", { name: "Close navigation" });
    await close.click();
    await page.waitForFunction(() => {
      const nav = document.querySelector("#app-sidebar").getBoundingClientRect();
      return nav.right <= 1 && document.querySelector("main").getBoundingClientRect().left === 0;
    });
  } finally {
    await browser.close();
  }
});
