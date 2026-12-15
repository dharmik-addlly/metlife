const frontend = /\b(frontend|browser|web ui|web (?:client|interface)|client ui)\b/i;
const backend = /\b(backend|fastapi|application api|rest api|application service)\b/i;
const gateway = /\b(gateway|ingress|load balancer|waf|api management|apim)\b/i;
const notification = /\bnotifications?\b/i;
const keyVault = /\bkey vault\b/i;
const registry = /\b(?:azure )?container registry\b|\bACR\b/i;
const hosting = /\b(?:AKS|Azure Kubernetes Service|Azure Container Apps|(?:Azure )?App Service)\b/i;

function role(node) {
  if (gateway.test(node.label)) return "gateway";
  if (!/^Azure\b/i.test(node.label)) {
    if (frontend.test(node.label) || /\bReact\b/i.test(node.technology)) return "frontend";
    if (backend.test(node.label + " " + node.technology)) return "backend";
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

// Keep the diagram readable. Every saved connection remains in node details.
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

function serviceName(value) {
  const name = value.replace(/\s*\((?:AKS|ACR)\)\s*$/i, "").trim().toLowerCase();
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
  return service.component_ids.every((peer) => peer === id || edges.some(({ source, target }) => (
    (source === id && target === peer) || (source === peer && target === id)
  )));
}

export function azureNetworkService(row) {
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
    hasAzureDeployment: azureServices.some((service) => service.layer === "azure"),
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

export function runtimeAiStack(view) {
  if (view?.kind !== "ai" || view.not_applicable || /^ai not required$/i.test(view.title?.trim())) return null;
  const models = /\b(?:METIQ|LLM|model inference|language model|model-assisted)\b/i;
  const modelStep = view.nodes?.some((node) => models.test(`${node.label} ${node.technology}`));
  if (!view.runtime_model && !modelStep) return null;
  const metiq = view.nodes?.some((node) => /\bMETIQ\b/i.test(`${node.label} ${node.technology}`));
  const langsmith = view.nodes?.some((node) => /\bLangSmith\b/i.test(`${node.label} ${node.technology}`));
  return {
    platform: metiq ? "METIQ" : null,
    model: view.runtime_model?.trim() || "Pending selection",
    ...(langsmith && { observability: "LangSmith" }),
  };
}
