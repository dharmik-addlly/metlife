import assert from "node:assert/strict";
import { existsSync, statSync } from "node:fs";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${project}`;
const approval = { role: "technical_owner", approver_id: "reviewer", status: "pending" };
const predecessorKinds = ["context_package", "requirement_baseline", "data_source_catalog", "data_mapping_feasibility", "data_flow_design", "entity_relationship_design"];
const artifacts = Object.fromEntries(predecessorKinds.map((kind) => [kind, { artifact_id: kind, revision: 1, approvals: [{ ...approval, status: "approved" }] }]));
artifacts.entity_relationship_design = { artifact_id: "model", revision: 1, mapping_artifact_id: "mapping-v1", approvals: [approval] };
const id = { name: "lead_id", rationale: "Identifies the lead linked to this record.", data_type: "string", primary_key: true, required: true, mapping_ids: [], evidence_status: "approved", data_classification: "internal" };
const model = {
  entities: [
    { entity_id: "ENT-001", name: "LeadRecord", fields: [id, { ...id, name: "linked_parent_lead_id", rationale: "Identifies the parent lead when two records are linked.", primary_key: false, mapping_ids: ["MAP-001"] }] },
    { entity_id: "ENT-002", name: "Receipt", fields: [id, ...Array.from({ length: 5 }, (_, i) => ({ ...id, name: "value_" + i, rationale: "Stores the amount shown on the receipt.", primary_key: false }))] },
  ],
  relationships: [{ relationship_id: "REL-001", from_entity_id: "ENT-001", to_entity_id: "ENT-001",
    from_field: "lead_id", to_field: "linked_parent_lead_id", status: "supported", cardinality: "one_to_many", from_minimum: 0, to_minimum: 0 }],
  recovery_records: [{ entity_id: "ENT-001", identity_fields: ["lead_id"], recovery_rule: "Reuse the same lead." }],
};

async function serveDiagram(page, content, mappingRequests = []) {
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin !== origin) return route.abort();
    if (!url.pathname.startsWith("/api/v1/")) {
      const filename = resolve(dist, `.${decodeURIComponent(url.pathname)}`);
      const isAsset = filename.startsWith(dist + sep) && existsSync(filename) && statSync(filename).isFile();
      return route.fulfill({ path: isAsset ? filename : resolve(dist, "index.html") });
    }
    const api = url.pathname.slice("/api/v1".length);
    const json = (value) => route.fulfill({ json: value });
    if (api === "/auth/me") return json({ principal: { id: "reviewer", user_id: "reviewer", name: "Owner", is_workspace_admin: true } });
    if (api === base) return json({ id: project, display_name: "Task management", status: "active", current_stage: "data_design", current_user_roles: ["technical_owner"], working_version_id: "working" });
    if (api === `${base}/lifecycle`) return json({ artifacts, runs: [], current_stage: "data_design" });
    if (api.endsWith("/artifacts/model/content")) return json(content);
    if (api.endsWith("/artifacts/mapping-v1/content")) mappingRequests.push(api);
    if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
    if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
    return json([]);
  });
}

test("ER questions replace a rejected approval and saved answers go to independent review", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(6000);
    const question = "What should happen to receipts when their lead is deleted?";
    const answer = "Keep each receipt with the archived lead reference.";
    const er = { ...artifacts.entity_relationship_design, conversation_id: "er-thread", requires_er_answers: true };
    const rejected = { id: "rejected", action: "decide_data_design", status: "failed", data_design_step: "model",
      conversation_id: er.conversation_id, requires_er_answers_for: er.artifact_id, error_code: "workflow_failed" };
    let latest = rejected;
    let answers = [];
    const commands = [];
    await serveDiagram(page, { ...model, unresolved_questions: [question] });
    await page.route(`**/api/v1${base}`, (route) => route.fulfill({ json: { id: project, display_name: "ER review",
      status: "active", current_stage: "data_design", current_user_roles: ["technical_owner"], working_version_id: "working",
      review_gate_roles: { data_model: ["technical_owner"] } } }));
    await page.route(`**/api/v1${base}/lifecycle`, (route) => route.fulfill({ json: {
      artifacts: { ...artifacts, entity_relationship_design: er }, runs: [latest], current_stage: "data_design" } }));
    await page.route("**/artifacts/model/review-answers", (route) => route.fulfill({ json: answers }));
    await page.route(`**/api/v1${base}/agent-runs`, (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      commands.push(route.request().postDataJSON());
      return route.fulfill({ json: { id: "revision", status: "queued", action: "decide_data_design" } });
    });
    await page.goto(origin + base + "/data/model");
    await page.getByText("ER answers required", { exact: true }).waitFor();
    const approve = page.getByRole("button", { name: "Approve", exact: true });
    const retry = page.getByRole("button", { name: "Retry", exact: true });
    const submit = page.getByRole("button", { name: "Submit answers for review" });
    assert.equal(await approve.count(), 0);
    assert.equal(await retry.count(), 0);
    assert.equal(await submit.count(), 0);
    await page.getByRole("button", { name: /Review 1 open questions in conversation/ }).click();
    await page.getByRole("heading", { name: "Open questions" }).waitFor();
    answers = [{ id: "answer", conversation_id: er.conversation_id,
      body: `Question 1 · ER diagram version 1\n${question}\n\nResponse:\n${answer}` }];
    latest = { ...rejected, id: "revision-failed", action: "revise_data_design", requires_er_answers_for: null };
    await page.reload();
    await page.getByText("Answers ready for review", { exact: true }).waitFor();
    await retry.waitFor();
    assert.equal(await approve.count(), 0);
    await Promise.all([page.waitForResponse(`${origin}/api/v1${base}/agent-runs`), submit.click()]);
    assert.deepEqual(commands, [{ action: "decide_data_design", step: "model", artifact_id: er.artifact_id,
      conversation_id: er.conversation_id, decision: "request_changes", revise_after_request: true,
      comment: "Apply the saved ER answers and submit the revised diagram for independent review." }]);
  } finally {
    await browser.close();
  }
});

test("Complete ER model stays stable on hover and expands fields inline", async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 1080, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, hasTouch: width === 390 });
      page.setDefaultTimeout(6000);
      const errors = [];
      const mappingRequests = [];
      page.on("pageerror", (error) => errors.push(error.message));
      await serveDiagram(page, model, mappingRequests);
      await page.goto(origin + base + "/data/model");
      const diagram = page.getByLabel("Entity relationship diagram");
      const lead = diagram.getByText("LeadRecord", { exact: true });
      await lead.waitFor();
      await diagram.locator(".react-flow__edge").first().waitFor({ state: "attached" });
      assert.equal(await diagram.locator(".react-flow__edge").count(), model.relationships.length);
      assert.equal(await diagram.locator(".react-flow__node").count(), model.entities.length);
      assert.ok(await diagram.evaluate((el) => el.scrollWidth <= el.clientWidth + 1));
      await diagram.getByRole("status").filter({ hasText: /tables/ }).waitFor();
      assert.equal(await diagram.getByRole("button", { name: "Model view" }).count(), 0);
      assert.deepEqual(mappingRequests, []);
      await diagram.evaluate((el) => {
        const changes = [];
        const observer = new MutationObserver((records) => changes.push(...records));
        observer.observe(el.querySelector(".react-flow__viewport"), {
          attributes: true, childList: true, subtree: true,
        });
        el.finishHover = () => {
          observer.disconnect();
          return changes.map(({ target }) => target.nodeName);
        };
      });
      await lead.hover();
      await page.mouse.move(1, 1);
      await lead.hover();
      await page.mouse.move(1, 1);
      assert.deepEqual(await diagram.evaluate((el) => el.finishHover()), []);
      const tooltip = diagram.getByRole("tooltip");
      const parent = diagram.getByText("linked_parent_lead_id", { exact: true });
      const before = await lead.boundingBox();
      if (width === 390) await parent.tap();
      else await parent.hover();
      await tooltip.waitFor();
      assert.match(await tooltip.innerText(), /Identifies the parent lead when two records are linked\./);
      const bounds = await tooltip.boundingBox();
      assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= width);
      assert.ok(bounds.y >= 0 && bounds.y + bounds.height <= 900);
      assert.deepEqual(await lead.boundingBox(), before);
      if (width === 390) await page.keyboard.press("Escape");
      else await page.mouse.move(1, 1);
      await tooltip.waitFor({ state: "hidden" });
      await lead.focus();
      await page.keyboard.press("Tab");
      await tooltip.waitFor();
      assert.match(await tooltip.innerText(), /Identifies the lead linked to this record\./);
      await page.keyboard.press("Escape");
      await tooltip.waitFor({ state: "hidden" });
      await lead.click();
      await diagram.getByRole("status").filter({ hasText: /Select the table again/ }).waitFor();
      assert.equal(await lead.getAttribute("aria-pressed"), "true");
      assert.equal(await page.getByRole("searchbox", { name: "Find a field" }).count(), 0);
      const loop = diagram.locator(".react-flow__edge-path").first();
      // The halfway point of this self-link is the vertical part of the loop.
      const point = await loop.evaluate((path) => {
        const { x, y } = path.getPointAtLength(path.getTotalLength() / 2).matrixTransform(path.getScreenCTM());
        return { x, y };
      });
      await page.mouse.click(point.x, point.y);
      await diagram.getByRole("status").filter({ hasText: /LeadRecord.linked_parent_lead_id/ }).waitFor();
      const leadPosition = await lead.boundingBox();
      await diagram.getByRole("button", { name: "Show full table Receipt" }).click();
      assert.deepEqual(await lead.boundingBox(), leadPosition);
      const expandedField = diagram.getByText("value_4", { exact: true });
      await expandedField.waitFor();
      // A deferred fit can move the node after the first click frame.
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      assert.deepEqual(await lead.boundingBox(), leadPosition);
      if (width !== 390) {
        await expandedField.hover();
        await tooltip.waitFor();
        assert.match(await tooltip.innerText(), /Stores the amount shown on the receipt\./);
        await page.mouse.move(1, 1);
        await tooltip.waitFor({ state: "hidden" });
      }
      assert.deepEqual(mappingRequests, []);
      await diagram.getByRole("button", { name: "Collapse table Receipt" }).click();
      assert.equal(await diagram.getByText("value_4", { exact: true }).count(), 0);
      assert.equal(await diagram.locator(".react-flow__edge").count(), model.relationships.length);
      if (width === 1440) {
        await diagram.getByRole("button", { name: "Zoom out" }).click();
        await page.waitForFunction(() => document.querySelector(".diagram-zoom").textContent === "83%");
        await parent.hover();
        await tooltip.waitFor();
        assert.equal(await tooltip.evaluate((el) => getComputedStyle(el).fontSize), "14px");
        await page.mouse.move(1, 1);
        await diagram.getByRole("button", { name: "Show full table Receipt" }).click();
        await expandedField.waitFor();
        await expandedField.hover();
        await tooltip.waitFor();
        assert.equal(await diagram.locator(".diagram-zoom").innerText(), "83%");
      }
      await diagram.getByRole("tab", { name: "Workflow recovery" }).click();
      await diagram.getByText("Reuse the same lead.").waitFor();
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
});

test("ER full screen preserves expanded fields and selection and closes by button or Escape", async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 } });
      page.setDefaultTimeout(5000);
      await serveDiagram(page, model);
      await page.goto(origin + base + "/data/model");
      const diagram = page.getByLabel("Entity relationship diagram");
      await diagram.getByText("LeadRecord", { exact: true }).click();
      await diagram.getByRole("button", { name: "Show full table Receipt" }).click();
      const open = diagram.getByRole("button", { name: "Full screen", exact: true });
      assert.equal(await open.count(), 1);
      await open.click();
      const dialog = page.getByRole("dialog", { name: "ER diagram full screen" });
      await dialog.getByText("value_4", { exact: true }).waitFor();
      await dialog.getByRole("status").filter({ hasText: /Select the table again/ }).waitFor();
      assert.deepEqual(await dialog.boundingBox(), { x: 0, y: 0, width, height: 900 });
      await dialog.getByRole("button", { name: "Zoom in" }).click();
      await dialog.getByRole("button", { name: "Exit full screen" }).click();
      await diagram.getByText("value_4", { exact: true }).waitFor();
      await open.click();
      await dialog.waitFor();
      await page.keyboard.press("Escape");
      await dialog.waitFor({ state: "hidden" });
      await diagram.getByRole("tab", { name: "Model notes" }).click();
      assert.equal(await open.count(), 0);
      await page.close();
    }
  } finally {
    await browser.close();
  }
});

test("a small ER model still fits an expanded table taller than the viewport", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const fields = Array.from({ length: 36 }, (_, i) => ({ ...id, primary_key: false, name: "row_" + i }));
    await serveDiagram(page, { ...model, entities: [model.entities[0], { ...model.entities[1], fields }] });
    await page.goto(origin + base + "/data/model");
    await page.getByRole("button", { name: "Show full table Receipt" }).click();
    await page.getByText("row_35", { exact: true }).waitFor();
    await page.waitForFunction(() => {
      const bounds = document.querySelector(".react-flow").getBoundingClientRect();
      const box = document.querySelector('.react-flow__node[data-id="ENT-002"]').getBoundingClientRect();
      return box.top >= bounds.top && box.bottom <= bounds.bottom;
    }, null, { timeout: 5000 });
  } finally {
    await browser.close();
  }
});

test("large ER models fit on open and focus expanded fields without overlapping cards", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1512, height: 900 } });
    page.setDefaultTimeout(6000);
    const entities = Array.from({ length: 20 }, (_, i) => ({
      ...model.entities[1], entity_id: "entity-" + i, name: "Record" + i,
      entity_kind: i === 0 ? "request" : "record",
      unique_rules: i === 1 ? [{ fields: ["lead_id", "value_1"], condition: "active" }] : [],
    }));
    const relationships = entities.slice(2).map((target, i) => ({
      ...model.relationships[0], relationship_id: "rel-" + i, from_entity_id: entities[1].entity_id,
      to_entity_id: target.entity_id, to_field: "value_0",
    }));
    await serveDiagram(page, { entities, relationships });
    await page.goto(origin + base + "/data/model");
    const diagram = page.getByLabel("Entity relationship diagram");
    await diagram.getByText("Request", { exact: true }).waitFor();
    await diagram.getByText(/20 entities/).waitFor();
    const allVisible = () => page.waitForFunction(() => {
      const bounds = document.querySelector(".react-flow").getBoundingClientRect();
      const nodes = [...document.querySelectorAll(".react-flow__node")];
      return nodes.length === 20 && nodes.every((node) => {
        const box = node.getBoundingClientRect();
        return box.left >= bounds.left && box.right <= bounds.right && box.top >= bounds.top && box.bottom <= bounds.bottom;
      });
    });
    await allVisible();
    await diagram.getByRole("button", { name: "Show full table Record19" }).click();
    await page.waitForFunction(() => document.querySelector(".diagram-zoom").textContent === "100%");
    const card = diagram.locator(".react-flow__node").filter({ hasText: "Record19" });
    assert.ok(await card.getByText("value_4", { exact: true }).isVisible());
    const bounds = await diagram.locator(".react-flow").boundingBox();
    const focus = await card.boundingBox();
    assert.ok(focus.y >= bounds.y && focus.y < bounds.y + 35);
    assert.equal(await diagram.locator(".react-flow__node").evaluateAll((nodes) => {
      const boxes = nodes.map((n) => n.getBoundingClientRect());
      return boxes.some((a, i) => boxes.slice(0, i).some((b) =>
        a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom));
    }), false);
    await diagram.getByRole("button", { name: "Collapse table Record19" }).click();
    await allVisible();
    await diagram.getByRole("tab", { name: "Model notes" }).click();
    await diagram.getByText(/lead_id \+ value_1 must be unique when active/).waitFor();
  } finally {
    await browser.close();
  }
});
