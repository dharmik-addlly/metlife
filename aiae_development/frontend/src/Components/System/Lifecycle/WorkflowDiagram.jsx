import { memo, useEffect, useId, useState } from "react";
import {
  ArrowPathIcon, BoltIcon, CircleStackIcon, CloudIcon, CodeBracketIcon, ComputerDesktopIcon,
  CpuChipIcon, EnvelopeIcon, QueueListIcon, ServerStackIcon, ShieldCheckIcon, UserGroupIcon,
} from "@heroicons/react/24/outline";
import { Background, BaseEdge, Controls, MarkerType, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { titleizeKey } from "../../../features/systems/systemMappers";
import Drawer from "../../../util/Drawer";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import { SettingsPanel, SettingsTable } from "../../settings/SettingsPanel";
import MappingDetails from "./MappingDetails";

function BypassEdge({ id, sourceX, sourceY, targetX, targetY, data, markerEnd, style }) {
  const path = data.vertical
    ? `M ${sourceX} ${sourceY} V ${sourceY + 14} H ${data.lane} V ${targetY - 14} H ${targetX} V ${targetY}`
    : `M ${sourceX} ${sourceY} H ${sourceX + 14} V ${data.lane} H ${targetX - 14} V ${targetY} H ${targetX}`;
  return <BaseEdge id={id} markerEnd={markerEnd} style={style} path={path} />;
}

const edgeTypes = { bypass: BypassEdge };

function layoutGraph(nodes, connections, vertical, rowSpacing = 98) {
  const outgoing = new Map(nodes.map((node) => [node.id, new Set()]));
  const incoming = new Map(nodes.map((node) => [node.id, 0]));
  for (const { source, target } of connections) {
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
  const links = [...outgoing].flatMap(([source, targets]) => [...targets].map((target) => {
    const bypass = depth.get(target) !== depth.get(source) + 1;
    if (bypass) lane -= 12;
    return { source, target, type: bypass ? "bypass" : "smoothstep",
      data: bypass ? { lane, vertical } : undefined,
      style: { stroke: "var(--ai-600)", strokeWidth: 1.5, ...(bypass && { strokeDasharray: "5 4" }) } };
  }));
  return { items, links };
}

function useCompactDiagram() {
  const [compact, setCompact] = useState(() => window.matchMedia("(max-width: 639px)").matches);
  useEffect(() => {
    const media = window.matchMedia("(max-width: 639px)");
    const update = () => setCompact(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return compact;
}

function Diagram({ items, links, label, onSelect, vertical = false, architecture = false, fill = false }) {
  if (!items.length) return <p className="card p-5 text-sm text-ink-2">No connections are defined for this view.</p>;
  const ids = new Set(items.map((item) => item.id));
  const content = ({ icon: Icon, kind, label, detail, tone }) => (
    <span className={Icon ? "flex items-center gap-2.5" : "block"}>
      {Icon && <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}>
        <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden="true" />
      </span>}
      <span className="min-w-0">
        {kind && <span className={`block text-[11px] font-semibold ${architecture ? "leading-4 text-ink-3" : "text-ai-700"}`}>{kind}</span>}
        <span className="block font-semibold text-ink">{label}</span>
        {detail && <span className="line-clamp-3 text-[11px] leading-4 text-ink-2" title={detail}>{detail}</span>}
      </span>
    </span>
  );
  const nodes = items.map((item, index) => ({
    id: item.id,
    position: item.position ?? { x: (index % 3) * 310, y: Math.floor(index / 3) * 170 },
    sourcePosition: item.position && !vertical ? Position.Right : Position.Bottom,
    targetPosition: item.position && !vertical ? Position.Left : Position.Top,
    style: { width: onSelect ? 208 : 230, borderColor: "var(--border)", background: "var(--bg-surface)", ...(onSelect && { padding: 0 }) },
    data: {
      label: onSelect ? (
        <button type="button" className="nodrag nopan pointer-events-auto block min-h-16 w-full rounded-md px-3 py-2 text-left text-[15px] leading-5 hover:bg-ai-25"
          aria-label={architecture ? item.label : undefined} onClick={() => onSelect(item.id)}>{content(item)}</button>
      ) : <div className="space-y-1 p-1 text-left">{content(item)}</div>,
    },
  }));
  const edges = links.filter((link) => ids.has(link.source) && ids.has(link.target)).map((link, index) => ({
    ...link,
    id: String(index),
    markerEnd: { type: MarkerType.ArrowClosed, ...(onSelect && { color: "var(--ai-600)" }) },
  }));
  return (
    <div className={`card overflow-hidden ${fill ? "min-h-[180px] flex-1" : architecture ? "h-[min(610px,62dvh)] min-h-[400px]" : onSelect ? "h-[min(540px,66dvh)] sm:h-[clamp(340px,calc(100dvh_-_475px),540px)]" : "h-[530px]"}`} aria-label={label}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        edgeTypes={edgeTypes}
        nodesDraggable={false}
        nodesConnectable={false}
        fitView
        fitViewOptions={{ padding: 0.18, maxZoom: 1, ...(onSelect && { minZoom: 0.68 }) }}
        minZoom={onSelect ? 0.5 : 0.15}
        nodesFocusable={!onSelect}
        elementsSelectable={!onSelect}
        zoomOnScroll={false}
      >
        <Background gap={onSelect ? 23 : 15} />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

const componentTypes = [
  [/\bno (?:runtime )?ai\b/i, CodeBracketIcon, "Application logic", "bg-n-100 text-ink-2"],
  [/\b(outbox|e-?mail|smtp|notification)\b/i, EnvelopeIcon, "Messaging", "bg-blue-50 text-blue-700"],
  [/\b(session|auth(?:entication|orization)?|identity|security|permission|access control)\b/i, ShieldCheckIcon, "Access control", "bg-success-50 text-success-700"],
  [/\b(database|postgres(?:ql)?|sql(?:ite)?|data store|storage)\b/i, CircleStackIcon, "Data store", "bg-blue-50 text-blue-700"],
  [/\b(people|reviewers?|human|advisors?|users?)\b/i, UserGroupIcon, "People", "bg-n-100 text-ink-2"],
  [/\b(browser|frontend|web ui|client ui|dashboard)\b/i, ComputerDesktopIcon, "User interface", "bg-blue-50 text-blue-700"],
  [/\b(ai agent|agent|model|llm|inference)\b/i, CpuChipIcon, "AI component", "bg-ai-50 text-ai-700"],
  [/\b(queue|event bus|broker)\b/i, QueueListIcon, "Queue", "bg-blue-50 text-blue-700"],
  [/\b(orchestrat\w+|workflow)\b/i, ArrowPathIcon, "Orchestration", "bg-ai-50 text-ai-700"],
  [/\b(cloud|external)\b/i, CloudIcon, "Infrastructure", "bg-n-100 text-ink-2"],
  [/\b(gateway|api|server|backend|service)\b/i, ServerStackIcon, "Service", "bg-blue-50 text-blue-700"],
  [/\b(function|hook|trigger)\b/i, BoltIcon, "Function", "bg-ai-50 text-ai-700"],
];

function architectureNode({ node_id, label, technology }) {
  const [, icon, kind, tone] = componentTypes.find(([pattern]) => pattern.test(label)) ??
    componentTypes.find(([pattern]) => pattern.test(technology)) ??
    [null, CodeBracketIcon, undefined, "bg-n-100 text-ink-2"];
  return { id: node_id, label, icon, kind, tone };
}

function ArchitectureNotesList({ items = [], questions = false }) {
  if (!items.length) return <p className="text-[14px] text-ink-3">—</p>;
  return questions ? <ol className="m-0 list-none space-y-4 p-0">{items.map((item, index) => <li key={index} className="flex items-start gap-3"><span className="shrink-0 rounded-ctl bg-blue-25 px-2 py-1 text-[12px] font-semibold text-blue-800">Q{index + 1}</span><p className="min-w-0 whitespace-pre-wrap text-[14px] leading-7 text-ink-2">{item}</p></li>)}</ol> : <ul className="m-0 list-disc space-y-3 pl-5 text-[14px] leading-7 text-ink-2">{items.map((item, index) => <li key={index} className="whitespace-pre-wrap">{item}</li>)}</ul>;
}

export function ArchitectureDiagram({ value }) {
  const [kind, select] = useState("infrastructure");
  const [drawer, setDrawer] = useState(null);
  const tabsId = useId();
  const vertical = useCompactDiagram();
  const view = value.views.find((item) => item.kind === kind) ?? value.views[0];
  const activeKind = kind === "notes" || !view ? "notes" : view.kind;
  const architectureName = (item) => item.kind === "ai" ? "AI architecture" : "Infrastructure architecture";
  const tabs = [...value.views.map((item) => ({ id: item.kind, label: architectureName(item) })), { id: "notes", label: "Design notes" }];
  const selectTab = (id) => { select(id); setDrawer(null); };
  const nodes = new Map((view?.nodes ?? []).map((node) => [node.node_id, node]));
  const selected = nodes.get(drawer?.id);
  const diagram = layoutGraph((view?.nodes ?? []).map(architectureNode), view?.edges ?? [], vertical, 112);
  const connections = selected ? view.edges.filter((edge) => edge.source === selected.node_id || edge.target === selected.node_id) : [];
  const requirements = selected ? value.coverage.filter((entry) => entry.node_ids.includes(selected.node_id)) : [];

  return <section className="flex min-h-0 flex-1 flex-col gap-3" aria-label="Solution architecture">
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
          className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors sm:py-2.5 ${activeKind === item.id ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
          {item.label}
        </button>)}
      </div>
      <div className="flex min-w-0 flex-wrap items-center gap-2 pb-2"><LifecycleActions /></div>
    </div>
    {tabs.filter((item) => item.id !== activeKind).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
    <div id={`${tabsId}-panel-${activeKind}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${activeKind}`} tabIndex={-1}
      className={activeKind === "notes" ? "min-h-0 flex-1 overflow-y-auto [overflow-wrap:anywhere]" : "flex min-h-0 flex-1 flex-col"}>
      {activeKind === "notes" ? <div className="mx-auto w-full min-w-0 max-w-[900px] space-y-4 pb-1">
        {value.views.map((item) => <section key={item.kind} className="card px-5 py-5 sm:px-6">
          <h3 className="mb-4 text-[17px] font-semibold text-ink">{architectureName(item)}</h3>
          <div className="space-y-5">{[["Controls", item.controls], ["Assumptions", item.assumptions]].map(([label, items]) => <div key={label}><h4 className="mb-2 text-[13px] font-semibold text-ink">{label}</h4><ArchitectureNotesList items={items} /></div>)}</div>
        </section>)}
        <section className="card px-5 py-5 sm:px-6"><h3 className="mb-3 text-[17px] font-semibold text-ink">Design decisions</h3><ArchitectureNotesList items={value.decisions} /></section>
        <section className="card px-5 py-5 sm:px-6"><h3 className="mb-3 text-[17px] font-semibold text-ink">Open questions</h3><ArchitectureNotesList items={value.unresolved_inputs} questions /></section>
      </div> : <Diagram key={`${view.kind}-${vertical}`} label={view.title} items={diagram.items} links={diagram.links}
        onSelect={(id) => setDrawer({ kind: "node", id })} vertical={vertical} architecture fill />}
    </div>
    {selected && <Drawer title={selected.label} description={selected.technology} onClose={() => setDrawer(null)}>
      <p className="text-sm leading-6 text-ink-2">{selected.responsibility}</p>
      {selected.status && <span className="tag mt-3">{titleizeKey(selected.status)}</span>}
      {connections.length > 0 && <section className="mt-5 border-t border-line pt-4">
        <h3 className="text-sm font-semibold">Connections</h3>
        <ul className="mt-2 space-y-2">
          {connections.map((edge, index) => {
            const outgoing = edge.source === selected.node_id;
            const peer = nodes.get(outgoing ? edge.target : edge.source);
            return <li key={index} className="rounded-ctl border border-line p-3 text-sm">
              {peer && <button type="button" className="link font-medium" onClick={() => setDrawer({ kind: "node", id: peer.node_id })}>
                {outgoing ? "To" : "From"} {peer.label}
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
      {selected.evidence?.length > 0 && <section className="mt-5 border-t border-line pt-4">
        <h3 className="text-sm font-semibold">Evidence</h3>
        <ul className="ml-5 mt-2 list-disc space-y-1 text-sm leading-6 text-ink-2">
          {selected.evidence.map((item, index) => <li key={index}>
            {typeof item === "string" ? item : item.quote ?? item.reference_id}
          </li>)}
        </ul>
      </section>}
    </Drawer>}
  </section>;
}

const pathLabel = (condition, fallback) => {
  const action = condition.replace(/\.$/, "").match(/^request action is (.+)$/i)?.[1];
  return action ? action.charAt(0).toUpperCase() + action.slice(1) : fallback;
};

const flowActions = { validation: "Check", verification: "Check", processing: "Handle", persistence: "Save", router: "Route", check: "Check" };

const stepLabel = (name) => name.replace(/\s+Outcome$/i, "").replace(
  /^(.+) (Validation|Verification|Processing|Persistence|Router|Check)$/i,
  (_, subject, action) => `${flowActions[action.toLowerCase()]} ${subject.replace(/\b[A-Z][a-z]+\b/g, (word) => word.toLowerCase())}`,
);

export function DataFlowReview({ value }) {
  const byId = new Map(value.steps.map((step) => [step.step_id, step]));
  const start = byId.get(value.start_step_id) ?? value.steps[0];
  const paths = start?.transitions.filter((edge) => byId.has(edge.to_step_id)) ?? [];
  const [pathIndex, setPathIndex] = useState(null);
  const compact = useCompactDiagram();
  const [selectedId, setSelectedId] = useState(null);
  if (!start) return <p className="card p-5 text-sm text-ink-2">No data flow steps were saved.</p>;

  const overview = paths.length > 1 && pathIndex === null;
  const path = paths[pathIndex] ?? paths[0];
  const transitions = (step) => step === start && path ? [path] : step.transitions;
  const steps = new Set([start.step_id]);
  const connections = [];
  if (!overview) {
    for (const id of steps) {
      for (const { to_step_id: target } of transitions(byId.get(id))) {
        if (!byId.has(target)) continue;
        steps.add(target);
        connections.push({ source: id, target });
      }
    }
  }

  const nodes = [...steps].map((id) => {
    const step = byId.get(id);
    return { id, label: stepLabel(step.name),
      kind: step === start ? (pathIndex === null ? "Start" : "All paths")
        : step.transitions.length === 0 ? "End" : step.transitions.length > 1 ? "Decision" : undefined };
  });
  if (overview) paths.forEach((edge, index) => {
    const id = `path-${index}`;
    nodes.push({ id, label: pathLabel(edge.condition, stepLabel(byId.get(edge.to_step_id).name)) });
    connections.push({ source: start.step_id, target: id });
  });
  const vertical = compact && !overview;
  const { items, links } = layoutGraph(nodes, connections, vertical, overview ? 84 : 98);
  const selected = byId.get(selectedId);
  const select = (id) => {
    if (overview && id.startsWith("path-")) setPathIndex(Number(id.slice(5)));
    else if (id === start.step_id && pathIndex !== null) setPathIndex(null);
    else setSelectedId(id);
  };

  return <section className="flex min-h-0 flex-1 flex-col gap-3" aria-label="Application data flow">
    <Diagram key={`${pathIndex}-${vertical}`} label="Data flow diagram" items={items} links={links} onSelect={select} vertical={vertical} fill />

    {selected && <Drawer title={stepLabel(selected.name)} description={selected.step_id} onClose={() => setSelectedId(null)}>
      <p className="text-sm leading-6 text-ink-2">{selected.description}</p>
      {[["Reads", selected.input_ids], ["Writes", selected.output_ids], ["Rules", selected.rules],
        ["If something goes wrong", selected.failure_handling], ["Requirements", selected.requirement_ids],
        ["Open questions", selected === start && value.unresolved_questions],
        ["Outside this flow", selected === start && value.non_data_requirements?.map(({ requirement_id, reason }) => `${requirement_id} · ${reason}`)],
      ].map(([label, rows]) => rows?.length > 0 && (
        <section key={label} className="mt-5 border-t border-line pt-4">
          <h3 className="text-sm font-semibold">{label}</h3>
          <ul className="ml-5 mt-2 list-disc space-y-1 text-sm leading-6 text-ink-2">
            {rows.map((row, index) => <li key={index}>{row}</li>)}
          </ul>
        </section>
      ))}
      {selected.transitions.length > 0 && <section className="mt-5 border-t border-line pt-4">
        <h3 className="text-sm font-semibold">Next steps</h3>
        <ul className="mt-2 space-y-2">
          {selected.transitions.map((edge, index) => <li key={index} className="rounded-ctl border border-line p-3">
            {byId.has(edge.to_step_id) ? <button className="link text-left font-medium" type="button"
              onClick={() => setSelectedId(edge.to_step_id)}>{stepLabel(byId.get(edge.to_step_id).name)}</button> : <p>{edge.to_step_id}</p>}
            <p className="hint mt-1">{edge.condition}</p>
          </li>)}
        </ul>
      </section>}
    </Drawer>}
  </section>;
}

export const MappingReview = memo(function MappingReview({ value, sources = [] }) {
  const [tab, setTab] = useState("diagram");
  const tabsId = useId();
  const tabs = [{ id: "diagram", label: "Diagram" }, { id: "excel", label: "Excel view" }, { id: "details", label: "Mapping details" }];
  const mappings = value.mappings;
  const targets = value.target_entities;
  const sourceById = new Map(sources.map((source) => [source.source_id, source]));
  const targetById = new Map(targets.map((target) => [target.entity_id, target]));
  const sourceKey = (row) => `${row.source_id}.${row.source_field}`;
  const targetKey = (row) => `${row.target_entity_id}.${row.target_field}`;
  const sourceFields = new Map(mappings.map((row) => [sourceKey(row), row]));
  const targetFields = new Map(mappings.map((row) => [targetKey(row), row]));
  const unmappedCount = value.unmapped_fields?.length ?? 0;
  return <>
    <div className="flex min-w-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line">
    <div className="flex min-w-0 gap-1 overflow-x-auto overflow-y-hidden" role="tablist" aria-label="Field mapping views"
      onKeyDown={(event) => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
        const index = tabs.findIndex((item) => item.id === tab);
        const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
        event.preventDefault();
        setTab(tabs[next].id);
        event.currentTarget.querySelectorAll('[role="tab"]')[next]?.focus();
      }}>
      {tabs.map((item) => <button key={item.id} id={`${tabsId}-tab-${item.id}`} type="button" role="tab"
        aria-selected={tab === item.id} aria-controls={`${tabsId}-panel-${item.id}`} tabIndex={tab === item.id ? 0 : -1}
        onClick={() => setTab(item.id)}
        className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors sm:py-2.5 ${tab === item.id ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
        {item.label}
      </button>)}
    </div>
    <div className="flex min-w-0 flex-wrap items-center gap-3 pb-2"><p className="hint">{mappings.length} mappings · {unmappedCount} unmapped fields</p><LifecycleActions /></div>
    </div>
    {tabs.filter((item) => item.id !== tab).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
    <div id={`${tabsId}-panel-${tab}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${tab}`} tabIndex={-1} className="min-w-0">
    {tab === "details" ? <MappingDetails value={value} /> : tab === "excel" ? (
      <SettingsPanel title="Field mappings">
        <BoundedTable noun="mappings"><SettingsTable head={["Source field", "Transformation", "Target field", "Status"]}>
          {mappings.map((row) => <tr key={row.mapping_id} className="border-b border-line last:border-0 hover:bg-blue-25">
            <th scope="row" className="px-5 py-3 text-[13px] text-left font-normal"><p className="font-semibold text-ink">{row.source_field}</p><p className="mt-1 text-[12px] text-ink-3">{sourceById.get(row.source_id)?.name ?? row.source_id}</p></th>
            <td className="px-5 py-3 text-[13px] leading-5 text-ink-2">{row.transformation}</td>
            <td className="px-5 py-3 text-[13px]"><p className="font-semibold text-ink">{row.target_field}</p><p className="mt-1 text-[12px] text-ink-3">{targetById.get(row.target_entity_id)?.name ?? row.target_entity_id}</p></td>
            <td className="px-5 py-3 text-[13px]"><span className="tag">{titleizeKey(row.status)}</span></td>
          </tr>)}
        </SettingsTable></BoundedTable>
      </SettingsPanel>
    ) : (
      <Diagram label="Field mapping diagram"
        items={[
          ...Array.from(sourceFields, ([id, row], index) => ({
            id, label: row.source_field, detail: sourceById.get(row.source_id)?.name ?? row.source_id,
            position: { x: 0, y: index * 90 },
          })),
          ...Array.from(targetFields, ([id, row], index) => ({
            id, label: row.target_field, detail: targetById.get(row.target_entity_id)?.name ?? row.target_entity_id,
            position: { x: 670, y: index * 90 },
          })),
        ]}
        links={mappings.map((row) => ({
          source: sourceKey(row), target: targetKey(row), label: row.mapping_id,
        }))} />
    )}
    </div>
  </>;
});
