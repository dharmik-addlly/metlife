import assert from "node:assert/strict";
import test from "node:test";
import { azureDeploymentGroups, infrastructureLabel, infrastructureStack, infrastructureTopology, primaryInfrastructureConnections } from "../src/Components/System/Lifecycle/infrastructureStack.js";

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

test("legacy suggestions don't appear as dependencies and Azure monitoring is mapped to workloads", () => {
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
  assert.ok(rows.some((item) => item.name === "Azure Kubernetes Service (AKS)"));
  assert.ok(rows.some((item) => item.name === "Azure Container Registry"));
  assert.ok(rows.some((item) => item.name === "Azure SQL Database"));
  assert.ok(!rows.some((item) => /Prisma|App Service/.test(item.name)));
  assert.deepEqual(rows.find((item) => /Monitor/.test(item.name)).component_ids, ["front", "api"]);
  assert.doesNotMatch(rows.find((item) => /Key Vault/.test(item.name)).purpose, /JWT/);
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
    row("React", ["front"], "frontend"),
  ], new Map(nodes.map((item) => [item.node_id, item])));
  assert.deepEqual(groups.map(({ key, services }) => [key, services.map(({ service, componentIds }) => [service.name, componentIds])]), [
    ["network", [["Azure API Management", ["gateway"]]]],
    ["hosting", [["Azure Kubernetes Service (AKS)", ["front", "api"]]]],
    ["operations", [["Azure Key Vault", []]]],
  ]);
});
