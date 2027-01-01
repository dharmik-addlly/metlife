const frontend = /\b(frontend|web ui|web (?:client|interface)|client ui)\b/i;
const backend = /\b(backend|fastapi|application api|rest api|application service)\b/i;
const gateway = /\b(gateway|ingress|load balancer|waf|api management|apim)\b/i;
const notification = /\bnotifications?\b/i;
const keyVault = /\bkey vault\b/i;
const registry = /\b(?:azure )?container registry\b|\bACR\b/i;
const hosting = /\b(?:AKS|Azure Kubernetes Service|Azure Container Apps|(?:Azure )?App Service)\b/i;

function role(node) {
  if (gateway.test(node.label)) return "gateway";
  if (!/^Azure\b/i.test(node.label)) {
    if (frontend.test(node.label)) return "frontend";
    if (backend.test(node.label)) return "backend";
  }
  if (/\b(database|relational)\b/i.test(node.label)) return "database";
  return "other";
}

export function infrastructureLabel(node, profileId) {
  const name = node.label;
  switch (role(node)) {
    case "frontend": return profileId === "react-fastapi" ? "React frontend" : "Web frontend";
    case "backend": return profileId === "react-fastapi" ? "FastAPI backend" : "Application API";
    case "gateway": return /\b(?:API|APIM)\b/i.test(name) ? "API gateway" : "Web traffic entry";
    case "database": return /\bprimary\b/i.test(name) ? "Application database" : name;
    default:
      if (keyVault.test(name) && /\bAzure\b/i.test(`${name} ${node.technology}`)) return "Azure Key Vault";
      if (/\bnotification engine\b/i.test(name)) return "In-app notifications";
      if (/\baudit log store\b/i.test(name)) return "Activity and audit logs";
      return name;
  }
}

// Older versions replaced distinct component roles with identical stack names.
// Prefer the saved role, using readable identifiers only to resolve collisions.
export function infrastructureLabels(nodes, profileId) {
  const labels = nodes.map((node) => infrastructureLabel(node, profileId));
  const byLabel = Map.groupBy(nodes, (_, i) => labels[i]);
  return new Map(nodes.map((node, i) => {
    const peers = byLabel.get(labels[i]);
    if (peers.length === 1) return [node.node_id, labels[i]];
    if (peers.filter((peer) => peer.label === node.label).length === 1) return [node.node_id, node.label];
    const words = node.node_id.replace(/^(?:infrastructure|infra)[-_]/i, "").replace(/[-_]/g, " ");
    // Keep the framework on the application itself when old drafts also
    // assigned its label to browsers, API clients and background workers.
    if (profileId === "react-fastapi" && /^(frontend|web ui|backend|api)$/i.test(words)) {
      return [node.node_id, labels[i]];
    }
    const readable = /[a-z]{2}/i.test(words) && !/^[a-f0-9 ]{30,}$/i.test(words);
    const role = readable ? (words[0].toUpperCase() + words.slice(1)).replace(/\bapi\b/i, "API")
      : labels[i] + " " + (peers.indexOf(node) + 1);
    return [node.node_id, role];
  }));
}

// Keep the small diagram readable. The overview uses the original connections.
export function primaryInfrastructureConnections(nodes, edges) {
  const rank = { gateway: 0, frontend: 1, backend: 2, database: 3, other: 4 };
  const roles = new Map(nodes.map((node) => [node.node_id, rank[role(node)]]));
  const notificationIds = new Set(nodes.filter((node) => notification.test(node.label)).map((node) => node.node_id));
  const notificationFeed = (edge) => notificationIds.has(edge.source) && roles.get(edge.target) === rank.frontend;
  const root = new Map(nodes.map((node) => [node.node_id, node.node_id]));
  const representative = (id) => {
    while (root.get(id) !== id) id = root.get(id);
    return id;
  };
  const priority = (edge) => {
    const from = roles.get(edge.source);
    const to = roles.get(edge.target);
    return from < to ? to - from : 10 + Math.abs(to - from);
  };
  const visibleEdges = edges.filter((edge) => roles.has(edge.source) && roles.has(edge.target));
  const main = visibleEdges.filter((edge) => !notificationFeed(edge))
    .sort((left, right) => priority(left) - priority(right))
    .filter((edge) => {
      const source = representative(edge.source);
      const target = representative(edge.target);
      if (source === target) return false;
      root.set(target, source);
      return true;
    });
  // Keep the delivery loop without using it to calculate the main flow's layout.
  const hasIncomingPath = new Set(main.map((edge) => edge.target));
  const feeds = visibleEdges.filter(notificationFeed);
  return main.concat(feeds.map((edge) => hasIncomingPath.has(edge.source)
    ? { ...edge, feedback: true, displayLabel: "In-app notification feed" }
    : edge));
}

export function infrastructureStack(value) {
  if (value.build_profile_id) return value.technology_stack ?? [];
  return [...(value.configured_application_stack ?? []), ...(value.technology_stack ?? []).filter(isDeployment)];
}

const isDeployment = ({ layer }) => layer === "deployment" || layer === "azure";

export function hasLocalPilot(value) {
  // A local acceptance database alone does not establish a local deployment.
  const quote = value.deployment_override?.quote ?? "";
  const infrastructure = value.views?.find((view) => view.kind === "infrastructure");
  return /\blocal(?:ly)?\b/i.test(quote) && /\bpilot\b/i.test(quote)
    && !value.technology_stack?.some((item) => item.layer === "azure")
    && !infrastructure?.nodes.some((node) => /\bAzure\b/i.test(node.label + " " + node.technology));
}

// A pilot has no saved Azure bindings. Keep the proposal in the diagram only
// and draw a dashed mapping when the corresponding local component is clear.
export function pilotAzureServices(nodes) {
  const unique = (match) => {
    const candidates = nodes.filter(match);
    return candidates.length === 1 ? candidates[0].node_id : undefined;
  };
  const api = unique((node) => role(node) === "backend");
  const web = unique((node) => role(node) === "frontend");
  const store = unique((node) => routeRole(node) === "database");
  const logs = unique((node) => /\b(?:logs?|observability)\b/i.test(node.label));
  return [
    ["Azure Kubernetes Service (AKS)", "Host the application containers", [web, api]],
    ["Azure Container Registry (ACR)", "Store container images", [web]],
    ["Azure Virtual Network", "Isolate application and database traffic", [api, store]],
    ["Azure Database for PostgreSQL", "Store application records", [store]],
    ["Azure Key Vault", "Manage application secrets", [api]],
    ["Azure Monitor", "Track health, logs and alerts", [logs]],
  ].map(([name, purpose, ids]) => ({
    layer: "azure", name, purpose, component_ids: ids.filter(Boolean), afterPilot: true,
  }));
}

const local = /\blocal(?:ly)?\b/i;
const production = /\b(?:production|azure|deployment)\b/i;

function routeRole(node) {
  if (/\bbrowser\b/i.test(node.label)) return "browser";
  if (/\b(?:virtual network|vnet)\b/i.test(node.label)) return "network";
  if (/\b(?:sqlite|postgresql)\b/i.test(node.label)) return "database";
  return role(node);
}

// Walk only recorded, directed request edges. Never join a local shortcut to
// a production store just because both environments share an API.
export function applicationRoute(nodes, edges, environment) {
  const roles = new Map(nodes.map((node) => [node.node_id, routeRole(node)]));
  const labels = new Map(nodes.map((node) => [node.node_id, node.label]));
  const allowed = edges.filter((edge) => {
    const details = [edge.label, edge.protocol, labels.get(edge.source), labels.get(edge.target)].join(" ");
    if (environment === "production") return !local.test(details);
    if (environment === "local") return !production.test(details) && !["gateway", "network"].includes(roles.get(edge.source));
    return true;
  });
  const incoming = Map.groupBy(allowed, (edge) => edge.target);
  const routes = [];
  for (const { source, target } of allowed) {
    if (roles.get(source) !== "backend" || roles.get(target) !== "database") continue;
    if (environment === "local" && !local.test(labels.get(target))) continue;
    if (environment === "production" && !production.test(labels.get(target))) continue;
    const path = [source, target];
    for (const kind of ["frontend", "network", "gateway", "browser"]) {
      const edge = incoming.get(path[0])?.find((item) => roles.get(item.source) === kind);
      if (edge) path.unshift(edge.source);
    }
    if (path.length >= 3) routes.push(path);
  }
  return routes.sort((a, b) => b.length - a.length)[0] ?? [];
}

export function architectureRoute(nodes, edges) {
  const stores = nodes.filter((node) => routeRole(node) === "database");
  const mixed = stores.some((node) => local.test(node.label)) && stores.some((node) => production.test(node.label));
  if (!mixed) return { path: applicationRoute(nodes, edges), mixed };
  const deployed = applicationRoute(nodes, edges, "production");
  return { path: deployed.length ? deployed : applicationRoute(nodes, edges, "local"), mixed };
}

export function workflowLabels(nodes) {
  const short = nodes.map(({ label }) => label.replace(/^(?:deterministic rule|human decision|external trigger|terminal result|saved state):\s+(?=\S)/i, ""));
  const counts = Map.groupBy(short, (label) => label.toLowerCase());
  return new Map(nodes.map((node, index) => [node.node_id,
    counts.get(short[index].toLowerCase()).length === 1 ? short[index] : node.label]));
}

function serviceName(value) {
  const name = value.replace(/\s*\((?:AKS|ACR)\)\s*$/i, "").trim().toLowerCase();
  if (/^(?:kubernetes )?https ingress$/.test(name)) return "https ingress";
  if (name === "aks") return "azure kubernetes service";
  if (name === "acr") return "azure container registry";
  return name.replace(/^(azure database for postgresql) flexible server$/, "$1");
}

function alreadyMapped(service, nodes, edges) {
  if (!service.component_ids.length) return false;
  const name = serviceName(service.name);
  const matches = [...nodes.values()].filter((node) => (
    [node.label, ...(node.technology ?? "").split(",")].some((label) => serviceName(label) === name)
  ));
  const referenced = matches.filter((node) => service.component_ids.includes(node.node_id));
  const explicit = referenced.length ? referenced : matches;
  if (explicit.length !== 1) return false;
  const id = explicit[0].node_id;
  // A binding to the AI view does not need a second infrastructure card.
  return service.component_ids.every((peer) => !nodes.has(peer) || peer === id || edges.some(({ source, target }) => (
    (source === id && target === peer) || (source === peer && target === id)
  )));
}

function azureNetworkService(row) {
  return /\b(?:api management|APIM|gateway|ingress|virtual network|VNet|private DNS|private (?:link|endpoint)|firewall|load balancer|front door|DDoS)\b/i.test(row.name);
}

export function infrastructureTopology(value, view) {
  const candidates = new Map(view.nodes.map((node) => [node.node_id, node]));
  const deploymentNodes = new Map();
  const azureServices = infrastructureStack(value).filter(isDeployment);
  const edges = view.edges ?? [];
  for (const row of azureServices) {
    if (!keyVault.test(row.name)) continue;
    for (const id of row.component_ids) {
      const node = candidates.get(id);
      if (node?.status === "proposed" && keyVault.test(node.label)) deploymentNodes.set(id, row.name);
    }
  }

  const applicationNodes = view.nodes.filter((node) => !deploymentNodes.has(node.node_id));
  const visibleIds = new Set(applicationNodes.map((node) => node.node_id));
  const peers = new Map([...deploymentNodes.keys()].map((id) => [id, new Set()]));
  for (const { source, target } of edges) {
    if (visibleIds.has(source)) peers.get(target)?.add(source);
    if (visibleIds.has(target)) peers.get(source)?.add(target);
  }
  return {
    applicationNodes,
    deploymentNodes,
    azureServices: azureServices.filter((service) => (
      service.component_ids.some((id) => deploymentNodes.get(id) === service.name) || !alreadyMapped(service, candidates, edges)
    )).map((service) => ({
      ...service,
      component_ids: [...new Set(service.component_ids.flatMap((id) => (
        deploymentNodes.get(id) === service.name ? [...peers.get(id)] : visibleIds.has(id) ? [id] : []
      )))],
    })),
  };
}

export function azureDeploymentGroups(services, nodes) {
  const groups = [
    { key: "network", label: "Networking and API access", services: [] },
    { key: "hosting", label: "Hosting and delivery", services: [] },
    { key: "operations", label: "Data and operations", services: [] },
  ];
  for (const service of services) {
    if (!isDeployment(service)) continue;
    const componentIds = [...new Set(service.component_ids)].filter((id) => nodes.has(id));
    const category = azureNetworkService(service) ? 0 : hosting.test(service.name) || registry.test(service.name) ? 1 : 2;
    groups[category].services.push({ service, componentIds });
  }
  return groups.filter((group) => group.services.length);
}

// A selected runtime library runs inside its consumer. It is not a second service.
export function runtimeBindings(value) {
  const stack = infrastructureStack(value);
  const graph = new Set(stack.find((item) => /^langgraph$/i.test(item.name))?.component_ids);
  const gateway = new Set(stack.find((item) => /^metiq\b/i.test(item.name))?.component_ids);
  return { graph, gateway };
}

export function aiNodeStatus(node, { graph, gateway }) {
  if (node.status !== "proposed" || /\bLangSmith\b/i.test(node.label)) return node.status;
  // Older drafts applied the integration's provisioning status to the agent itself.
  // Show selected roles neutrally without changing the saved approval record.
  const engine = graph.has(node.node_id) && /\bLangGraph\b/i.test(node.technology);
  const adapter = gateway.has(node.node_id) && /\bMETIQ\b/i.test(node.label);
  const agent = gateway.size && /\bbounded inference\b.*\bMETIQ\b/i.test(node.technology);
  return engine || adapter || agent ? undefined : node.status;
}

export function runtimeAiStack(view, stack = []) {
  if (view?.kind !== "ai" || view.not_applicable || /^ai not required$/i.test(view.title?.trim())) return null;
  const models = /\b(?:METIQ|LLM|(?:model|bounded) inference|language model|model-assisted)\b/i;
  const modelStep = view.nodes?.some((node) => models.test(`${node.label} ${node.technology}`));
  if (!view.runtime_model && !modelStep) return null;
  const metiq = view.nodes?.some((node) => /\bMETIQ\b/i.test(`${node.label} ${node.technology}`));
  const langsmith = view.nodes?.some((node) => /\bLangSmith\b/i.test(`${node.label} ${node.technology}`));
  const orchestrated = view.nodes?.some((node) => /\bLangGraph\b/i.test(node.label + " " + node.technology));
  const langchain = view.nodes?.some((node) => /\bLangChain\b/i.test(`${node.label} ${node.technology}`))
    || stack.some((item) => /^langchain(?:-[\w-]+)?$/i.test(item.name)
      && view.nodes?.some((node) => item.component_ids?.includes(node.node_id)));
  return {
    ...(orchestrated && { orchestration: "LangGraph" }),
    ...(langchain && { integration: "LangChain" }),
    platform: metiq ? "METIQ" : null,
    model: view.runtime_model?.trim() || "Pending selection",
    ...(langsmith && { observability: "LangSmith" }),
  };
}
