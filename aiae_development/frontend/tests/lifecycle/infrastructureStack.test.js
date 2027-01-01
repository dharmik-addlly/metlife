import assert from "node:assert/strict";
import test from "node:test";
import { aiNodeStatus, applicationRoute, architectureRoute, workflowLabels, runtimeBindings, azureDeploymentGroups, hasLocalPilot, infrastructureLabel, infrastructureLabels, infrastructureStack, infrastructureTopology, primaryInfrastructureConnections, runtimeAiStack } from "../../src/Components/System/Lifecycle/Design/infrastructureStack.js";

const nodes = [
  { node_id: "front", label: "Web Frontend Client", technology: "React.js SPA" },
  { node_id: "gateway", label: "API Gateway & Ingress", technology: "Azure ingress" },
  { node_id: "api", label: "Backend Application API Service", technology: "Express" },
  { node_id: "db", label: "Primary Relational Database", technology: "PostgreSQL" },
  { node_id: "audit", label: "Activity & Audit Log Store", technology: "PostgreSQL" },
];

test("the planned frontend and backend have plain, truthful labels", () => {
  assert.equal(infrastructureLabel(nodes[0], "react-fastapi"), "React frontend");
  assert.equal(infrastructureLabel(nodes[2], "react-fastapi"), "FastAPI backend");
  assert.equal(infrastructureLabel(nodes[2]), "Application API");
  assert.equal(infrastructureLabel(nodes[3], "react-fastapi"), "Application database");
  assert.equal(infrastructureLabel(nodes[1], "react-fastapi"), "API gateway");
  const aks = { label: "Azure Kubernetes Service (AKS)", technology: "Runs React and FastAPI" };
  assert.equal(infrastructureLabel(aks, "react-fastapi"), aks.label);
});

test("a saved notification feed remains visible while its return edge stays out of main layout ordering", () => {
  const edge = (source, target) => ({ source, target });
  const feed = edge("notification", "front");
  const graph = [...nodes, { node_id: "notification", label: "In-app Notification Engine" }];
  const result = primaryInfrastructureConnections(graph, [
    edge("front", "gateway"), edge("gateway", "api"), edge("api", "notification"), feed,
  ]);
  assert.deepEqual(result.at(-1), { ...feed, feedback: true, displayLabel: "In-app notification feed" });
});

test("a proposed Key Vault linked to its own diagram node appears once with its saved application peers", () => {
  const view = { nodes: [...nodes, { node_id: "vault", label: "Azure Key Vault (Secrets Management)", status: "proposed" }],
    edges: [{ source: "api", target: "vault" }, { source: "vault", target: "api" }] };
  const keyVault = { layer: "azure", name: "Azure Key Vault", component_ids: ["vault"] };
  const result = infrastructureTopology({ build_profile_id: "react-fastapi", technology_stack: [keyVault] }, view);
  assert.deepEqual(result.applicationNodes, nodes);
  assert.deepEqual(result.azureServices, [{ ...keyVault, component_ids: ["api"] }]);
  assert.deepEqual(keyVault.component_ids, ["vault"], "Saved architecture is not mutated");
});

test("new designs display the server-recorded stack", () => {
  const rows = [{ layer: "azure", name: "Azure SQL Database", component_ids: ["db"] }];
  assert.deepEqual(infrastructureStack({ build_profile_id: "react-fastapi", technology_stack: rows }), rows);
});

test("explicit Azure and QA database nodes do not repeat as deployment cards", () => {
  const view = { nodes: [...nodes,
    { node_id: "aks", label: "Azure Kubernetes Service" },
    { node_id: "acr", label: "Azure Container Registry" },
    { node_id: "postgres", label: "Azure Database for PostgreSQL" },
    { node_id: "sqlite", label: "SQLite QA database", technology: "SQLite, SQLAlchemy" },
  ], edges: [{ source: "aks", target: "front" }, { source: "aks", target: "api" }, { source: "acr", target: "aks" }] };
  const technology_stack = [
    { layer: "azure", name: "AKS", component_ids: ["aks", "front", "api"] },
    { layer: "azure", name: "Azure Container Registry (ACR)", component_ids: ["aks"] },
    { layer: "azure", name: "Azure Database for PostgreSQL Flexible Server", component_ids: ["postgres"] },
    { layer: "deployment", name: "SQLite", component_ids: ["sqlite"] },
    { layer: "azure", name: "Azure Monitor", component_ids: ["api"] },
  ];
  const value = { build_profile_id: "react-fastapi", technology_stack };
  const result = infrastructureTopology(value, view);
  assert.deepEqual(result.applicationNodes, view.nodes);
  assert.deepEqual(result.azureServices, [technology_stack[4]]);
  assert.deepEqual(infrastructureTopology(value, { ...view, edges: [] }).azureServices,
    [technology_stack[0], technology_stack[1], technology_stack[4]], "Keep bindings that lack a saved edge");
});

test("legacy views preserve saved deployment choices without inventing resources", () => {
  const rows = infrastructureStack({
    views: [{ kind: "infrastructure", nodes }],
    technology_stack: [
      { layer: "backend", name: "Prisma", component_ids: ["api"] },
      { layer: "azure", name: "Azure App Service", component_ids: ["api"] },
      { layer: "azure", name: "Azure Monitor Application Insights", component_ids: ["audit"] },
      { layer: "azure", name: "Azure Key Vault", purpose: "JWT encryption secrets", component_ids: ["api"] },
      { layer: "azure", name: "Azure SQL Database", component_ids: ["db"] },
    ],
  });
  assert.deepEqual(rows.map((item) => item.name), ["Azure App Service", "Azure Monitor Application Insights", "Azure Key Vault", "Azure SQL Database"]);
  assert.deepEqual(rows.find((item) => /Monitor/.test(item.name)).component_ids, ["audit"]);
  assert.deepEqual(infrastructureStack({ views: [{ kind: "infrastructure", nodes }] }), []);
});

test("a post-pilot proposal needs explicit local hosting and no existing Azure services", () => {
  const local = {
    deployment_override: { quote: "Run the pilot locally with fictional accounts." },
    views: [{ kind: "infrastructure", nodes: [{ label: "SQLite (local acceptance)" }] }],
    technology_stack: [{ layer: "deployment", name: "Local pilot host" }],
  };
  assert.equal(hasLocalPilot(local), true);
  assert.equal(hasLocalPilot({ ...local, deployment_override: null }), false);
  assert.equal(hasLocalPilot({ ...local, deployment_override: { quote: "Use private hosting." } }), false);
  assert.equal(hasLocalPilot({ ...local, technology_stack: [{ layer: "azure", name: "Azure Monitor" }] }), false);
  assert.equal(hasLocalPilot({ ...local, views: [{ kind: "infrastructure", nodes: [{ label: "Azure Monitor" }] }] }), false);
});

test("the runtime summary names LangChain only for a recorded AI component", () => {
  const view = { kind: "ai", nodes: [{ node_id: "agent", label: "Model inference", technology: "METIQ" }] };
  assert.equal(runtimeAiStack(view).integration, undefined);
  assert.equal(runtimeAiStack(view, [{ name: "langchain", component_ids: ["web"] }]).integration, undefined);
  assert.equal(runtimeAiStack(view, [{ name: "langchain", component_ids: ["agent"] }]).integration, "LangChain");
  assert.equal(runtimeAiStack({ ...view, nodes: [{ label: "Model inference", technology: "LangChain" }] }).integration, "LangChain");
  assert.equal(runtimeAiStack({ ...view, not_applicable: { reason: "No runtime inference" } }), null);
});

test("the model inventory stays provider-neutral when the design leaves access open", () => {
  const view = { kind: "ai", nodes: [{ label: "Model inference", technology: "Language model" }] };
  assert.deepEqual(runtimeAiStack(view), { platform: null, model: "Pending selection" });
  assert.equal(runtimeAiStack({ ...view, nodes: [{ label: "Inference", technology: "METIQ" }] }).platform, "METIQ");
});

test("the AI summary distinguishes the saved adapter, model and tracing service", () => {
  const view = { kind: "ai", runtime_model: "Configured model", nodes: [
    { label: "METIQ adapter", technology: "Model adapter" },
    { label: "Trace sink", technology: "LangSmith" },
  ] };
  assert.deepEqual(runtimeAiStack(view), { platform: "METIQ", model: "Configured model", observability: "LangSmith" });
  assert.equal(runtimeAiStack({ ...view, kind: "infrastructure" }), null);
});

test("the summary graph keeps all components connected without reverse-path spaghetti", () => {
  const edge = (source, target) => ({ source, target });
  const edges = [
    edge("db", "api"), edge("gateway", "front"), edge("front", "api"),
    edge("api", "db"), edge("api", "audit"), edge("audit", "front"),
  ];
  assert.deepEqual(primaryInfrastructureConnections(nodes, edges),
    [edge("gateway", "front"), edge("front", "api"), edge("api", "db"), edge("api", "audit")]);
});

test("the deployment diagram keeps verified service mappings and does not invent links for unmapped services", () => {
  const row = (name, component_ids, layer = "azure") => ({ name, component_ids, layer });
  const groups = azureDeploymentGroups([
    row("Azure Kubernetes Service (AKS)", ["front", "api", "front"]),
    row("Azure API Management", ["gateway", "old-gateway"]),
    row("Azure Key Vault", ["missing"]),
    row("Private runtime", ["api"], "deployment"),
    row("React", ["front"], "frontend"),
  ], new Map(nodes.map((item) => [item.node_id, item])));
  assert.deepEqual(groups.map(({ key, services }) => [key, services.map(({ service, componentIds }) => [service.name, componentIds])]), [
    ["network", [["Azure API Management", ["gateway"]]]],
    ["hosting", [["Azure Kubernetes Service (AKS)", ["front", "api"]]]],
    ["operations", [["Azure Key Vault", []], ["Private runtime", ["api"]]]],
  ]);
});

test("legacy stack labels do not hide distinct client, application and worker roles", () => {
  const components = ["infra-staff-browser", "infra-frontend", "infra-intake-client", "infra-api", "infra-worker"]
    .map((node_id, i) => ({ node_id, label: i < 2 ? "React frontend" : "FastAPI backend" }));
  const labels = infrastructureLabels(components, "react-fastapi");
  assert.deepEqual([...labels.values()], ["Staff browser", "React frontend", "Intake client", "FastAPI backend", "Worker"]);
  assert.equal(components[4].label, "FastAPI backend");
});

test("selected AI roles are distinct from proposed tracing and pending model access", () => {
  const bindings = runtimeBindings({ build_profile_id: "react-fastapi", technology_stack: [
    { name: "langgraph", component_ids: ["api", "worker", "engine"] },
    { name: "METIQ adapter", component_ids: ["adapter", "model"] },
  ] });
  assert.deepEqual([...bindings.graph], ["api", "worker", "engine"]);
  const engine = { node_id: "engine", label: "Workflow", technology: "LangGraph", status: "proposed" };
  assert.equal(aiNodeStatus(engine, bindings), undefined);
  assert.equal(engine.status, "proposed");
  assert.equal(aiNodeStatus(engine, runtimeBindings({})), "proposed");
  assert.equal(aiNodeStatus({ node_id: "adapter", label: "METIQ adapter", status: "proposed" }, bindings), undefined);
  assert.equal(aiNodeStatus({ label: "Writer", technology: "LangGraph bounded inference via METIQ", status: "proposed" }, bindings), undefined);
  assert.equal(aiNodeStatus({ label: "LangSmith", status: "proposed" }, bindings), "proposed");
  assert.equal(aiNodeStatus({ node_id: "model", label: "Model endpoint", status: "unresolved" }, bindings), "unresolved");
  assert.equal(aiNodeStatus({ label: "Optional service", status: "proposed" }, bindings), "proposed");
});

test("shared AI components need one infrastructure card even when referenced from both views", () => {
  const service = { layer: "deployment", name: "LangSmith", component_ids: ["infra-trace", "ai-trace", "api"] };
  const view = { nodes: [...nodes, { node_id: "infra-trace", label: "LangSmith" }],
    edges: [{ source: "api", target: "infra-trace" }] };
  assert.deepEqual(infrastructureTopology({ technology_stack: [service] }, view).azureServices, []);
  assert.deepEqual(runtimeAiStack({ kind: "ai", nodes: [
    { label: "Workflow", technology: "LangGraph" }, { label: "LangSmith" }, { label: "METIQ" },
  ] }), { orchestration: "LangGraph", observability: "LangSmith", model: "Pending selection", platform: "METIQ" });
});

test("an ingress inventory alias reuses a connected card and retains missing bindings", () => {
  const ingress = { node_id: "gateway", label: "HTTPS Ingress" };
  const service = { layer: "deployment", name: "Kubernetes HTTPS Ingress", component_ids: ["gateway", "api"] };
  const value = { technology_stack: [service] };
  const view = { nodes: [ingress, nodes[2]], edges: [{ source: "gateway", target: "api" }] };
  assert.deepEqual(infrastructureTopology(value, view).azureServices, []);
  assert.equal(infrastructureTopology(value, { ...view, edges: [] }).azureServices.length, 1);
});

test("the primary route follows recorded request edges even with a longer hosting path", () => {
  const components = [...nodes, { node_id: "browser", label: "Web Browser" },
    { node_id: "aks", label: "Azure Kubernetes Service" }, { node_id: "monitor", label: "Azure Monitor" }];
  const edges = [["browser", "gateway"], ["gateway", "front"], ["gateway", "api"], ["api", "db"],
    ["gateway", "aks"], ["aks", "audit"], ["audit", "monitor"]].map(([source, target]) => ({ source, target }));
  assert.deepEqual(applicationRoute(components, edges), ["browser", "gateway", "api", "db"]);
  assert.deepEqual(applicationRoute(components, edges.filter((edge) => edge.source !== "gateway")), []);
  assert.deepEqual(applicationRoute(components, edges.filter((edge) => edge.target !== "db")), []);
});

test("production traffic cannot follow the local shortcut to the API", () => {
  const components = [...nodes, { node_id: "browser", label: "Staff browser" },
    { node_id: "network", label: "Azure Virtual Network" },
    { node_id: "prod", label: "Azure Database for PostgreSQL" },
    { node_id: "local", label: "SQLite (local acceptance)" }];
  const edges = [["browser", "front", "Load locally"], ["browser", "gateway"], ["gateway", "network"],
    ["network", "front"], ["network", "api"], ["front", "api"], ["api", "prod"], ["api", "local"]]
    .map(([source, target, label]) => ({ source, target, label }));
  assert.deepEqual(architectureRoute(components, edges).path, ["browser", "gateway", "network", "front", "api", "prod"]);
  assert.deepEqual(architectureRoute(components, edges.filter(({ target }) => target !== "prod")).path,
    ["browser", "front", "api", "local"]);
});

test("old workflow labels lose repeated role prefixes only when still distinct", () => {
  const labels = workflowLabels([
    { node_id: "a", label: "Deterministic Rule: Review" },
    { node_id: "b", label: "Human Decision: Review" },
    { node_id: "c", label: "External Trigger: Start timer" },
  ]);
  assert.deepEqual([...labels.values()], ["Deterministic Rule: Review", "Human Decision: Review", "Start timer"]);
});
