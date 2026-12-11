const frontend = /\b(frontend|browser|web ui|web (?:client|interface)|client ui)\b/i;
const backend = /\b(backend|fastapi|application api|rest api|application service)\b/i;
const gateway = /\b(gateway|ingress|load balancer|waf|api management|apim)\b/i;
const notification = /\bnotifications?\b/i;
const keyVault = /\bkey vault\b/i;
const registry = /\b(?:azure )?container registry\b|\bACR\b/i;
const hosting = /\b(?:AKS|Azure Kubernetes Service|Azure Container Apps|(?:Azure )?App Service)\b/i;

function role(node) {
  if (gateway.test(node.label)) return "gateway";
  if (frontend.test(node.label) || /\bReact\b/i.test(node.technology)) return "frontend";
  if (backend.test(node.label + " " + node.technology)) return "backend";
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
      if (keyVault.test(name)) return "Azure Key Vault";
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
  const nodes = value.views?.find((view) => view.kind === "infrastructure")?.nodes ?? [];
  const web = nodes.filter((node) => role(node) === "frontend");
  const api = nodes.filter((node) => role(node) === "backend");
  const appIds = [...web, ...api].map((node) => node.node_id);
  const rows = [...(value.configured_application_stack ?? [])];
  const add = (layer, name, purpose, component_ids = []) => rows.push({ layer, name, purpose, component_ids });

  const savedAzure = (value.technology_stack ?? []).filter((item) => item.layer === "azure");
  const explicitlyApprovedHost = nodes.find((node) => node.status === "approved" &&
    hosting.test(node.label + " " + node.technology));
  const approvedHost = explicitlyApprovedHost
    ? (explicitlyApprovedHost.label + " " + explicitlyApprovedHost.technology).match(hosting)?.[0]
    : null;
  if (appIds.length) {
    add("azure", approvedHost ?? "Azure Kubernetes Service (AKS)",
      "Runs the application containers in MetLife’s production environment.", appIds);
    add("azure", "Azure Container Registry", "Stores images used for deployment.", appIds);
  }

  for (const row of savedAzure) {
    if (appIds.length && (hosting.test(row.name) || registry.test(row.name))) continue;
    if (/Application Insights|Azure Monitor/i.test(row.name) && appIds.length) {
      add("azure", row.name, "Monitors application health, performance and errors.", appIds);
    } else if (/\bKey Vault\b/i.test(row.name)) {
      rows.push({ ...row, purpose: "Stores application secrets and certificates." });
    } else {
      rows.push(row);
    }
  }

  if (!savedAzure.length && appIds.length) {
    add("azure", "Azure Key Vault", "Stores application secrets and certificates.", api.map((node) => node.node_id));
    add("azure", "Azure Monitor and Application Insights", "Monitors application health, performance and errors.", appIds);
  }
  return rows;
}

export function azureNetworkService(row) {
  return /\b(?:api management|APIM|gateway|ingress|virtual network|VNet|private DNS|private (?:link|endpoint)|firewall|load balancer|front door|DDoS)\b/i.test(row.name);
}

export function azureStackPurpose(row) {
  return /\b(?:API Management|APIM)\b/i.test(row.name)
    ? "Routes API requests and applies access controls and rate limits."
    : row.purpose;
}

export function infrastructureTopology(value, view) {
  const candidates = new Map(view.nodes.map((node) => [node.node_id, node]));
  const deploymentNodes = new Map();
  const azureServices = infrastructureStack(value).filter((row) => row.layer === "azure");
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
  for (const { source, target } of view.edges ?? []) {
    if (visibleIds.has(source)) peers.get(target)?.add(source);
    if (visibleIds.has(target)) peers.get(source)?.add(target);
  }
  return {
    applicationNodes,
    deploymentNodes,
    azureServices: azureServices.map((service) => ({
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
    if (service.layer !== "azure") continue;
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
  return { platform: "METIQ", model: view.runtime_model?.trim() || "To be selected in METIQ" };
}
