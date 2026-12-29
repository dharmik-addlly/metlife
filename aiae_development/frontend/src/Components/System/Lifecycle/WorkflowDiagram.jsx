import { memo, useCallback, useEffect, useId, useRef, useState } from "react";
import {
  ArrowPathIcon, ArrowsPointingOutIcon, BoltIcon, ChatBubbleLeftRightIcon, CircleStackIcon, CloudIcon, CubeIcon,
  CodeBracketIcon, ComputerDesktopIcon, CpuChipIcon, EnvelopeIcon,
  GlobeAltIcon, KeyIcon, QueueListIcon, ServerStackIcon, ShieldCheckIcon, SignalIcon, UserGroupIcon,
} from "@heroicons/react/24/outline";
import {
  Background, BaseEdge, ControlButton, Controls, getViewportForBounds, MarkerType,
  Position, ReactFlow, useNodesInitialized, useReactFlow, useStore,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { titleizeKey } from "../../../features/systems/systemMappers";
import { aiNodeStatus, architectureRoute, workflowLabels, azureDeploymentGroups, infrastructureLabels, infrastructureTopology, primaryInfrastructureConnections, runtimeAiStack, runtimeBindings } from "./infrastructureStack";
import ArchitectureMap, { ArchitectureCard } from "./ArchitectureMap";
import DiagramWorkspace from "../../../util/DiagramWorkspace";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import EmptyState from "../../../util/EmptyState";
import InfoButton from "../../../util/InfoButton";
import NumberedTable from "../../../util/NumberedTable";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import { filterMappingRows, mappingRows, mappingSourceOptions } from "./mappingPresentation";

function BypassEdge({ id, sourceX, sourceY, targetX, targetY, data, markerEnd, style }) {
  const path = data.vertical
    ? `M ${sourceX} ${sourceY} V ${sourceY + 14} H ${data.lane} V ${targetY - 14} H ${targetX} V ${targetY}`
    : `M ${sourceX} ${sourceY} H ${sourceX + 14} V ${data.lane} H ${targetX - 14} V ${targetY} H ${targetX}`;
  return <BaseEdge id={id} markerEnd={markerEnd} style={style} path={path}
    label={!data.vertical ? data.label : undefined} labelX={(sourceX + targetX) / 2} labelY={data.lane - 10}
    labelStyle={{ fill: "var(--text-2)", fontSize: 12 }} labelBgStyle={{ fill: "var(--bg-surface)" }} />;
}

function DeploymentEdge({ id, sourceX, sourceY, targetX, targetY, data, style }) {
  const turn = sourceY + 12;
  const exit = data.detour ? `V ${turn} H ${data.detour}` : "";
  const approach = data.targetGutter
    ? `H ${data.targetGutter} V ${targetY - 14} H ${targetX}`
    : `H ${targetX}`;
  const path = `M ${sourceX} ${sourceY} ${exit} V ${data.lane} ${approach} V ${targetY}`;
  return <BaseEdge id={id} path={path} style={style} />;
}

const edgeTypes = { bypass: BypassEdge, deployment: DeploymentEdge };
const nodeTypes = { architecture: ArchitectureCard };

function layoutGraph(nodes, connections, vertical, rowSpacing = 98) {
  const outgoing = new Map(nodes.map((node) => [node.id, new Set()]));
  const incoming = new Map(nodes.map((node) => [node.id, 0]));
  const feedback = [];
  for (const connection of connections) {
    const { source, target } = connection;
    if (connection.feedback) {
      feedback.push(connection);
      continue;
    }
    if (!outgoing.has(source) || !incoming.has(target) || outgoing.get(source).has(target)) continue;
    outgoing.get(source).add(target);
    incoming.set(target, incoming.get(target) + 1);
  }

  const depth = new Map(nodes.map((node) => [node.id, 0]));
  const ready = new Set(nodes.filter((node) => incoming.get(node.id) === 0).map((node) => node.id));
  for (const id of ready) {
    for (const target of outgoing.get(id)) {
      depth.set(target, Math.max(depth.get(target), depth.get(id) + 1));
      incoming.set(target, incoming.get(target) - 1);
      if (incoming.get(target) === 0) ready.add(target);
    }
  }

  // A cycle cannot be ordered by its predecessors. Keep its saved order and
  // route any returning arrows below or above the component cards.
  let cycling = 0;
  const layers = new Map();
  for (const node of nodes) {
    if (!ready.has(node.id)) depth.set(node.id, Math.max(depth.get(node.id), Math.floor(cycling++ / 3)));
    const level = depth.get(node.id);
    if (!layers.has(level)) layers.set(level, []);
    layers.get(level).push(node);
  }
  const items = [...layers].flatMap(([level, row]) => row.map((node, index) => ({
    ...node,
    position: vertical
      ? { x: (index - (row.length - 1) / 2) * 234, y: level * 114 }
      : { x: level * 250, y: (index - (row.length - 1) / 2) * rowSpacing },
  })));
  let lane = Math.min(0, ...items.map((item) => vertical ? item.position.x : item.position.y)) - 22;
  const links = [
    ...[...outgoing].flatMap(([source, targets]) => [...targets].map((target) => ({ source, target }))),
    ...feedback,
  ].map(({ source, target, feedback, displayLabel }) => {
    const bypass = feedback || depth.get(target) !== depth.get(source) + 1;
    if (bypass) lane -= 12;
    return { source, target, type: bypass ? "bypass" : "smoothstep",
      data: bypass ? { lane, vertical, label: displayLabel } : undefined,
      ariaLabel: displayLabel,
      style: { stroke: "var(--ai-600)", strokeWidth: 1.5, ...(bypass && !feedback && { strokeDasharray: "5 4" }) } };
  });
  return { items, links };
}

const nodeWidth = 208;
const maxNodeHeight = 110;

function azureIcon(name, key) {
  if (key === "network") return GlobeAltIcon;
  if (/database|storage/i.test(name)) return CircleStackIcon;
  if (/key vault|identity/i.test(name)) return KeyIcon;
  if (/monitor|insights/i.test(name)) return SignalIcon;
  if (/registry/i.test(name)) return CubeIcon;
  return CloudIcon;
}

function azureDisplayName(name) {
  if (/Azure Kubernetes Service|^AKS$/i.test(name)) return "Azure Kubernetes (AKS)";
  if (/Container Registry/i.test(name)) return "Container Registry";
  if (/Azure Database for PostgreSQL/i.test(name)) return "Azure PostgreSQL";
  if (/Application Insights/i.test(name)) return "Application Insights";
  if (/Azure API Management/i.test(name)) return "API Management";
  return name;
}

function withDeployment(diagram, groups, vertical, canvasWidth) {
  const clouds = groups.flatMap((group) => group.services.map((item) => ({ ...item, group })))
    .map((item, index) => ({ ...item, id: `azure:${index}` }));
  if (!clouds.length) return diagram;
  const app = new Map(diagram.items.map((node) => [node.id, node]));
  const columnSpacing = nodeWidth + 30;
  const locations = diagram.items.map(({ position }) => position);
  const centerX = (Math.min(0, ...locations.map(({ x }) => x)) + Math.max(0, ...locations.map(({ x }) => x))) / 2;
  const bottom = Math.max(0, ...locations.map(({ y }) => y)) + maxNodeHeight;
  // Keep mapped services near their consumers. Order unmatched services after them.
  const anchor = ({ componentIds }) => componentIds.length
    ? componentIds.reduce((sum, id) => sum + app.get(id).position.x, 0) / componentIds.length
    : Infinity;
  const layoutOrder = clouds.toSorted((left, right) => anchor(left) - anchor(right));
  const columns = Math.min(clouds.length, vertical ? 2 : Math.max(3, Math.floor(canvasWidth / 170)));
  const deploymentItems = new Map();
  const links = [];
  const connected = new Set();
  layoutOrder.forEach(({ id, service, componentIds, group }, index) => {
    const row = Math.floor(index / columns);
    const rowCount = Math.min(columns, clouds.length - row * columns);
    const position = { x: centerX + (index % columns - (rowCount - 1) / 2) * columnSpacing, y: bottom + 102 + row * 140 };
    deploymentItems.set(id, { id, label: service.name, displayName: azureDisplayName(service.name),
      kind: group.key === "network" ? "Networking" : group.label, icon: azureIcon(service.name, group.key),
      tone: "bg-warning-50 text-warning-700", status: "proposed", position, service, componentIds });
    componentIds.forEach((source, linkIndex) => {
      connected.add(source);
      const sourcePosition = app.get(source).position;
      const blocksExit = locations.some(({ x, y }) => Math.abs(x - sourcePosition.x) < nodeWidth / 2 && y > sourcePosition.y);
      const targetGutter = row ? position.x + nodeWidth + 14 : undefined;
      links.push({
        source, target: id, sourceHandle: "deployment", targetHandle: "deployment", type: "deployment",
        ariaLabel: `Proposed mapping from ${app.get(source).label} to ${service.name}`,
        data: { lane: bottom + 20 + (index + linkIndex * 2) % 8 * 8,
          detour: blocksExit ? sourcePosition.x + nodeWidth + 14 : undefined, targetGutter },
        style: { stroke: "var(--warning-600)", strokeWidth: 1.5, strokeDasharray: "5 4" },
      });
    });
  });
  return {
    items: [...diagram.items.map((node) => ({ ...node, hasDeployment: connected.has(node.id) })),
      ...clouds.map(({ id }) => deploymentItems.get(id))],
    links: [...diagram.links, ...links],
  };
}

function FitDiagram({ vertical }) {
  const { fitView } = useReactFlow();
  const ready = useNodesInitialized();
  const width = useStore((state) => state.width);
  useEffect(() => {
    if (!ready || !width) return;
    const frame = requestAnimationFrame(() => fitView({ padding: 0.18, maxZoom: 1 }));
    return () => cancelAnimationFrame(frame);
  }, [fitView, ready, vertical, width]);
  return null;
}

function DiagramControls({ bounds: { x, y, width: mapWidth, height: mapHeight }, onReset }) {
  const { setViewport } = useReactFlow();
  const width = useStore((state) => state.width);
  const height = useStore((state) => state.height);
  const viewportReady = useStore((state) => Boolean(state.panZoom));
  const fit = useCallback(() => {
    if (viewportReady && width && height) {
      void setViewport(getViewportForBounds({ x, y, width: mapWidth, height: mapHeight }, width, height, 0.15, 1, 0.1));
    }
  }, [height, mapHeight, mapWidth, setViewport, viewportReady, width, x, y]);
  useEffect(() => {
    const frame = requestAnimationFrame(fit);
    return () => cancelAnimationFrame(frame);
  }, [fit]);
  return <Controls showInteractive={false} showFitView={false}>
    <ControlButton aria-label="Fit view" title="Fit view" onClick={() => { onReset?.(); fit(); }}>
      <ArrowsPointingOutIcon aria-hidden="true" />
    </ControlButton>
  </Controls>;
}

function Diagram({ items, links, label, onReset, vertical = false, compactCanvas = false }) {
  const canvas = useRef(null);
  if (!items.length) return <p className="card p-5 text-sm text-ink-2">No connections are defined for this view.</p>;
  const ids = new Set(items.map((item) => item.id));
  const lanes = links.filter((link) => link.type === "bypass").map(({ data }) => data.lane);
  const hasDeployment = items.some((node) => node.service);
  const bounds = lanes.length || hasDeployment ? (() => {
    const xs = items.map(({ position }) => position.x);
    const ys = items.map(({ position }) => position.y);
    const lane = Math.min(...lanes);
    const x = Math.min(...xs, vertical ? lane - 8 : Infinity) - 24;
    const y = Math.min(...ys, !vertical ? lane - 24 : Infinity) - (vertical ? 24 : 0);
    return {
      x, y,
      width: Math.max(...xs) + nodeWidth - x + 24,
      height: Math.max(...ys) + maxNodeHeight - y + (vertical ? 24 : 0),
    };
  })() : null;
  const content = ({ icon: Icon, kind, label, displayName, status, tone, service }) => (
    <span className="flex items-center gap-2.5">
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}>
        <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden="true" />
      </span>
      <span className="min-w-0">
        {kind && <span className="block text-[11px] font-semibold leading-4 text-ink-3">{kind}</span>}
        <span className="line-clamp-3 break-words font-semibold text-ink" title={label}>{displayName ?? label}</span>
        {!service && status && status !== "approved" && <span className="block text-[11px] font-medium leading-4 text-ink-3">{titleizeKey(status)}</span>}
      </span>
    </span>
  );
  const nodes = items.map((item) => ({
    id: item.id,
    type: "architecture",
    position: item.position,
    sourcePosition: vertical ? Position.Bottom : Position.Right,
    targetPosition: vertical ? Position.Top : Position.Left,
    style: { width: nodeWidth, border: `1px solid var(--${item.status === "proposed" ? "warning-200" : "border"})`,
      borderRadius: 6, background: `var(--${item.status === "proposed" ? "warning-50" : "bg-surface"})` },
    data: {
      application: !item.service,
      deploymentPort: item.service ? (item.componentIds.length ? Position.Top : undefined) : item.hasDeployment ? Position.Bottom : undefined,
      id: item.id,
      label: content(item),
      name: item.status ? `${item.label}, ${item.status}` : item.label,
      description: item.service?.purpose ?? item.description ?? item.label,
      buttonClass: `nodrag nopan pointer-events-auto block w-full rounded-md px-3 py-2 text-left text-[15px] leading-5 focus-visible:outline-offset-[-3px] ${item.status === "proposed" ? "hover:bg-warning-50" : "hover:bg-ai-25"} ${compactCanvas ? "min-h-[76px]" : "min-h-16"}`,
    },
  }));
  const edges = links.filter((link) => ids.has(link.source) && ids.has(link.target)).map((link, index) => ({
    ...link,
    id: String(index),
    markerEnd: link.type === "deployment" ? undefined : { type: MarkerType.ArrowClosed, color: "var(--ai-600)" },
  }));
  return (
    <div ref={canvas} className="min-h-0 flex-1 overflow-hidden" aria-label={label}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        proOptions={{ hideAttribution: true }}
        onMoveStart={() => canvas.current?.querySelector(":popover-open")?.hidePopover()}
        nodesDraggable={false}
        nodesConnectable={false}
        fitView={!bounds}
        fitViewOptions={{ padding: 0.18, maxZoom: 1 }}
        minZoom={0.15}
        nodesFocusable={false}
        edgesFocusable={false}
        elementsSelectable={false}
        panOnDrag={hasDeployment || !(compactCanvas && vertical)}
        zoomOnPinch={hasDeployment || !(compactCanvas && vertical)}
        zoomOnScroll={false}
      >
        <Background gap={23} />
        {bounds
          ? <DiagramControls bounds={bounds} onReset={onReset} />
          : <Controls showInteractive={false} onFitView={onReset} />}
        {compactCanvas && !bounds && <FitDiagram vertical={vertical} />}
      </ReactFlow>
    </div>
  );
}

const componentTypes = [
  [/\b(?:langsmith|tracing|monitor(?:ing)?)\b/i, SignalIcon, "Observability", "bg-ai-50 text-ai-700"],
  [/\b(?:worker|background job)\b/i, QueueListIcon, "Background service", "bg-blue-50 text-blue-700"],
  [/\b(?:registry|kubernetes|virtual network)\b/i, CloudIcon, "Infrastructure", "bg-n-100 text-ink-2"],
  [/\bMETIQ\b/i, CpuChipIcon, "AI adapter", "bg-ai-50 text-ai-700"],
  [/\bno (?:runtime )?ai\b/i, CodeBracketIcon, "Application logic", "bg-n-100 text-ink-2"],
  [/\b(outbox|e-?mail|smtp|notifications?)\b/i, EnvelopeIcon, "Messaging", "bg-blue-50 text-blue-700"],
  [/\b(database|postgres(?:ql)?|sql(?:ite)?|data store|relational|storage)\b/i, CircleStackIcon, "Data store", "bg-blue-50 text-blue-700"],
  [/\b(session|auth(?:entication|orization)?|identity|security|permission|access control)\b/i, ShieldCheckIcon, "Access control", "bg-success-50 text-success-700"],
  [/\b(people|reviewers?|human|advisors?|users?)\b/i, UserGroupIcon, "People", "bg-n-100 text-ink-2"],
  [/\b(browser|frontend|web ui|web client|client ui|dashboard|client)\b/i, ComputerDesktopIcon, "User interface", "bg-blue-50 text-blue-700"],
  [/\b(ai agent|agent|model|llm|inference)\b/i, CpuChipIcon, "AI component", "bg-ai-50 text-ai-700"],
  [/\b(queue|event bus|broker)\b/i, QueueListIcon, "Queue", "bg-blue-50 text-blue-700"],
  [/\b(orchestrat\w+|workflow)\b/i, ArrowPathIcon, "Orchestration", "bg-ai-50 text-ai-700"],
  [/\b(cloud|external)\b/i, CloudIcon, "Infrastructure", "bg-n-100 text-ink-2"],
  [/\b(gateway|traffic entry|ingress|api|server|backend|service)\b/i, ServerStackIcon, "Service", "bg-blue-50 text-blue-700"],
  [/\b(function|hook|trigger|scheduler)\b/i, BoltIcon, "Function", "bg-ai-50 text-ai-700"],
];

function architectureNode({ node_id, label, technology, status }) {
  if (/^external trigger\b/i.test(technology)) {
    return { id: node_id, label, icon: BoltIcon, kind: "Trigger", tone: "bg-blue-50 text-blue-700", status };
  }
  if (/^human decision\b/i.test(technology) || /\b(?:human|langgraph)\b.*\b(?:interrupt|review gate)\b/i.test(technology)) {
    return { id: node_id, label, icon: UserGroupIcon, kind: "Human review", tone: "bg-n-100 text-ink-2", status };
  }
  if (/\btracing and evaluation\b/i.test(technology)) {
    return { id: node_id, label, icon: SignalIcon, kind: "Tracing & evaluation", tone: "bg-ai-50 text-ai-700", status };
  }
  if (/\b(?:guardrails?|contact control|evaluator|evaluation engine)\b/i.test(label)) {
    return { id: node_id, label, icon: ShieldCheckIcon, kind: "Validation", tone: "bg-success-50 text-success-700", status };
  }
  if (/^deterministic\b/i.test(technology)) {
    return { id: node_id, label, icon: CodeBracketIcon, kind: "Rule-based", tone: "bg-blue-50 text-blue-700", status };
  }
  if (/\bbounded inference\b/i.test(technology) || /\b(?:llm|model)[ -](?:assistance|assist(?:ant|ed)?|draft assistant|brief assistant)\b/i.test(technology)) {
    return { id: node_id, label, icon: CpuChipIcon, kind: "Model-assisted", tone: "bg-ai-50 text-ai-700", status };
  }
  const [, icon, kind, tone] = componentTypes.find(([pattern]) => pattern.test(label)) ??
    componentTypes.find(([pattern]) => pattern.test(technology)) ??
    [null, CodeBracketIcon, undefined, "bg-n-100 text-ink-2"];
  return { id: node_id, label, icon, kind, tone, status };
}

function noRuntimeAi(view) {
  if (view?.kind !== "ai") return null;
  if (view.not_applicable) return view.not_applicable;
  if (view.title?.trim().toLowerCase() === "ai not required" && view.nodes.length === 1 && !view.edges.length) {
    return { reason: view.nodes[0].responsibility, evidence: view.nodes[0].evidence };
  }
  return null;
}

function architectureName(view) {
  if (view.kind === "infrastructure") return "Infrastructure";
  if (!noRuntimeAi(view) && !runtimeAiStack(view) && view.nodes?.length &&
    (/\bworkflow orchestration\b/i.test(view.title) || view.nodes.some((node) => /^deterministic rule\b/i.test(node.technology)))) {
    return "Workflow orchestration";
  }
  return "AI architecture";
}

function ArchitectureEvidenceList({ items = [] }) {
  return <ul className="ml-5 mt-2 list-disc space-y-1 break-words text-sm leading-6 text-ink-2">
    {items.map((item, index) => <li key={index}>
      {typeof item === "string" ? item : item.quote ?? item.reference_id}
    </li>)}
  </ul>;
}

// A pending scroll event can arrive after clicking a newly revealed card.
function dismissMovedDescription(event) {
  const panel = event.currentTarget.querySelector(":popover-open");
  if (panel && panel.previousElementSibling?.getBoundingClientRect().top !== Number(panel.dataset.anchorTop)) {
    panel.hidePopover();
  }
}

function ArchitectureDetails({ id, value, nodes, labels, edges, deployments, onSelect, onClose }) {
  const labelFor = (node) => labels.get(node.node_id) ?? node.label;
  const deployment = deployments.get(id);
  if (deployment) {
    const { service, componentIds } = deployment;
    return <Drawer fullscreen title={service.name} description="Proposed deployment" onClose={onClose}>
      <p className="type-paragraph">{service.purpose}</p>
      {componentIds.length > 0 && <section className="mt-5 border-t border-line pt-4">
        <h3 className="text-sm font-semibold">Mapped application components</h3>
        <ul className="mt-2 space-y-1 text-sm">
          {componentIds.map((componentId) => <li key={componentId}>
            <button type="button" className="link min-h-8 text-left" onClick={() => onSelect(componentId)}>
              {labelFor(nodes.get(componentId))}
            </button>
          </li>)}
        </ul>
      </section>}
    </Drawer>;
  }
  const node = nodes.get(id);
  if (!node) return null;
  const connections = edges.filter((edge) => edge.source === id || edge.target === id);
  const requirements = (value.coverage ?? []).filter((entry) => entry.node_ids.includes(id));
  const configured = value.configured_application_stack?.filter((item) =>
    ["frontend", "backend"].includes(item.layer) && item.component_ids.includes(id))
    .map((item) => item.name).join(", ");
  return <Drawer fullscreen title={labelFor(node)} description={configured || node.technology} onClose={onClose}>
    <p className="type-paragraph">{value.component_descriptions?.[id] || node.responsibility}</p>
    {node.status && <span className="tag mt-3">{titleizeKey(node.status)}</span>}
    {connections.length > 0 && <section className="mt-5 border-t border-line pt-4">
      <h3 className="text-sm font-semibold">Connections</h3>
      <ul className="mt-2 space-y-2">
        {connections.map((edge, index) => {
          const outgoing = edge.source === id;
          const peer = nodes.get(outgoing ? edge.target : edge.source);
          return <li key={index} className="rounded-ctl border border-line p-3 text-sm">
            {peer && <button type="button" className="link font-medium" onClick={() => onSelect(peer.node_id)}>
              {outgoing ? "To" : "From"} {labelFor(peer)}
            </button>}
            <p className="mt-1 leading-5 text-ink-2">{edge.label}</p>
            <p className="hint mt-1">{edge.protocol}{edge.status && ` · ${titleizeKey(edge.status)}`}</p>
          </li>;
        })}
      </ul>
    </section>}
    {requirements.length > 0 && <section className="mt-5 border-t border-line pt-4">
      <h3 className="text-sm font-semibold">Requirements</h3>
      <ul className="ml-5 mt-2 list-disc space-y-1 text-sm leading-6 text-ink-2">
        {requirements.map((entry) => <li key={entry.requirement_id}><strong>{entry.requirement_id}</strong> · {entry.rationale}</li>)}
      </ul>
    </section>}
    {node.evidence?.length > 0 && <section className="mt-5 border-t border-line pt-4">
      <h3 className="text-sm font-semibold">Evidence</h3>
      <ArchitectureEvidenceList items={node.evidence} />
    </section>}
  </Drawer>;
}

export function ArchitectureDiagram({ value, changeRequestCount = 0, onOpenChangeRequests }) {
  const [kind, select] = useState("infrastructure");
  const [details, setDetails] = useState(null);
  const tabsId = useId();
  const canvasContainer = useRef(null);
  const panelRef = useRef(null);
  const [canvasWidth, setCanvasWidth] = useState(() => window.innerWidth);
  const view = value.views.find((item) => item.kind === kind) ?? value.views[0];
  const hasView = Boolean(view);
  useEffect(() => {
    const element = canvasContainer.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setCanvasWidth(Math.round(entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, [hasView]);
  const toolbarActions = ({ exitFullscreen } = {}) => changeRequestCount > 0 && onOpenChangeRequests && (
    <button type="button" className="btn btn--secondary btn--sm shrink-0" aria-haspopup="dialog"
      aria-label="Change requests" onClick={() => { exitFullscreen?.(); onOpenChangeRequests(); }}>
      <ChatBubbleLeftRightIcon className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
      Change requests <span className="tabular-nums">({changeRequestCount})</span>
    </button>
  );
  if (!view) return <>
    <p className="hint" role="status">No architecture diagrams are available for this version.</p>
    {toolbarActions()}
  </>;

  const activeKind = view.kind;
  const tabs = value.views.map((item) => ({ id: item.kind, label: architectureName(item) }));
  const infrastructure = activeKind === "infrastructure";
  const topology = infrastructure ? infrastructureTopology(value, view) : null;
  const route = infrastructure ? architectureRoute(view.nodes, view.edges ?? []) : { path: [] };
  const dense = view.nodes.length > 8 || route.mixed;
  const applicationNodes = dense ? view.nodes : topology?.applicationNodes ?? view.nodes;
  const vertical = canvasWidth < (infrastructure && applicationNodes.length >= 4 ? 745 : 620);
  const aiExplanation = noRuntimeAi(view);
  const aiStack = runtimeAiStack(view);
  const resetScroll = () => { if (panelRef.current) panelRef.current.scrollTop = 0; };
  const selectTab = (id) => { resetScroll(); select(id); setDetails(null); };
  const nodes = new Map((view.nodes ?? []).map((node) => [node.node_id, node]));
  const profileId = value.build_profile_id ?? value.configured_build_profile_id;
  const labels = infrastructure ? infrastructureLabels(applicationNodes, profileId) : workflowLabels(applicationNodes);
  const edges = view.edges ?? [];
  const bindings = runtimeBindings(value);
  const cards = applicationNodes.map((node) => {
    const card = architectureNode({ ...node, label: labels.get(node.node_id) ?? node.label });
    if (!infrastructure) card.status = aiNodeStatus(node, bindings);
    else if (bindings.graph.has(node.node_id) && !/\bLangGraph\b/i.test(card.label)) card.kind = "Runs LangGraph";
    card.description = value.component_descriptions?.[node.node_id] || node.responsibility;
    return card;
  });
  const services = topology?.azureServices.filter((service) =>
    !dense || ![...topology.deploymentNodes.values()].includes(service.name));
  const groups = topology ? azureDeploymentGroups(services, nodes) : [];
  const diagram = dense ? null : withDeployment(layoutGraph(cards,
    infrastructure ? primaryInfrastructureConnections(applicationNodes, edges) : edges, vertical, 112),
    groups, vertical, canvasWidth);
  const deployments = new Map(groups.flatMap((group) => group.services).map((service, index) =>
    [dense ? `deployment:${cards.length + index}` : `azure:${index}`, service]));
  const closeDetails = () => setDetails(null);
  const detailsDrawer = details && <ArchitectureDetails id={details} value={value} nodes={nodes} labels={labels}
    edges={edges} deployments={deployments} onSelect={setDetails} onClose={closeDetails} />;
  const workspace = !aiExplanation && <DiagramWorkspace key={activeKind}
    title={infrastructure ? "Infrastructure map" : architectureName(view)}
    toolbarActions={toolbarActions} onNodeDetails={setDetails} onExitFullscreen={closeDetails}
    details={detailsDrawer} canvasClassName={dense ? "overflow-auto" : "flex flex-col overflow-hidden"}>
    {dense ? <ArchitectureMap requestPath={route.path} name={architectureName(view)} cards={cards}
      edges={edges} groups={groups} width={canvasWidth} />
      : <Diagram key={`${view.kind}-${vertical}`} label={view.title} items={diagram.items} links={diagram.links}
        vertical={vertical} onReset={resetScroll} compactCanvas={infrastructure} />}
  </DiagramWorkspace>;
  return <section ref={canvasContainer} className="flex min-h-0 min-w-0 flex-1 flex-col gap-3" aria-label="Solution architecture">
    <div className="flex min-w-0 shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line">
      <div className="flex min-w-0 gap-1 overflow-x-auto overflow-y-hidden" role="tablist" aria-label="Architecture views"
        onKeyDown={(event) => {
          if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
          const index = tabs.findIndex((item) => item.id === activeKind);
          const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
          event.preventDefault();
          selectTab(tabs[next].id);
          event.currentTarget.querySelectorAll('[role="tab"]')[next]?.focus();
        }}>
        {tabs.map((item) => <button key={item.id} id={`${tabsId}-tab-${item.id}`} type="button" role="tab"
          aria-selected={activeKind === item.id} aria-controls={`${tabsId}-panel-${item.id}`} tabIndex={activeKind === item.id ? 0 : -1}
          onClick={() => selectTab(item.id)}
          className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors focus-visible:outline-offset-[-3px] sm:py-2.5 ${activeKind === item.id ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
          {item.label}
        </button>)}
      </div>
      <div className="flex min-w-0 flex-wrap items-center gap-2 pb-2">
        {aiExplanation && toolbarActions()}
        <LifecycleActions />
      </div>
    </div>
    {tabs.filter((item) => item.id !== activeKind).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
    <div ref={panelRef} onScroll={dismissMovedDescription} id={`${tabsId}-panel-${activeKind}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${activeKind}`} tabIndex={-1}
      className="flex min-h-0 flex-1 flex-col overflow-y-auto [overflow-anchor:none]">
      {aiExplanation ? <div className="flex grow items-center justify-center px-4 py-6">
        <EmptyState icon={CpuChipIcon} tone="primary" size="sm" className="w-full max-w-xl"
          title="AI not required" description={aiExplanation.reason}
          action={aiExplanation.evidence?.length > 0 ? <details className="text-sm text-ink-2">
            <summary className="cursor-pointer font-medium">Supporting evidence</summary>
            <div className="mt-3 text-left"><ArchitectureEvidenceList items={aiExplanation.evidence} /></div>
          </details> : undefined} />
      </div> : infrastructure && !dense ? <figure className="flex min-w-0 flex-1 flex-col overflow-hidden rounded-ctl border border-line bg-surface" aria-label="Infrastructure diagram">
        <header className="flex shrink-0 flex-wrap items-start justify-between gap-x-5 gap-y-2 px-4 py-3 sm:px-5">
          <div>
            <h3 className="type-section-title">Infrastructure map</h3>
            {(groups.length > 0 || topology?.hasAzureDeployment) && <p className="mt-0.5 text-xs text-ink-2">The receiving operations team owns deployment after handover.</p>}
          </div>
          <ul aria-label="Diagram legend" className="flex flex-wrap gap-x-4 gap-y-1 py-1 text-xs text-ink-2">
            <li className="flex items-center gap-2"><span className="w-5 border-t-2 border-ai-600" aria-hidden="true" />Application flow</li>
            {groups.length > 0 && <li className="flex items-center gap-2"><span className="w-5 border-t-2 border-dashed border-warning-600" aria-hidden="true" />Proposed deployment</li>}
          </ul>
        </header>
        {workspace}
      </figure> : <>
        {aiStack && <dl className="card mb-3 flex flex-wrap gap-x-8 gap-y-2 px-4 py-3 text-sm" aria-label="Runtime AI stack">
          {aiStack.orchestration && <div className="flex flex-wrap gap-x-2"><dt className="text-ink-2">Orchestration</dt><dd className="font-semibold">{aiStack.orchestration}</dd></div>}
          {aiStack.platform && <div className="flex flex-wrap gap-x-2"><dt className="text-ink-2">AI adapter</dt><dd className="font-semibold">{aiStack.platform}</dd></div>}
          <div className="flex flex-wrap gap-x-2"><dt className="text-ink-2">LLM</dt><dd className="font-semibold">{aiStack.model}</dd></div>
          {aiStack.observability && <div className="flex flex-wrap gap-x-2"><dt className="text-ink-2">AI observability</dt><dd className="font-semibold">{aiStack.observability}</dd></div>}
        </dl>}
        {workspace}
      </>}
    </div>
  </section>;
}

function MappingStatus({ row }) {
  return <span className="tag" data-tone={row.tone}>{row.label}</span>;
}

const dataSourceLabel = "Where the app gets the data";
const mappingColumns = [
  [dataSourceLabel, "The part of the proposed app that supplies the field, such as a user account or a task log. This is separate from the document that describes the requirement."],
  ["Destination", "Where the app puts the value after it gets it, such as a field on a user account or in task history."],
  ["What happens", "Whether the app keeps the value as it is, changes it, or follows a rule when the value is missing."],
  ["Status", "How well the sources support this mapping. Supported by sources does not mean the mapping has already been built."],
];

export const MappingReview = memo(function MappingReview({ value, sources = [], files = [] }) {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [decisionsOnly, setDecisionsOnly] = useState(false);
  const [showColumnHelp, setShowColumnHelp] = useState(false);
  const citationId = useId();
  const rows = mappingRows(value, sources, files);
  const decisionCount = rows.filter((row) => row.needsDecision).length;
  const filtered = filterMappingRows(rows, search, decisionsOnly && decisionCount > 0)
    .filter((row) => !source || row.source_id === source);
  const sourceOptions = mappingSourceOptions(rows);
  const mobileLabel = "type-caption block font-medium sm:hidden";
  return <section className="card overflow-hidden" aria-label="Field mappings review">
    <div className="flex min-w-0 flex-wrap items-center gap-3 border-b border-line px-4 py-3">
      <div className="flex shrink-0 items-center gap-1.5">
        <h3 className="type-section-title">Excel view</h3>
        <InfoButton title="Field mapping"
          what="Review where the app gets and saves each field. The first column shows the proposed app data source, such as a user account or task log. A listed source may not exist yet."
          actionLabel="Questions and review items"
          action="Open Questions to read and answer decisions. Unmapped fields and other context are under Notes." />
      </div>
      {rows.length > 0 && <>
        <label className="min-w-0 flex-1 basis-[220px] sm:max-w-[320px]">
          <span className="sr-only">Find a field</span>
          <input type="search" className="field block w-full" placeholder="Search field, source, or rule" value={search} onChange={(event) => setSearch(event.target.value)} />
        </label>
        {sourceOptions.length > 1 && <div className="min-w-0 flex-1 basis-[180px] sm:max-w-[220px]">
          <Dropdown field full ariaLabel="Filter by app data source" selected={source}
            label={sourceOptions.find(([id]) => id === source)?.[1] ?? "All sources"}
            items={[{ id: "", label: "All sources", onSelect: () => setSource("") },
              ...sourceOptions.map(([id, name]) => ({ id, label: name, onSelect: () => setSource(id) }))]} />
        </div>}
        {decisionCount > 0 && <label className="flex min-h-9 cursor-pointer items-center gap-2 text-[13px] font-medium text-ink-2">
          <input type="checkbox" className="h-4 w-4 accent-primary" checked={decisionsOnly} onChange={(event) => setDecisionsOnly(event.target.checked)} />
          Only items to review ({decisionCount})
        </label>}
      </>}
      <LifecycleActions />
      <div className="ml-auto flex shrink-0 flex-wrap items-center gap-3">
        <p className="type-caption tabular-nums" role="status">{filtered.length === rows.length ? rows.length : `${filtered.length} of ${rows.length}`} {rows.length === 1 ? "mapping" : "mappings"}</p>
      </div>
    </div>
    {filtered.length > 0 && <div className="border-b border-line px-5 py-3 text-[13px] text-ink-2 sm:hidden" data-mapping-column-help>
      <button type="button" className="link font-medium" aria-expanded={showColumnHelp}
        aria-controls={`${citationId}-column-help`} onClick={() => setShowColumnHelp((shown) => !shown)}>Column help</button>
      <ul id={`${citationId}-column-help`} hidden={!showColumnHelp} className="mt-1 divide-y divide-line">
        {mappingColumns.map(([label, explanation]) => <li key={label} className="flex items-center justify-between gap-3">
          <span>{label}</span>
          <InfoButton title={label} what={explanation} />
        </li>)}
      </ul>
    </div>}
    {filtered.length ? <BoundedTable resetKey={`${source}:${decisionsOnly}:${search}`} noun="mappings" showSinglePage={false} fitToViewport={false}>
      <NumberedTable role="table" aria-label="Field mappings" className="block w-full border-collapse text-left text-ui sm:table">
        <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
          <tr role="row" className="border-b border-line bg-n-25">
            {mappingColumns.map(([label, explanation]) => <th role="columnheader" key={label} scope="col" aria-label={label} className="eyebrow whitespace-nowrap px-5 py-2.5">
              <span className="inline-flex items-center gap-1">
                <span>{label}</span>
                <span className="hidden sm:inline-flex"><InfoButton title={label} what={explanation} /></span>
              </span>
            </th>)}
          </tr>
        </thead>
        <tbody role="rowgroup" className="block sm:table-row-group">
          {filtered.map((row, index) => {
            const previous = filtered[index - 1];
            const startsGroup = previous?.source_id !== row.source_id || previous?.needsDecision !== row.needsDecision;
            return <tr role="row" key={row.mapping_id} className={`grid gap-2 border-b border-line px-4 py-3 hover:bg-blue-25 [overflow-wrap:anywhere] sm:table-row sm:p-0 ${index > 0 && startsGroup ? "border-t-2 border-t-line-strong" : ""}`}>
              <th role="rowheader" scope="row" className="min-w-0 text-left font-normal sm:w-[24%] sm:px-5 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>{dataSourceLabel}</p>
                <p className="text-[14px] leading-5 font-semibold text-ink" title={row.source_field}>{row.sourceLabel}</p>
                <p className="type-caption mt-1" title={row.sourceName}>{row.sourceDisplayName}</p>
                {row.sourceFileNames.filter(name => name !== row.sourceDisplayName).map(name => (
                  <p key={name} className="type-caption mt-1 text-ink-3" title={name}>Source file: {name}</p>
                ))}
              </th>
              <td role="cell" className="min-w-0 sm:w-[23%] sm:px-5 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>Destination</p>
                <p className="text-[14px] leading-5 font-semibold text-ink" title={row.target_field}>{row.targetLabel}</p>
                <p className="type-caption mt-1" title={row.targetName}>{row.targetDisplayName}</p>
              </td>
              <td role="cell" className="min-w-0 text-ui text-ink-2 sm:w-[36%] sm:px-5 sm:py-3 sm:align-top">
                <span aria-hidden="true" className={mobileLabel}>What happens</span>{row.rule}
                {row.missingRule && row.missingRule !== row.rule && <p className="type-caption mt-1"><span className="font-medium text-ink">If missing</span> · {row.missingRule}</p>}
              </td>
              <td role="cell" className="sm:px-5 sm:py-3 sm:align-top">
                <MappingStatus row={row} />
              </td>
            </tr>;
          })}
        </tbody>
      </NumberedTable>
    </BoundedTable> : <p className="hint px-5 py-4" role="status">{rows.length ? "No mappings match your search or filter." : "No field mappings are recorded for this version."}</p>}
  </section>;
});
