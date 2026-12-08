import { memo, useEffect, useId, useState } from "react";
import {
  AdjustmentsHorizontalIcon, ArrowPathIcon, ArrowRightIcon, BoltIcon, CircleStackIcon, CloudIcon,
  CodeBracketIcon, ComputerDesktopIcon, CpuChipIcon, DocumentTextIcon, EnvelopeIcon,
  QueueListIcon, ServerStackIcon, ShieldCheckIcon, UserGroupIcon,
} from "@heroicons/react/24/outline";
import { Background, BaseEdge, Controls, MarkerType, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { titleizeKey } from "../../../features/systems/systemMappers";
import Drawer from "../../../util/Drawer";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import { SettingsPanel } from "../../settings/SettingsPanel";
import { filterMappingRows, groupMappingFields, mappingFieldKey, mappingLimitations, mappingRows } from "./mappingPresentation";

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

function Diagram({ items, links, label, onSelect, vertical = false, architecture = false }) {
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
    <div className={`card overflow-hidden ${architecture ? "h-[min(610px,62dvh)] min-h-[400px]" : onSelect ? "h-[min(540px,66dvh)] sm:h-[clamp(340px,calc(100dvh_-_475px),540px)]" : "h-[530px]"}`} aria-label={label}>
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

function MappingStatus({ row }) {
  return <span className="tag" data-tone={row.tone}>{row.label}</span>;
}

function MappingFocusDiagram({ rows, focus, setFocus }) {
  const controlsId = useId();
  const fields = groupMappingFields(rows);
  const routes = fields.find(([first]) => mappingFieldKey(first) === focus)
    ?? fields.find((group) => group.some((row) => row.status === "confirmed"))
    ?? fields[0];
  const source = routes?.[0];
  const bySource = new Map();
  for (const group of fields) {
    const id = group[0].source_id;
    if (!bySource.has(id)) bySource.set(id, []);
    bySource.get(id).push(group);
  }
  const arrow = <ArrowRightIcon className="mx-auto my-1.5 h-5 w-5 rotate-90 text-primary-ink" aria-hidden="true" />;
  const showMeaning = (meaning, label) => meaning && meaning.length <= 120 && meaning.toLowerCase() !== label.toLowerCase();

  return <SettingsPanel title="Follow a value" description="See how one value travels from the original source into the application.">
    {!source ? <p className="hint p-5">There are no field connections to show for this version. Check Excel view for the fields left out.</p> : <>
      <div className="border-b border-line px-5 py-4">
        <label htmlFor={`${controlsId}-field`} className="block text-sm font-medium text-ink">Choose a field</label>
        <select id={`${controlsId}-field`} className="field mt-1 block w-full max-w-lg"
          value={mappingFieldKey(source)} onChange={(event) => setFocus(event.target.value)}>
          {[...bySource].map(([id, groups]) => <optgroup key={id} label={groups[0][0].sourceName}>
            {groups.map(([row]) => <option key={mappingFieldKey(row)} value={mappingFieldKey(row)}>
              {row.sourceLabel} · {row.sourceName}
            </option>)}
          </optgroup>)}
        </select>
      </div>
      <div className="bg-n-25 p-4 sm:p-6">
        <div className="mx-auto max-w-xl rounded-card border border-line bg-blue-50 px-4 py-3 [overflow-wrap:anywhere]">
          <p className="flex items-center gap-2 text-xs font-semibold text-primary-ink"><DocumentTextIcon className="h-4 w-4" aria-hidden="true" /> 1. Comes from</p>
          <p className="mt-1.5 text-base font-semibold text-ink">{source.sourceLabel}</p>
          <p className="text-sm text-ink-2">{source.sourceName}</p>
          {showMeaning(source.sourceMeaning, source.sourceLabel) && <p className="hint mt-1">{source.sourceMeaning}</p>}
        </div>
        {routes.length > 1 && <p className="hint mt-2 text-center">This value has {routes.length} destinations.</p>}
        <ul aria-label="Destinations for the selected field"
          className={`mx-auto m-0 grid list-none gap-x-5 gap-y-3 p-0 ${routes.length > 1 ? "max-w-4xl lg:grid-cols-2" : "max-w-xl"}`}>
          {routes.map((row) => <li key={row.mapping_id} className="min-w-0 [overflow-wrap:anywhere]">
            {arrow}
            <div className="rounded-card border border-line bg-surface px-4 py-3">
              <p className="flex items-center gap-2 text-xs font-semibold text-primary-ink"><AdjustmentsHorizontalIcon className="h-4 w-4" aria-hidden="true" /> 2. What happens</p>
              <p className="mt-1.5 text-sm leading-5 text-ink">{row.rule}</p>
            </div>
            {arrow}
            <div className={`rounded-card border px-4 py-3 ${row.needsDecision ? "border-dashed border-line-strong bg-surface" : "border-line bg-blue-50"}`}>
              <p className="flex items-center gap-2 text-xs font-semibold text-primary-ink"><CircleStackIcon className="h-4 w-4" aria-hidden="true" /> {row.status === "confirmed" ? "3. Goes to" : "3. Possible destination"}</p>
              <p className="mt-1.5 text-base font-semibold text-ink">{row.targetLabel}</p>
              <p className="text-sm text-ink-2">{row.targetName}</p>
              {showMeaning(row.targetMeaning, row.targetLabel) && <p className="hint mt-1">{row.targetMeaning}</p>}
              <div className="mt-2 flex flex-wrap items-center gap-2"><MappingStatus row={row} />
                {row.status !== "confirmed" && row.statusNote && <p className="hint">{row.statusNote}</p>}
              </div>
              <MappingLimitations notes={row.limitations} />
              <MappingRowDetails row={row} />
            </div>
          </li>)}
        </ul>
      </div>
    </>}
  </SettingsPanel>;
}

function MappingLimitations({ notes }) {
  if (!notes.length) return null;
  return <details className="mt-1.5 text-xs leading-5 text-ink-2">
    <summary className="w-fit cursor-pointer font-medium text-warning-700">{notes.length === 1 ? "Limitation" : "Limitations"} ({notes.length})</summary>
    <MappingLimitationList notes={notes} />
  </details>;
}

function MappingLimitationList({ notes }) {
  return <ul className="mt-1.5 list-none space-y-2 border-l border-line pl-2 [overflow-wrap:anywhere]">
    {notes.map((note) => <li key={note.id}>
      <p className="font-medium text-ink">{note.label}</p>
      <ul className="list-disc pl-4">{note.items.map((item) => <li key={item}>{item}</li>)}</ul>
    </li>)}
  </ul>;
}

function MappingRowDetails({ row }) {
  return <details className="mt-1.5 text-xs leading-5 text-ink-2">
    <summary className="w-fit cursor-pointer font-medium text-primary-ink">Rules and evidence</summary>
    <dl className="mt-1.5 space-y-2 border-l border-line pl-2">
      <div><dt className="font-medium text-ink">Exact field names <span className="font-normal text-ink-3">· {row.mapping_id}</span></dt>
        <dd><code>{row.source_field}</code> <span aria-hidden="true">→</span><span className="sr-only"> to </span> <code>{row.target_field}</code></dd>
      </div>
      {row.sourceMeaning && <div><dt className="font-medium text-ink">What the source field means</dt><dd>{row.sourceMeaning}</dd></div>}
      {row.targetMeaning && <div><dt className="font-medium text-ink">What the destination field means</dt><dd>{row.targetMeaning}</dd></div>}
      {row.null_handling && <div><dt className="font-medium text-ink">If the value is missing</dt><dd>{row.null_handling}</dd></div>}
      {row.requirement_ids?.length > 0 && <div><dt className="font-medium text-ink">Requirements</dt><dd>{row.requirement_ids.join(", ")}</dd></div>}
      {row.source_references?.length > 0 && <div><dt className="font-medium text-ink">Evidence</dt>
        <dd><ul className="list-disc pl-4">{row.source_references.map((reference, index) => <li key={index}>{reference}</li>)}</ul></dd>
      </div>}
    </dl>
  </details>;
}

export const MappingReview = memo(function MappingReview({ value, sources = [] }) {
  const [tab, setTab] = useState(value.mappings.length ? "diagram" : "excel");
  const [focus, setFocus] = useState("");
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [decisionsOnly, setDecisionsOnly] = useState(false);
  const tabsId = useId();
  const tabs = [{ id: "diagram", label: "Diagram" }, { id: "excel", label: "Excel view" }];
  const limitations = mappingLimitations(value);
  const rows = mappingRows(value, sources, limitations.byMapping);
  const decisionCount = rows.filter((row) => row.needsDecision).length;
  const questions = [...new Set(value.unresolved_questions ?? [])];
  const filtered = filterMappingRows(rows, search, decisionsOnly && decisionCount > 0)
    .filter((row) => !source || row.source_id === source);
  const unmapped = value.unmapped_fields ?? [];
  const sourceNames = new Map(sources.map((source) => [source.source_id, source.name]));
  const sourceOptions = [...new Map(rows.map((row) => [row.source_id, row.sourceName]))]
    .sort(([, a], [, b]) => a.localeCompare(b));
  const mobileLabel = "block text-xs font-medium text-ink-3 sm:hidden";
  const showInDiagram = (row) => {
    setFocus(mappingFieldKey(row));
    setTab("diagram");
    document.getElementById(`${tabsId}-tab-diagram`)?.focus();
  };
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
    <div className="flex min-w-0 flex-wrap items-center gap-3 pb-2"><p className="hint">{rows.length} {rows.length === 1 ? "mapping" : "mappings"}</p><LifecycleActions /></div>
    </div>
    {tabs.filter((item) => item.id !== tab).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
    <div id={`${tabsId}-panel-${tab}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${tab}`} tabIndex={-1} className="min-w-0 pt-4">
    {tab === "diagram" ? <MappingFocusDiagram rows={rows} focus={focus} setFocus={setFocus} /> : (
      <div className="space-y-4">
        <SettingsPanel title="All field connections" description="Compare the source, destination, and rule in each row. Open Rules and evidence for more detail.">
          {rows.length > 0 && <div className="flex flex-wrap items-end gap-x-4 gap-y-3 border-b border-line px-4 py-3 sm:px-5">
            <label className="w-full text-xs font-medium text-ink-2 sm:w-60">Find a field
              <input type="search" className="field mt-1 block w-full" placeholder="Search field, source, or rule" value={search} onChange={(event) => setSearch(event.target.value)} />
            </label>
            {sourceOptions.length > 1 && <label className="w-full text-xs font-medium text-ink-2 sm:w-52">Source
              <select className="field mt-1 block w-full" value={source} onChange={(event) => setSource(event.target.value)} aria-label="Filter by source">
                <option value="">All sources</option>
                {sourceOptions.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
              </select>
            </label>}
            {decisionCount > 0 && <label className="flex min-h-10 cursor-pointer items-center gap-2 text-[13px] font-medium text-ink-2">
              <input type="checkbox" className="h-4 w-4 accent-primary" checked={decisionsOnly} onChange={(event) => setDecisionsOnly(event.target.checked)} />
              Only items to review ({decisionCount})
            </label>}
          </div>}
          {filtered.length ? <BoundedTable resetKey={`${source}:${decisionsOnly}:${search}`} noun="mappings" showSinglePage={false} fitToViewport={false}>
            <table role="table" aria-label="Field mappings" className="block w-full border-collapse text-left text-[13px] sm:table">
              <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
                <tr role="row" className="border-b border-line bg-n-25">
                  {["Comes from", "Destination", "What happens", "Status"].map((label) => <th role="columnheader" key={label} scope="col" className="px-4 py-2.5 font-medium text-ink-3">{label}</th>)}
                </tr>
              </thead>
              <tbody role="rowgroup" className="block sm:table-row-group">
                {filtered.map((row, index) => {
                  const previous = filtered[index - 1];
                  const startsGroup = previous?.source_id !== row.source_id || previous?.needsDecision !== row.needsDecision;
                  return <tr role="row" key={row.mapping_id} className={`grid gap-2 border-b border-line px-4 py-3 [overflow-wrap:anywhere] sm:table-row sm:p-0 ${index > 0 && startsGroup ? "border-t-2 border-t-line-strong" : ""}`}>
                    <th role="rowheader" scope="row" className="min-w-0 text-left font-normal sm:w-[24%] sm:px-4 sm:py-3 sm:align-top">
                      <p aria-hidden="true" className={mobileLabel}>Comes from</p>
                      <p className="font-semibold text-ink" title={row.source_field}>{row.sourceLabel}</p>
                      <p className="text-xs text-ink-3">{row.sourceName}</p>
                    </th>
                    <td role="cell" className="min-w-0 sm:w-[23%] sm:px-4 sm:py-3 sm:align-top">
                      <p aria-hidden="true" className={mobileLabel}>Destination</p>
                      <p className="font-semibold text-ink" title={row.target_field}>{row.targetLabel}</p>
                      <p className="text-xs text-ink-3">{row.targetName}</p>
                    </td>
                    <td role="cell" className="min-w-0 leading-5 text-ink-2 sm:w-[36%] sm:px-4 sm:py-3 sm:align-top">
                      <span aria-hidden="true" className={mobileLabel}>What happens</span>{row.rule}
                      <MappingLimitations notes={row.limitations} />
                      <MappingRowDetails row={row} />
                    </td>
                    <td role="cell" className="sm:px-4 sm:py-3 sm:align-top">
                      <MappingStatus row={row} />
                      <button type="button" className="link mt-1.5 block min-h-6 whitespace-nowrap text-left text-xs pointer-coarse:min-h-9"
                        aria-label={`View ${row.sourceName} · ${row.sourceLabel} in diagram`}
                        onClick={() => showInDiagram(row)}>View in diagram</button>
                    </td>
                  </tr>;
                })}
              </tbody>
            </table>
          </BoundedTable> : <p className="hint px-5 py-4" role="status">{rows.length ? "No mappings match your search or filter." : "No field mappings are recorded for this version."}</p>}
          {unmapped.length > 0 && <details className="border-t border-line px-5 py-3 text-[13px] text-ink-2">
            <summary className="w-fit cursor-pointer font-medium text-primary-ink">Fields not mapped ({unmapped.length})</summary>
            <ul className="mt-2 list-disc space-y-2 pl-5 [overflow-wrap:anywhere]">
              {unmapped.map((field, index) => <li key={index}>
                <span className="font-medium text-ink">{sourceNames.get(field.source_id) ?? field.source_id} · {field.source_field}</span>
                <p>{field.reason}</p>
              </li>)}
            </ul>
          </details>}
          {(questions.length > 0 || limitations.unlinked.length > 0) && <details className="border-t border-line px-5 py-3 text-[13px] text-ink-2">
            <summary className="w-fit cursor-pointer font-medium text-primary-ink">{limitations.unlinked.length ? "Open questions and limitations" : "Open questions"} ({questions.length + limitations.unlinked.length})</summary>
            {questions.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-5 [overflow-wrap:anywhere]">
              {questions.map((question) => <li key={question}>{question}</li>)}
            </ul>}
            {limitations.unlinked.length > 0 && <MappingLimitationList notes={limitations.unlinked} />}
          </details>}
        </SettingsPanel>
      </div>
    )}
    </div>
  </>;
});
