import assert from "node:assert/strict";
import { existsSync, statSync } from "node:fs";
import { join, resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = resolve(process.env.AIAE_BROWSER_DIST ?? fileURLToPath(new URL("../dist", import.meta.url)));
const project = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${project}`;
const approval = { role: "technical_owner", approver_id: "reviewer", status: "pending" };
const architecture = { artifact_id: "arch-v2", revision: 2, conversation_id: "architecture", approvals: [{ ...approval, status: "approved" }] };
const predecessorKinds = ["context_package", "requirement_baseline", "data_source_catalog", "data_mapping_feasibility", "data_flow_design", "entity_relationship_design"];
const artifacts = Object.fromEntries(predecessorKinds.map((kind) => [kind, { artifact_id: kind, revision: 1, approvals: [{ ...approval, status: "approved" }] }]));
artifacts.architecture_design = architecture;

const node = (node_id, label, technology, responsibility) => ({ node_id, label, technology, responsibility, status: "approved", evidence: ["REQ-001"] });
const edge = (source, target, label) => ({ source, target, label, protocol: "HTTPS", status: "approved" });
const planned = {
  views: [
    { kind: "infrastructure", title: "Application diagram", nodes: [
      node("web", "Web Frontend Client", "React", "Displays tasks."),
      node("api", "Backend Application API Service", "Python and FastAPI", "Saves task changes."),
      node("db", "Primary Relational Database", "Relational database", "Stores task records."),
    ], edges: [edge("web", "api", "Loads tasks"), edge("api", "db", "Saves tasks"), edge("api", "web", "Returns results")] },
    { kind: "ai", title: "AI not required", nodes: [], edges: [], not_applicable: { reason: "Task management uses business rules.", evidence: ["REQ-001"] } },
  ],
  coverage: [{ requirement_id: "REQ-001", node_ids: ["api"], rationale: "Save tasks." }],
  build_profile_id: "react-fastapi",
  project_dependencies: [{ group: "feature", name: "SQLAlchemy", version: "2.1.3" }],
  technology_stack: [
    { layer: "frontend", name: "React", purpose: "Displays the application screens.", component_ids: ["web"] },
    { layer: "backend", name: "Python and FastAPI", purpose: "Runs the API and application rules.", component_ids: ["api"] },
    { layer: "azure", name: "Azure Kubernetes Service (AKS)", purpose: "Runs the application containers in MetLife production.", component_ids: ["web", "api"] },
    { layer: "azure", name: "Azure Container Registry", purpose: "Stores images used for deployment.", component_ids: ["web", "api"] },
    { layer: "azure", name: "Azure API Management", purpose: "Ingress gateway and CORS", component_ids: ["api"] },
    { layer: "azure", name: "Azure Database for PostgreSQL Flexible Server", purpose: "Hosts application records.", component_ids: ["db"] },
    { layer: "azure", name: "Azure Key Vault", purpose: "Stores application secrets and certificates.", component_ids: ["api"] },
    { layer: "azure", name: "Azure Monitor Application Insights", purpose: "Monitors application health, performance and errors.", component_ids: ["web", "api"] },
  ],
};

test("Architecture approval questions survive stale retries and genuine revision failures remain retryable", async () => {
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(6000);
    const saved = { ...architecture, approvals: [approval], requires_architecture_answers: true };
    const question = "Which region should host the application?";
    const rejected = { id: "approval", status: "failed", action: "decide_architecture",
      conversation_id: saved.conversation_id, requires_architecture_answers_for: saved.artifact_id, error_code: "workflow_failed" };
    let runs = [
      { id: "stale-retry", status: "failed", action: "retry_current_step", conversation_id: saved.conversation_id,
        current_stage: null, message: "The workflow has no failed agent step to retry." },
      rejected,
    ];
    let answers = [];
    const commands = [];
    const diagramRequested = Promise.withResolvers();
    await page.route("**/*", (route) => {
      const request = route.request();
      const url = new URL(request.url());
      if (url.origin !== origin) return route.abort();
      if (!url.pathname.startsWith("/api/v1/")) {
        if (url.pathname.startsWith("/assets/WorkflowDiagram-")) diagramRequested.resolve();
        const path = resolve(dist, url.pathname.startsWith("/assets/") ? "." + url.pathname : "index.html");
        assert.ok(path.startsWith(dist + sep));
        return route.fulfill({ path });
      }
      const api = url.pathname.slice("/api/v1".length);
      const json = (value) => route.fulfill({ json: value });
      if (api === "/auth/me") return json({ principal: { user_id: "reviewer", is_workspace_admin: true } });
      if (api === base) return json({ id: project, display_name: "Architecture review", status: "active", working_version_id: "working",
        current_stage: "solution_design", current_user_roles: ["technical_owner"], review_gate_roles: { architecture: ["technical_owner"] } });
      if (api === base + "/lifecycle") return json({ current_stage: "solution_design", runs, artifacts: { ...artifacts, architecture_design: saved } });
      // Hold the document until the diagram chunk starts loading.
      if (api.endsWith("/architectures/arch-v2")) return diagramRequested.promise.then(() => json({
        ...planned,
        deployment_override: { quote: "Run the pilot locally with fictional accounts." },
        technology_stack: planned.technology_stack.filter((item) => item.layer !== "azure"),
        unresolved_inputs: [question],
      }));
      if (api.endsWith("/artifacts/arch-v2/review-answers")) return json(answers);
      if (api === base + "/agent-runs" && request.method() === "POST") {
        commands.push(request.postDataJSON());
        return json({ id: "command", status: "queued", action: commands.at(-1).action });
      }
      if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      return json([]);
    });
    await page.goto(origin + base + "/design/architecture");
    const retry = page.getByRole("button", { name: "Retry", exact: true });
    const approve = page.getByRole("button", { name: "Approve", exact: true });
    const submit = page.getByRole("button", { name: "Submit answers for review" });
    await page.getByRole("tab", { name: "Infrastructure" }).waitFor();
    const diagram = page.getByLabel("Application diagram");
    await page.getByRole("heading", { name: "Infrastructure", exact: true }).first().waitFor();
    await diagram.getByRole("button", { name: "React frontend, approved" }).waitFor();
    for (const name of ["Azure Kubernetes Service (AKS)", "Azure Container Registry (ACR)", "Azure Virtual Network",
      "Azure Database for PostgreSQL", "Azure Key Vault", "Azure Monitor"]) {
      await diagram.getByRole("button", { name: name + ", proposed", exact: true }).waitFor();
    }
    assert.equal(await page.locator(".react-flow").count(), 1);
    await diagram.locator('[aria-label="Proposed mapping from Application database to Azure Database for PostgreSQL"]').waitFor({ state: "attached" });
    assert.equal(await page.getByRole("region", { name: "Proposed Azure stack after the pilot" }).count(), 0);
    await diagram.getByRole("button", { name: "Azure Monitor, proposed" }).click();
    await diagram.getByRole("tooltip").getByText("Track health, logs and alerts", { exact: true }).waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("tab", { name: "AI architecture" }).click();
    const aiProposal = page.getByRole("region", { name: "Proposed AI stack if inference is added" });
    await aiProposal.getByText("LangGraph", { exact: true }).waitFor();
    await aiProposal.getByText("LangChain", { exact: true }).waitFor();
    await aiProposal.getByText("METIQ", { exact: true }).waitFor();
    await page.getByRole("heading", { name: "AI not required" }).waitFor();
    assert.equal(await page.getByLabel("Runtime AI stack").count(), 0);
    await page.getByRole("tab", { name: "Infrastructure" }).click();
    assert.equal(await retry.count(), 0, "rejected approval has no generation checkpoint to retry");
    await page.getByText("Architecture answers required", { exact: true }).waitFor();
    assert.equal(await approve.count(), 0);
    assert.equal(await submit.count(), 0);
    await page.getByRole("button", { name: "Review 1 open questions in conversation" }).click();
    await page.getByText(question, { exact: true }).waitFor();
    answers = [{ id: "answer", conversation_id: saved.conversation_id,
      body: "Question 1 · Architecture version 2\n" + question + "\n\nResponse:\nUse Japan East." }];
    await page.reload();
    await page.getByText("Answers ready for review", { exact: true }).waitFor();
    const posted = () => page.waitForResponse((response) => response.request().method() === "POST" && response.url().endsWith("/agent-runs"));
    await Promise.all([posted(), submit.click()]);
    assert.equal(commands.length, 1);
    assert.deepEqual(commands[0], { action: "decide_architecture", decision: "request_changes", artifact_id: saved.artifact_id,
      conversation_id: saved.conversation_id, revise_after_request: true,
      comment: "Apply the saved Architecture answers and submit the revised design for independent review." });

    runs = [{ id: "failed-revision", action: "revise_architecture", status: "failed", current_stage: "architecture",
      conversation_id: saved.conversation_id, error_code: "provider_timeout" }, ...runs];
    await page.reload();
    await Promise.all([posted(), retry.click()]);
    assert.deepEqual(commands[1], { action: "retry_current_step", conversation_id: saved.conversation_id });

    // Older revisions can include unresolved inputs even without a lifecycle hold.
    saved.requires_architecture_answers = false;
    runs = [];
    await page.reload();
    const recheck = page.getByRole("button", { name: "Recheck architecture", exact: true });
    await recheck.waitFor();
    assert.equal(await approve.isEnabled(), false);
    await Promise.all([posted(), recheck.click()]);
    assert.equal(commands[2].decision, "request_changes");
    assert.equal(commands[2].revise_after_request, true);
    assert.equal(commands[2].artifact_id, saved.artifact_id);
  } finally {
    await browser.close();
  }
});

test("Infrastructure connects the application and proposed Azure services on one canvas", async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [1440, 1080, 390]) {
      const page = await browser.newPage({ viewport: { width, height: 900 }, hasTouch: width === 390 });
      page.setDefaultTimeout(6000);
      let branchFixture = false;
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.message));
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
        if (api === base) {
          return json({ id: project, display_name: "Task management", status: "active", current_stage: "solution_design", current_user_roles: ["technical_owner"], review_gate_roles: { architecture: ["technical_owner"] }, working_version_id: "working" });
        }
        if (api === `${base}/lifecycle`) return json({ artifacts, runs: [], current_stage: "solution_design" });
        if (api === `${base}/artifacts/arch-v2/change-requests`) return json(width === 1440 ? [] : [
          { id: "request-1", comment: "Please improve the infrastructure diagram.", created_at: "2026-12-21T06:57:00Z" },
        ]);
        if (api === `${base}/artifacts/entity_relationship_design/content`) return json({
          entities: [{ entity_id: "lead", name: "Lead", fields: [
            { name: "id", data_type: "string", primary_key: true },
          ] }], relationships: [],
        });
        if (api.endsWith("/architectures/arch-v2")) {
          assert.equal(url.searchParams.get("include_configured_stack"), "true");
          if (width === 1440 && !branchFixture) return json(planned);
          const inference = node("llm", "METIQ adapter", "Model integration", "Draft a task summary.");
          const traces = node("traces", "LangSmith", "AI tracing", "Receives redacted traces.");
          const current = planned.views[0];
          const steps = Array.from({ length: 9 }, (_, index) =>
            node("step" + index, "Step " + index, "LangGraph", "Handles stage " + index + "."));
          const workflow = { kind: "ai", title: "AI workflow", runtime_model: "Approved test model v2",
            nodes: branchFixture ? [...steps, inference, traces] : [inference, traces],
            edges: [edge("llm", "traces", "Emit redacted traces")] };
          if (branchFixture) workflow.edges.push(
            ...steps.map(({ node_id }, i) => edge(node_id, steps[i + 1]?.node_id ?? "llm", "Continue")),
            edge("step8", "step0", "Retry"),
          );
          const appView = branchFixture ? { ...current,
            nodes: [...current.nodes,
              { ...node("ingress", "API Gateway & Ingress", "HTTPS", "Routes API requests."), status: "proposed" },
              node("reminders", "In-app notification engine", "Web notifications", "Notifies the user."),
              node("events", "Audit event archive", "Database", "Keeps an audit trail."),
              { ...node("vault", "Azure Key Vault (Secrets Management)", "Azure Key Vault", "Stores secrets."), status: "proposed" }],
            edges: [
              edge("web", "ingress", "Sends task requests"),
              edge("ingress", "api", "Routes API traffic"),
              edge("api", "db", "Saves tasks"),
              edge("api", "events", "Records activity"),
              edge("api", "reminders", "Schedules reminders"),
              edge("reminders", "web", "Refreshes the inbox"),
              { ...edge("api", "vault", "Fetches connection secrets"), status: "proposed" }],
          } : current;
          const cloud = planned.technology_stack.filter((item) => item.layer === "azure").map((item) => {
            if (branchFixture && item.name === "Azure Key Vault") return { ...item, component_ids: ["vault"] };
            if (branchFixture && item.name === "Azure API Management") return { ...item, component_ids: ["ingress"] };
            return item;
          });
          return json({ ...planned, build_profile_id: null, configured_build_profile_id: "react-fastapi",
            configured_application_stack: planned.technology_stack.filter((item) => item.layer !== "azure"),
            technology_stack: cloud,
            component_descriptions: { step8: "Checks the request before sending it." },
            views: [appView, workflow],
          });
        }
        if (api.endsWith("/architecture_design/versions")) return json([architecture]);
        if (api.endsWith("/unread-count")) return json({ unread: 0, needs_action: 0 });
        if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
        return json([]);
      });
      await page.goto(`${origin}${base}/design/architecture`);
      const diagram = page.getByLabel("Application diagram");
      const frontend = diagram.getByRole("button", { name: "React frontend, approved" });
      await frontend.waitFor();
      const checkFullscreen = async (title) => {
        const button = page.getByRole("button", { name: "Full screen", exact: true });
        await button.click();
        const fullscreen = page.getByRole("dialog", { name: `${title} full screen`, exact: true });
        await fullscreen.waitFor();
        const bounds = await fullscreen.boundingBox();
        assert.equal(bounds.width, width);
        assert.equal(bounds.height, 900);
        assert.ok((await fullscreen.locator(".react-flow").boundingBox()).height > 700);
        await fullscreen.getByRole("button", { name: /^zoom in$/i }).click();
        await fullscreen.getByRole("button", { name: "Exit full screen", exact: true }).click();
        await fullscreen.waitFor({ state: "hidden" });
        await button.and(page.locator(":focus")).waitFor();
        await button.click();
        await fullscreen.waitFor();
        await page.keyboard.press("Escape");
        await fullscreen.waitFor({ state: "hidden" });
        assert.equal(await page.evaluate(() => document.body.style.overflow), "");
      };
      await checkFullscreen("Infrastructure");
      const checkFullscreenDetails = async (title, trigger, detailTitle, detailText) => {
        await page.getByRole("button", { name: "Full screen", exact: true }).click();
        const fullscreen = page.getByRole("dialog", { name: `${title} full screen`, exact: true });
        const node = fullscreen.getByRole("button", { name: trigger, exact: true });
        await node.click();
        const details = fullscreen.getByRole("dialog", { name: detailTitle, exact: true });
        await details.getByText(detailText, { exact: true }).waitFor();
        assert.ok(await details.getByRole("button", { name: "Close", exact: true }).evaluate((button) => {
          const rect = button.getBoundingClientRect();
          return button.contains(document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2));
        }));
        await page.keyboard.press("Tab");
        if (width === 390) assert.ok(await details.evaluate((element) => element.contains(document.activeElement)));
        await page.keyboard.press("Shift+Tab");
        assert.ok(await fullscreen.evaluate((element) => element.contains(document.activeElement)));
        await page.keyboard.press("Escape");
        await details.waitFor({ state: "hidden" });
        await fullscreen.waitFor();
        await node.and(page.locator(":focus")).waitFor();
        await node.click();
        if (detailTitle === "React frontend") {
          await details.getByRole("button", { name: "To FastAPI backend" }).click();
          const backend = fullscreen.getByRole("dialog", { name: "FastAPI backend", exact: true });
          await backend.getByText("REQ-001 · Save tasks.").waitFor();
          await backend.getByRole("button", { name: "Close", exact: true }).click();
        } else {
          await details.getByRole("button", { name: "Close", exact: true }).click();
        }
        await details.waitFor({ state: "hidden" });
        await fullscreen.getByRole("button", { name: "Exit full screen", exact: true }).click();
        await fullscreen.waitFor({ state: "hidden" });
      };
      await checkFullscreenDetails("Infrastructure", "React frontend, approved", "React frontend", "Displays tasks.");
      const requestButton = page.getByRole("button", { name: "Change requests", exact: true });
      if (width === 1440) assert.equal(await requestButton.count(), 0);
      else {
        await requestButton.click();
        const requests = page.getByRole("dialog", { name: "Change requests", exact: true });
        await requests.getByText("Please improve the infrastructure diagram.").waitFor();
        await requests.getByText("Feedback on Version 2", { exact: true }).waitFor();
        await requests.getByRole("button", { name: "Close", exact: true }).click();
        await requests.waitFor({ state: "hidden" });
        await page.getByRole("button", { name: "Full screen", exact: true }).click();
        await page.getByRole("dialog", { name: "Infrastructure full screen" }).getByRole("button", { name: "Change requests", exact: true }).click();
        await requests.getByText("Please improve the infrastructure diagram.").waitFor();
        assert.equal(await page.getByRole("dialog", { name: "Infrastructure full screen" }).count(), 0);
        await page.keyboard.press("Escape");
        await requests.waitFor({ state: "hidden" });
      }
      assert.ok(await diagram.locator(".react-flow__controls").evaluate((controls) => {
        const frame = controls.closest('[aria-label="Application diagram"]').getBoundingClientRect();
        const bounds = controls.getBoundingClientRect();
        return bounds.top >= frame.top && bounds.bottom <= frame.bottom && bounds.left >= frame.left && bounds.right <= frame.right;
      }));
      await diagram.locator(".react-flow__edge[aria-label^='Proposed mapping']").first().waitFor({ state: "attached" });
      assert.equal(await diagram.locator(".react-flow__edge:not([aria-label^='Proposed mapping'])").count(), 2);
      assert.equal(await page.getByText(/Application stack|Build and testing tools|SQLAlchemy|Proposed hosting on AKS|Show (main|all) connections/).count(), 0);
      await diagram.getByRole("button", { name: "Azure Kubernetes Service (AKS), proposed", exact: true }).waitFor();
      await diagram.getByRole("button", { name: "Azure Container Registry, proposed", exact: true }).waitFor();
      const apiManagement = diagram.getByRole("button", { name: "Azure API Management, proposed", exact: true });
      await apiManagement.waitFor();
      await diagram.getByRole("button", { name: "Azure Database for PostgreSQL Flexible Server, proposed" }).waitFor();
      assert.equal(await diagram.locator(".react-flow__edge[aria-label='Proposed mapping from Application database to Azure Database for PostgreSQL Flexible Server']").count(), 1);
      const a = await frontend.boundingBox();
      const b = await diagram.getByRole("button", { name: "FastAPI backend, approved" }).boundingBox();
      assert.equal(width === 390 ? Math.abs(a.x - b.x) < 3 && a.y < b.y : Math.abs(a.y - b.y) < 3 && a.x < b.x, true);
      const panel = page.getByRole("tabpanel", { name: "Infrastructure" });
      assert.ok(await panel.evaluate((element) => element.scrollWidth <= element.clientWidth + 1));
      const canvasWidth = (await diagram.boundingBox()).width;
      if (process.env.AIAE_ARCHITECTURE_SCREENSHOTS) {
        await page.screenshot({ path: join(process.env.AIAE_ARCHITECTURE_SCREENSHOTS, `architecture-${width}.png`) });
      }
      await frontend.focus();
      await page.keyboard.press("Enter");
      const description = page.getByRole("tooltip");
      await description.waitFor();
      assert.equal(await description.innerText(), "Displays tasks.");
      assert.equal(await page.getByRole("dialog").count(), 0);
      await page.keyboard.press("Escape");
      await description.waitFor({ state: "hidden" });
      await frontend.and(page.locator(":focus")).waitFor();
      await page.waitForFunction((width) => {
        const graph = document.querySelector('[aria-label="Application diagram"]');
        return graph && Math.abs(graph.getBoundingClientRect().width - width) < 2;
      }, canvasWidth);
      await apiManagement.click();
      await description.waitFor();
      assert.equal(await description.innerText(), "Ingress gateway and CORS");
      const bounds = await description.boundingBox();
      assert.ok(bounds.x >= 0 && bounds.x + bounds.width <= width);
      await apiManagement.click();
      await description.waitFor({ state: "hidden" });
      await page.getByRole("tab", { name: "AI architecture" }).click();
      if (width === 1440) {
        const heading = page.getByRole("heading", { name: "AI not required" });
        await heading.waitFor();
        const card = heading.locator("..");
        const panelBounds = await page.getByRole("tabpanel", { name: "AI architecture" }).boundingBox();
        const cardBounds = await card.boundingBox();
        assert.ok(cardBounds.width <= 576);
        assert.ok(Math.abs(cardBounds.x + cardBounds.width / 2 - panelBounds.x - panelBounds.width / 2) < 2);
        assert.ok(Math.abs(cardBounds.y + cardBounds.height / 2 - panelBounds.y - panelBounds.height / 2) < 2);
        await card.getByText("Task management uses business rules.", { exact: true }).waitFor();
        await card.getByText("Supporting evidence", { exact: true }).click();
        await card.getByText("REQ-001", { exact: true }).waitFor();
        assert.equal(await page.getByRole("button", { name: "Full screen", exact: true }).count(), 0);
        assert.equal(await page.getByLabel("Runtime AI stack").count(), 0);
      } else {
        await checkFullscreen("AI architecture");
        await checkFullscreenDetails("AI architecture", "METIQ adapter, approved", "METIQ adapter", "Draft a task summary.");
        await requestButton.click();
        const requests = page.getByRole("dialog", { name: "Change requests", exact: true });
        await requests.getByText("Please improve the infrastructure diagram.").waitFor();
        await requests.getByRole("button", { name: "Close", exact: true }).click();
        await requests.waitFor({ state: "hidden" });
        await page.getByRole("button", { name: "Full screen", exact: true }).click();
        await page.getByRole("dialog", { name: "AI architecture full screen" }).getByRole("button", { name: "Change requests", exact: true }).click();
        await requests.getByText("Please improve the infrastructure diagram.").waitFor();
        assert.equal(await page.getByRole("dialog", { name: "AI architecture full screen" }).count(), 0);
        await requests.getByRole("button", { name: "Close", exact: true }).click();
        await requests.waitFor({ state: "hidden" });
        const stack = page.getByLabel("Runtime AI stack");
        await stack.getByText("AI adapter", { exact: true }).waitFor();
        await stack.getByText("METIQ", { exact: true }).waitFor();
        await stack.getByText("Approved test model v2", { exact: true }).waitFor();
        await stack.getByText("LangSmith", { exact: true }).waitFor();
        await page.getByRole("button", { name: "METIQ adapter, approved" }).click();
        await description.waitFor();
        assert.equal(await description.innerText(), "Draft a task summary.");
        await page.getByRole("tab", { name: "AI architecture" }).click();
        await description.waitFor({ state: "hidden" });
      }
      branchFixture = true;
      await page.reload();
      await diagram.getByRole("button", { name: "In-app notifications, approved" }).waitFor();
      await diagram.getByRole("button", { name: "API gateway, proposed" }).waitFor();
      await diagram.locator('.react-flow__edge[aria-label="In-app notification feed"]').waitFor({ state: "attached" });
      assert.equal(await diagram.locator(".react-flow__edge:not([aria-label^='Proposed mapping'])").count(), 6);
      assert.equal(await diagram.getByRole("button", { name: /Azure Key Vault/ }).count(), 1);
      assert.equal(await diagram.locator(".react-flow__edge[aria-label='Proposed mapping from FastAPI backend to Azure Key Vault']").count(), 1);
      await panel.evaluate((element) => { element.scrollTop = 40; });
      await diagram.getByRole("button", { name: "Fit view" }).click();
      await page.waitForFunction(() => {
        const graph = document.querySelector('[aria-label="Application diagram"]');
        const panel = graph?.closest('[role="tabpanel"]');
        const bounds = graph?.getBoundingClientRect();
        const edge = graph?.querySelector('[aria-label="In-app notification feed"] .react-flow__edge-path');
        return panel?.scrollTop === 0 && edge && [...graph.querySelectorAll(".react-flow__node"), edge].every((element) => {
          const rect = element.getBoundingClientRect();
          return rect.width > 0 && rect.height > 0 && rect.x >= bounds.x && rect.y >= bounds.y
            && rect.right <= bounds.right && rect.bottom <= bounds.bottom;
        });
      });
      if (process.env.AIAE_ARCHITECTURE_SCREENSHOTS) {
        await page.screenshot({ path: join(process.env.AIAE_ARCHITECTURE_SCREENSHOTS, `notification-flow-${width}.png`) });
      }
      await diagram.getByRole("button", { name: "FastAPI backend, approved" }).click();
      await description.waitFor();
      assert.equal(await description.innerText(), "Saves task changes.");
      await diagram.locator(".react-flow__pane").click({ position: { x: 5, y: 5 } });
      await description.waitFor({ state: "hidden" });
      assert.equal(await page.getByRole("dialog").count(), 0);
      await page.getByRole("tab", { name: "AI architecture" }).click();
      const map = page.getByLabel("AI architecture diagram");
      await map.getByRole("button", { name: "Step 0, approved" }).waitFor();
      assert.equal(await map.locator("[data-architecture-node]").count(), 11);
      assert.equal(await page.getByText("Find a node", { exact: true }).count(), 0);
      assert.ok(await map.evaluate((element) => element.scrollWidth <= element.clientWidth + 1));
      const last = map.getByRole("button", { name: "Step 8, approved" });
      await last.focus();
      await map.locator('[data-source="step8"][data-target="step0"]').waitFor({ state: "attached" });
      assert.equal(await map.locator("[data-source]").count(), 3);
      await last.click();
      await description.waitFor();
      assert.equal(await description.innerText(), "Checks the request before sending it.");
      await page.keyboard.press("Escape");
      await description.waitFor({ state: "hidden" });
      const attach = page.getByRole("button", { name: "Request changes", exact: true });
      assert.ok(await attach.locator("svg").isVisible());
      await attach.click();
      await page.getByLabel("Attached review items").getByText("Architecture", { exact: true }).waitFor();
      assert.deepEqual(errors, []);
      await page.close();
    }
  } finally {
    await browser.close();
  }
});
