import assert from "node:assert/strict";
import { resolve, sep } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const origin = "http://localhost:8000";
const dist = fileURLToPath(new URL("../dist", import.meta.url));
const id = "728c27ff-e884-4133-9be3-70ef7e2fc9d4";
const base = `/systems/${id}`;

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
        id: "reviewer", user_id: "reviewer", name: "Project Owner", is_workspace_admin: true,
      } });
      if (api === base) return json({ id, display_name: "Decision review", status: "active",
        current_stage: "build", working_version_id: "working",
        current_user_roles: ["business_owner", "technical_owner"],
        review_gate_roles: { build: ["technical_owner"] },
        review_gate_approvers: { build: ["reviewer"] },
      });
      if (api === `${base}/lifecycle`) return json({
        current_stage: "build", artifacts,
        runs: [{ id: "build", action: "start_build", status: "failed", current_stage: "build" }],
      });
      if (api.endsWith("/build/task-activity")) return json({ tasks: [] });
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
      if (api.endsWith("/events")) return route.fulfill({ contentType: "text/event-stream", body: "" });
      return json({ items: [], total: 0 });
    });

    await page.goto(`${origin}${base}/build/tasks`);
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
