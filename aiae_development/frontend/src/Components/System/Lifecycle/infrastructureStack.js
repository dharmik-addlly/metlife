// Older architecture versions have component descriptions but no structured inventory.
// Keep suggested hosting and libraries distinguishable from the saved design.
export function infrastructureStack(value) {
  if (value.technology_stack?.length) return value.technology_stack;
  const infrastructure = value.views.find((view) => view.kind === "infrastructure");
  if (!infrastructure?.nodes?.length) return [];
  const nodes = infrastructure.nodes;
  const matching = (pattern) => nodes.filter((node) => pattern.test(node.label + " " + node.technology));
  const web = matching(/web|browser|frontend|client ui|react/i);
  const api = matching(/\bapi\b|backend|fastapi|application service/i);
  const relational = matching(/relational|postgres|sqlite|sql server|azure sql/i);
  const sqlServer = relational.filter((node) => /sql server|azure sql/i.test(node.label + " " + node.technology));
  const scheduler = matching(/scheduler|scheduled job|timer trigger/i);
  const app = [...new Set([...web, ...api])];
  const rows = [];
  function add(layer, name, purpose, components) {
    if (components.length) rows.push({ layer, name, purpose, component_ids: components.map((n) => n.node_id) });
  }
  add("azure", "Application Gateway with WAF", "Filter inbound HTTPS requests before they reach the application.", app);
  add("azure", "App Service", "Host the web application and API with health checks and deployment slots.", app);
  const databasePurpose = "Store application records privately, with backups and point-in-time recovery. Confirm zone redundancy and test restores before release.";
  add("azure", "Azure SQL Database", databasePurpose, sqlServer);
  add("azure", "Azure Database for PostgreSQL Flexible Server", databasePurpose, relational.filter((node) => !sqlServer.includes(node)));
  add("azure", "Azure Functions", "Run scheduled jobs with a timer trigger.", scheduler);
  add("azure", "Microsoft Entra ID and managed identities", "Control access for people and service identities.", app);
  add("azure", "Virtual Network and Private DNS", "Route service traffic privately and resolve private endpoint names.", [...new Set([...app, ...scheduler, ...relational])]);
  add("azure", "Key Vault", "Restrict access to application secrets and certificates.", app);
  add("azure", "Azure Monitor and Application Insights", "Collect request traces, errors and alerts for operations.", app);
  const ai = value.views.find((view) => view.kind === "ai");
  if (ai && !ai.not_applicable && !/AI not required/i.test(ai.title)) {
    const models = ai.nodes.filter((node) => /\b(llm|inference|metiq|language model)\b/i.test(node.label + " " + node.technology));
    add("azure", "METIQ", "Provide model access through MetLife’s approved integration.", models);
  }
  const libraries = [
    ["frontend", "React", /\bReact\b/i, "Render interactive application screens."],
    ["frontend", "Vue", /\bVue(?:\.js)?\b/i, "Render interactive application screens."],
    ["frontend", "Angular", /\bAngular\b/i, "Implement browser views and navigation."],
    ["backend", "FastAPI", /\bFastAPI\b/i, "Expose application operations through HTTP endpoints."],
    ["backend", "Pydantic", /\bPydantic\b/i, "Validate request and response data."],
    ["backend", "SQLAlchemy", /\bSQLAlchemy\b/i, "Map application records to relational tables."],
    ["backend", "LangGraph", /\bLangGraph\b/i, "Coordinate workflow transitions."],
  ];
  for (const [layer, name, pattern, purpose] of libraries) {
    const components = value.views.flatMap((view) => view.nodes).filter((node) => pattern.test(node.technology));
    add(layer, name, purpose, components);
  }
  return rows;
}
