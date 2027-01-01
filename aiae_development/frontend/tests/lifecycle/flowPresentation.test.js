import assert from "node:assert/strict";
import test from "node:test";
import { FLOW_NODE_HEIGHT, FLOW_NODE_WIDTH, conditionDetailForDisplay, flowBranchConditions, flowCardLabel, flowCondition, isFlowDecision, layoutFlow, positionFlow, workflowCatalog, workflowOptions, workflowSteps } from "../../src/Components/System/Lifecycle/Design/flowPresentation.js";

const edge = (to_step_id, condition = "Always") => ({ to_step_id, condition });
const step = (step_id, name, transitions = [], fields = {}) => ({ step_id, name, transitions, ...fields });
const index = (...steps) => new Map(steps.map((item) => [item.step_id, item]));
const ids = (layout) => layout.nodes.map(({ step: item }) => item.step_id);

test("uses Yes and No only for explicit labels or complementary checks", () => {
  assert.deepEqual(flowCondition("Yes — details match"), { answer: "Yes", detail: "details match" });
  assert.deepEqual(flowCondition("No."), { answer: "No", detail: "" });
  assert.deepEqual(flowCondition("No records were received"), { detail: "No records were received" });
  const signIn = step("auth", "Are credentials valid and account active?", [edge("error", "Credentials invalid or account inactive"), edge("dashboard", "Credentials valid and account active")]);
  assert.deepEqual(flowBranchConditions(signIn).map(({ answer }) => answer), ["No", "Yes"]);
  assert.deepEqual(flowBranchConditions({ ...signIn, name: "Check account" }).map(({ answer }) => answer), [undefined, undefined]);
});

test("keeps meaningful validation details while dropping repeated decision captions", () => {
  const signIn = step("auth", "Authenticate credentials", [edge("failed"), edge("opened")]);
  assert.equal(conditionDetailForDisplay({ label: "Yes", detail: "Credentials valid and user authenticated" }, signIn), undefined);
  assert.equal(conditionDetailForDisplay({ label: "No", detail: "Credentials invalid or account missing" }, signIn), "The email or password is incorrect, or there’s no account for that email");
  assert.equal(conditionDetailForDisplay({ label: "Yes", detail: "Credentials valid and password has 12 characters" }, signIn), "Credentials valid and password has 12 characters");
  assert.equal(conditionDetailForDisplay({ label: "Yes", detail: "The details are valid." }, { ...signIn, name: "Are the details valid?" }), undefined);
  assert.equal(flowCardLabel(step("failed", "Reject invalid login")), "Couldn’t sign in");
  assert.equal(flowCardLabel(step("opened", "Grant application access"), { signIn: true }), "Signed in");
  assert.equal(flowCardLabel(step("opened", "Grant application access")), "Grant application access");
});

test("lays out each user action and outcome without selecting a branch", () => {
  const graph = index(
    step("open", "Open sign-in page", [edge("enter")]),
    step("enter", "Enter email and password", [edge("check")]),
    step("check", "Can the user sign in?", [edge("ok", "Details are correct"), edge("denied", "Details are incorrect")]),
    step("ok", "Signed in"), step("denied", "Access denied"),
  );
  const layout = positionFlow(layoutFlow(graph, "open"), new Map());
  assert.deepEqual(ids(layout), ["open", "enter", "check", "ok", "denied"]);
  assert.deepEqual(layout.links.filter(({ source }) => source === "check").map(({ label }) => label), ["Details are correct", "Details are incorrect"]);
  assert.ok(layout.nodes[2].position.y < layout.nodes[3].position.y);
  assert.equal(layout.nodes[3].position.y, layout.nodes[4].position.y);
});

test("left to right changes positions without changing steps, branches, or retry links", () => {
  const graph = index(
    step("start", "Enter details", [edge("check")]),
    step("check", "Are the details correct?", [edge("ok", "Yes"), edge("retry", "No")]),
    step("ok", "Complete"),
    step("retry", "Show error", [edge("start", "Try again")]),
  );
  const flow = layoutFlow(graph, "start", { complete: true });
  const heights = new Map([["check", 180], ["ok", 240]]);
  const vertical = positionFlow(flow, heights);
  const horizontal = positionFlow(flow, heights, true);
  assert.deepEqual(ids(horizontal), ids(vertical));
  const withoutRoutes = (layout) => layout.links.map((link) => ({ ...link, route: null }));
  assert.deepEqual(withoutRoutes(horizontal), withoutRoutes(vertical));
  assert.equal(horizontal.links.find(({ source }) => source === "retry").returns, true);
  const [start, check, ok, retry] = horizontal.nodes.map(({ position }) => position);
  assert.equal(start.y + FLOW_NODE_HEIGHT / 2, check.y + heights.get("check") / 2);
  assert.ok(check.x - start.x > FLOW_NODE_WIDTH);
  assert.ok(ok.x - check.x > FLOW_NODE_WIDTH);
  assert.equal(ok.x, retry.x);
  assert.ok(retry.y - ok.y > heights.get("ok"));
  assert.ok(vertical.nodes[2].position.y > vertical.nodes[1].position.y + heights.get("check"));
  for (const layout of [horizontal, vertical]) {
    const { route } = layout.links.find(({ source }) => source === "retry");
    assert.ok(layout.nodes.every(({ position, height }) => route.bypass > (route.horizontal ? position.y + height : position.x + FLOW_NODE_WIDTH)));
  }
  assert.equal(horizontal.nodes[0].height, FLOW_NODE_HEIGHT);
});

test("right to left mirrors card edges and bends without reversing retry semantics", () => {
  const flow = layoutFlow(index(
    step("start", "Start", [edge("review")]),
    step("review", "Check", [edge("start", "Retry"), edge("done", "Finish")]),
    step("done", "Done"),
  ), "start", { complete: true });
  const forward = positionFlow(flow, new Map(), true);
  const reverse = positionFlow(flow, new Map(), true, true);
  assert.deepEqual(reverse.bounds, forward.bounds);
  const mirror = forward.bounds.width + 2 * forward.bounds.x;
  for (const [index, node] of forward.nodes.entries()) {
    const opposite = reverse.nodes[index];
    assert.equal(opposite.position.x, mirror - node.position.x - FLOW_NODE_WIDTH);
    assert.equal(opposite.position.y, node.position.y);
    assert.equal(opposite.step.step_id, node.step.step_id);
  }
  for (const [index, link] of forward.links.entries()) {
    const { exit, entry } = link.route;
    assert.deepEqual(reverse.links[index], { ...link, route: { ...link.route, exit: mirror - exit, entry: mirror - entry } });
  }
});

test("wide horizontal branches stay together and respect measured card heights", () => {
  const branches = Array.from({ length: 10 }, (_, i) => step("b" + i, "Check " + i, [edge("done")]));
  const start = step("start", "Route", branches.map((item) => edge(item.step_id)));
  const graph = layoutFlow(index(start, ...branches, step("done", "Save")), "start", { complete: true });
  const layout = positionFlow(graph, new Map([["b2", 310]]), true);
  const column = layout.nodes.filter((node) => node.depth === 1);
  for (const [index, node] of column.slice(1).entries()) {
    assert.ok(node.position.y > column[index].position.y + column[index].height);
  }
  assert.equal(layout.nodes.at(-1).position.y, layout.nodes[0].position.y);
  const paths = layout.links.filter((link) => link.target === "done");
  assert.notEqual(paths[0].route.exit, paths[1].route.exit);
});

test("lists only neutral entry routes as workflows and preserves separate inputs", () => {
  const chooser = step("entry", "Route intake requests", [edge("login", "User wants to sign in"), edge("upload", "Staff uploads a file")]);
  const graph = index(chooser, step("login", "Open sign-in page", [edge("done")]), step("upload", "Read file", [edge("done")]), step("done", "Complete"));
  const options = workflowOptions(chooser, graph);
  assert.deepEqual(options.map(({ label }) => label), ["User wants to sign in", "Staff uploads a file"]);
  assert.deepEqual(ids(layoutFlow(graph, options[1].to_step_id)), ["upload", "done"]);
  assert.deepEqual(workflowOptions({ ...chooser, input_ids: ["SRC-001"] }, graph), []);
  assert.deepEqual(workflowOptions({ ...chooser, name: "Are the details correct?" }, graph), []);
});

test("typed routers and decisions do not depend on their visible names", () => {
  const start = step("entry", "Available workflows", [edge("a", "Upload a file"), edge("b", "Receive an update")], { kind: "router" });
  const graph = index(start, step("a", "Import file"), step("b", "Read update"));
  assert.deepEqual(workflowOptions(start, graph).map(({ label }) => label), ["Upload a file", "Receive an update"]);
  assert.equal(isFlowDecision(start), false);
  assert.equal(isFlowDecision({ ...start, kind: "decision" }), true);
  assert.deepEqual(workflowOptions({ ...start, kind: "decision", name: "Route the request" }, graph), []);
});

test("shows retry and missing targets without looping or silently claiming completion", () => {
  const graph = index(step("start", "Enter details", [edge("check")]), step("check", "Check details", [
    edge("start", "Try again"),
    edge("unavailable", "Look up the account"),
  ]));
  const layout = layoutFlow(graph, "start");
  assert.deepEqual(ids(layout), ["start", "check"]);
  assert.equal(layout.missingCount, 1);
  assert.deepEqual(layout.links.find(({ returns }) => returns), { id: "check-0", source: "check", target: "start", label: "Try again", returns: true });
});

test("keeps journeys separate in the dropdown and joins them in the complete view", () => {
  const start = step("start", "Submit Sign-In Credentials", [edge("validation")]);
  const graph = index(start,
    step("validation", "Are required fields present?", [edge("missing", "Fields are missing"), edge("auth", "Fields are present")]),
    step("missing", "Show required field error", [edge("start", "User retries sign-in")]),
    step("auth", "Can the user sign in?", [edge("blocked", "Details do not match"), edge("home", "Details match")]),
    step("blocked", "Sign-in blocked", [edge("start", "User retries sign-in")]),
    step("home", "Open dashboard", [edge("create", "User selects list creation"), edge("search", "User chooses search")]),
    step("create", "Enter list details", [edge("home", "Saved")]),
    step("search", "Search lists"),
  );
  const { entries, boundaries } = workflowCatalog(start, graph);
  assert.deepEqual(entries.map(({ label }) => label), ["Sign in", "List creation", "Search"]);
  const auth = layoutFlow(graph, start.step_id, { boundaries });
  assert.deepEqual(ids(auth), ["start", "validation", "auth", "missing", "blocked", "home"]);
  assert.equal(auth.nodes.find(({ step }) => step.step_id === "home").boundary, true);
  assert.ok(auth.links.find(({ source, target }) => source === "missing" && target === "start").returns);
  assert.deepEqual(ids(layoutFlow(graph, entries[1].to_step_id, { boundaries })), ["create", "home"]);
  const complete = layoutFlow(graph, start.step_id, { complete: true, boundaries });
  assert.equal(complete.nodes.length, graph.size);
  assert.equal(complete.links.length, [...graph.values()].reduce((n, step) => n + step.transitions.length, 0));
  assert.ok(complete.links.find(({ source, target }) => source === "create" && target === "home").returns);
});

test("lists incoming requests as workflows even when the router documents malformed requests", () => {
  const router = step("entry", "Route application request", [
    edge("auth", "Incoming user authentication request"),
    edge("create", "Incoming task creation request"),
  ], { input_ids: [], output_ids: [], rules: ["Route without changing the request"], failure_handling: ["Reject malformed requests"] });
  const auth = step("auth", "Authenticate credentials", [
    edge("blocked", "Credentials invalid or account missing"),
    edge("granted", "Credentials valid and user authenticated"),
  ]);
  const graph = index(router, auth, step("create", "Create task"), step("blocked", "Reject invalid login"), step("granted", "Grant application access"));
  const { entries, boundaries } = workflowCatalog(router, graph);
  assert.deepEqual(entries.map(({ label, routeFrom }) => [label, routeFrom]), [["Sign in", "entry"], ["Create task", "entry"]]);
  const signIn = positionFlow(layoutFlow(graph, entries[0].to_step_id, { boundaries }), new Map());
  assert.deepEqual(ids(signIn), ["auth", "granted", "blocked"]);
  assert.ok(signIn.nodes[1].position.x < signIn.nodes[2].position.x);
  assert.deepEqual(flowBranchConditions(auth).map(({ answer }) => answer), ["No", "Yes"]);
  assert.deepEqual(workflowOptions({ ...router, output_ids: ["MAP-001"] }, graph), []);
});


test("preserves distinct saved conditions when two branches share a destination", () => {
  const graph = index(step("check", "Check the application", [edge("done", "Case A"), edge("done", "Case B")]), step("done", "Save"));
  const layout = layoutFlow(graph, "check");
  assert.deepEqual(ids(layout), ["check", "done"]);
  assert.deepEqual(layout.links.map(({ id, label }) => [id, label]), [["check-0", "Case A"], ["check-1", "Case B"]]);
});

test("saved workflow views share a start and only show their selected branches", () => {
  const start = step("route", "Route request", [
    edge("shared", "Consultation"), edge("shared", "Callback"), edge("closed", "Unavailable"),
  ], { kind: "decision" });
  const graph = index(start, step("shared", "Prepare handoff", [edge("closed")]), step("closed", "Close"));
  const { entries, boundaries } = workflowCatalog(start, graph, [
    { label: "Consultation", entry_step_id: "route", branches: [{ from_step_id: "route", condition: "Consultation" }] },
    { label: "Callback", entry_step_id: "route", branches: [{ from_step_id: "route", condition: "Callback" }] },
  ]);
  assert.deepEqual(entries.map(({ label }) => label), ["Consultation", "Callback"]);
  for (const view of entries) {
    const scoped = layoutFlow(workflowSteps(graph, view.branches), view.to_step_id, { boundaries });
    assert.deepEqual(ids(scoped), ["route", "shared"]);
    assert.deepEqual(scoped.links.map(({ label }) => label), [view.label]);
    assert.equal(scoped.nodes[1].step.continues, true);
  }
  assert.equal(layoutFlow(graph, "route", { complete: true }).links.length, 4);
});

test("saved scenario diagrams stay out of the workflow menu on older versions", () => {
  const views = [
    { label: "Access denied · REQ-001-SC-01", scenario_ids: ["REQ-001-SC-01"] },
    { label: "Sign in", entry_step_id: "login", scenario_ids: [] },
    { label: "Access denied · REQ-001-SC-02", scenario_ids: ["REQ-001-SC-02"] },
    { label: "Sign out", entry_step_id: "logout" },
  ];
  const { entries } = workflowCatalog(null, new Map(), views);
  assert.deepEqual(entries.map(({ to_step_id }) => to_step_id), ["login", "logout"]);
  assert.equal(workflowCatalog(null, new Map(), [views[0]]).entries.length, 0);
});

test("continues a saved journey through its verified handoff to both landing states", () => {
  const start = step("signin", "Sign in", [edge("session")]);
  const graph = index(start,
    step("session", "Check session", [edge("list", "Active"), edge("expired", "Expired")]),
    step("list", "Load list", [edge("empty", "No tasks"), edge("tasks", "Has tasks")]),
    step("empty", "Empty list"), step("tasks", "Show list"), step("expired", "Expired"));
  const view = {
    label: "Sign in", entry_step_id: "signin", handoff_step_ids: ["session"],
    branches: [{ from_step_id: "signin", condition: "Always" }],
  };
  const aggregate = { ...view, label: "Authentication" };
  const targets = [
    { label: view.label, kind: "journey", required_step_ids: ["signin", "session"] },
    { label: aggregate.label, kind: "authentication", required_step_ids: ["signin"] },
  ];
  const path = { trigger_step_id: "signin", required_step_ids: ["session", "list"], result_step_ids: ["tasks", "empty"] };
  const catalog = () => workflowCatalog(start, graph, [view, aggregate], [path], targets).entries;
  const entries = catalog();
  assert.deepEqual(entries.map((entry) => entry.label), ["Sign in"]);
  const combined = { trigger_step_id: "session", result_step_ids: ["expired"], additional_runs: [path] };
  const alternate = workflowCatalog(start, graph, [view, aggregate], [combined], targets);
  assert.deepEqual(alternate.entries[0].branches, entries[0].branches);
  const selected = workflowSteps(graph, entries[0].branches);
  assert.deepEqual(ids(layoutFlow(selected, "signin")), ["signin", "session", "list", "empty", "tasks"]);
  assert.equal(view.branches.length, 1);
  aggregate.branches = [...view.branches, { from_step_id: "session", condition: "Expired" }];
  assert.equal(catalog().length, 2);
  graph.get("session").transitions.push(edge("list", "Restored"));
  assert.deepEqual(catalog()[0].branches, view.branches);
});
