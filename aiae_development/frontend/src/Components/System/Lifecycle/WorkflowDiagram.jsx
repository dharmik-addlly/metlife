import { memo, useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowPathIcon, BoltIcon, CircleStackIcon, CloudIcon,
  CodeBracketIcon, ComputerDesktopIcon, CpuChipIcon, EnvelopeIcon,
  QueueListIcon, ServerStackIcon, ShieldCheckIcon, UserGroupIcon,
} from "@heroicons/react/24/outline";
import { Background, BaseEdge, Controls, MarkerType, Position, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { titleizeKey } from "../../../features/systems/systemMappers";
import Drawer from "../../../util/Drawer";
import InfoButton from "../../../util/InfoButton";
import BoundedTable from "./BoundedTable";
import LifecycleActions from "./LifecycleActions";
import { SettingsPanel } from "../../settings/SettingsPanel";
import { filterMappingRows, mappingCitationGroups, mappingOpenItems, mappingRows } from "./mappingPresentation";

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

function ArchitectureCanvas({ items, links, label, onSelect, vertical }) {
  if (!items.length) return <p className="card p-5 text-sm text-ink-2">No connections are defined for this view.</p>;
  const ids = new Set(items.map((item) => item.id));
  const content = ({ icon: Icon, kind, label, status, tone }) => (
    <span className="flex items-center gap-2.5">
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-ctl ${tone}`}>
        <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} aria-hidden="true" />
      </span>
      <span className="min-w-0">
        {kind && <span className="block text-[11px] font-semibold leading-4 text-ink-3">{kind}</span>}
        <span className="line-clamp-2 break-words font-semibold text-ink" title={label}>{label}</span>
        {status && status !== "approved" && <span className="block text-[11px] font-medium leading-4 text-ink-3">{titleizeKey(status)}</span>}
      </span>
    </span>
  );
  const nodes = items.map((item) => ({
    id: item.id,
    position: item.position,
    sourcePosition: vertical ? Position.Bottom : Position.Right,
    targetPosition: vertical ? Position.Top : Position.Left,
    style: { width: 208, borderColor: "var(--border)", background: "var(--bg-surface)", padding: 0 },
    data: {
      label: (
        <button type="button" className="nodrag nopan pointer-events-auto block min-h-16 w-full rounded-md px-3 py-2 text-left text-[15px] leading-5 hover:bg-ai-25"
          aria-label={item.status ? `${item.label}, ${item.status}` : item.label} onClick={() => onSelect(item.id)}>{content(item)}</button>
      ),
    },
  }));
  const edges = links.filter((link) => ids.has(link.source) && ids.has(link.target)).map((link, index) => ({
    ...link,
    id: String(index),
    markerEnd: { type: MarkerType.ArrowClosed, color: "var(--ai-600)" },
  }));
  return (
    <div className="card h-[min(610px,62dvh)] min-h-[320px] overflow-hidden" role="region" aria-label={label}>
      <ReactFlow
        nodes={nodes}
        edges={edges}
        edgeTypes={edgeTypes}
        proOptions={{ hideAttribution: true }}
        nodesDraggable={false}
        nodesConnectable={false}
        fitView
        fitViewOptions={{ padding: 0.18, maxZoom: 1 }}
        minZoom={0.15}
        nodesFocusable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
      >
        <Background gap={23} />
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

function architectureNode({ node_id, label, technology, status }) {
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
  return noRuntimeAi(view) ? "AI not required" : "Runtime AI";
}

function ArchitectureEvidenceList({ items = [] }) {
  return <ul className="ml-5 mt-2 list-disc space-y-1 break-words text-sm leading-6 text-ink-2">
    {items.map((item, index) => <li key={index}>
      {typeof item === "string" ? item : item.quote ?? item.reference_id}
    </li>)}
  </ul>;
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
  const noteCoverage = value.coverage.filter((entry) => entry.representation === "design_note");
  const viewNotes = value.views.filter((item) => item.controls.length || item.assumptions.length);
  const hasNotes = Boolean(viewNotes.length || value.decisions.length || value.unresolved_inputs.length || noteCoverage.length);
  const activeKind = kind === "notes" && hasNotes ? "notes" : view?.kind ?? "notes";
  const tabs = value.views.map((item) => ({ id: item.kind, label: architectureName(item) }));
  if (hasNotes) tabs.push({ id: "notes", label: "Decisions & scope" });
  const aiExplanation = noRuntimeAi(view);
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
        {value.unresolved_inputs.length > 0 && <section className="card px-5 py-5 sm:px-6"><h3 className="mb-3 text-[17px] font-semibold text-ink">Open questions</h3><ArchitectureNotesList items={value.unresolved_inputs} questions /></section>}
        {value.decisions.length > 0 && <section className="card px-5 py-5 sm:px-6"><h3 className="mb-3 text-[17px] font-semibold text-ink">Design decisions</h3><ArchitectureNotesList items={value.decisions} /></section>}
        {noteCoverage.length > 0 && <section className="card px-5 py-5 sm:px-6">
          <h3 className="mb-3 text-[17px] font-semibold text-ink">Requirements outside the diagrams</h3>
          <ul className="ml-5 list-disc space-y-2 text-sm leading-7 text-ink-2">
            {noteCoverage.map((entry) => <li key={entry.requirement_id}><strong>{entry.requirement_id}</strong> {entry.rationale}</li>)}
          </ul>
        </section>}
        {viewNotes.map((item) => <section key={item.kind} className="card px-5 py-5 sm:px-6">
          <h3 className="mb-4 text-[17px] font-semibold text-ink">{architectureName(item)}</h3>
          <div className="space-y-5">{[["Controls", item.controls], ["Assumptions", item.assumptions]].filter(([, items]) => items.length).map(([label, items]) => <div key={label}><h4 className="mb-2 text-[13px] font-semibold text-ink">{label}</h4><ArchitectureNotesList items={items} /></div>)}</div>
        </section>)}
      </div> : aiExplanation ? <section className="card flex items-start gap-4 p-5 sm:p-6">
        <span className="grid h-10 w-10 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700"><CpuChipIcon className="h-5 w-5" aria-hidden="true" /></span>
        <div className="min-w-0">
          <h3 className="text-base font-semibold text-ink">AI not required</h3>
          <p className="mt-1 text-sm leading-6 text-ink-2">{aiExplanation.reason}</p>
          {aiExplanation.evidence?.length > 0 && <details className="mt-3 text-sm text-ink-2">
            <summary className="cursor-pointer font-medium">Supporting evidence</summary>
            <ArchitectureEvidenceList items={aiExplanation.evidence} />
          </details>}
        </div>
      </section> : <>
        <p className="pb-3 text-sm text-ink-3">Select a component to see what it does, what it connects to, and why it’s included.</p>
        <ArchitectureCanvas key={`${view.kind}-${vertical}`} label={view.title} items={diagram.items} links={diagram.links}
          onSelect={(id) => setDrawer({ kind: "node", id })} vertical={vertical} />
      </>}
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
        <ArchitectureEvidenceList items={selected.evidence} />
      </section>}
    </Drawer>}
  </section>;
}

function MappingStatus({ row }) {
  return <span className="tag" data-tone={row.tone}>{row.label}</span>;
}

function UnmappedFields({ fields, sourceNames }) {
  if (!fields.length) return null;
  return <details className="border-t border-line px-5 py-3 text-[13px] text-ink-2">
    <summary className="w-fit cursor-pointer font-medium text-primary-ink">Fields not mapped ({fields.length})</summary>
    <ul className="mt-2 list-disc space-y-2 pl-5 [overflow-wrap:anywhere]">
      {fields.map((field, index) => <li key={index}>
        <span className="font-medium text-ink">{sourceNames.get(field.source_id) ?? field.source_id} · {field.source_field}</span>
        <p>{field.reason}</p>
      </li>)}
    </ul>
  </details>;
}

function MappingSources({ citations, incomplete, onOpenFile }) {
  const className = "link text-left underline underline-offset-2 [overflow-wrap:anywhere]";
  return <>{citations.map((file) => file.href
    ? <Link className={className} key={file.id} to={file.href}>{file.name}</Link>
    : onOpenFile
      ? <button className={className} key={file.id} type="button" onClick={() => onOpenFile(file)}>{file.name}</button>
      : <span key={file.id}>{file.name}</span>
  )}
  {incomplete && <span className="text-ink-3">{citations.length ? "Some sources unavailable" : "Source unavailable"}</span>}
  </>;
}

const dataSourceLabel = "Where the app gets the data";
const mappingColumns = [
  [dataSourceLabel, "The part of the proposed app that supplies the field, such as a user account or a task log. This is separate from the document that describes the requirement."],
  ["Destination", "Where the app puts the value after it gets it, such as a field on a user account or in task history."],
  ["What happens", "Whether the app keeps the value as it is, changes it, or follows a rule when the value is missing."],
  ["Status", "How well the sources support this mapping. Supported by sources does not mean the mapping has already been built."],
];

export const MappingReview = memo(function MappingReview({ value, sources = [], files = [], supportingIds = [], onOpenFile }) {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const [decisionsOnly, setDecisionsOnly] = useState(false);
  const [showColumnHelp, setShowColumnHelp] = useState(false);
  const citationId = useId();
  const documentsRef = useRef(null);
  const rows = mappingRows(value, sources);
  const openItems = mappingOpenItems(value);
  const decisionCount = rows.filter((row) => row.needsDecision).length;
  const questions = [...new Set(value.unresolved_questions ?? [])];
  const filtered = filterMappingRows(rows, search, decisionsOnly && decisionCount > 0)
    .filter((row) => !source || row.source_id === source);
  const { groups, byRow } = mappingCitationGroups(filtered, files);
  const showSourceGroups = groups.length > 1 || byRow.size < filtered.length;
  const citedIds = new Set(groups.flatMap(({ citations }) => citations.map((file) => file.id)));
  const projectDocuments = files.filter((file) => file.artifactId && !file.href);
  const supportingDocuments = projectDocuments.filter((file) => supportingIds?.includes(file.artifactId));
  const documentLinks = (supportingDocuments.length ? supportingDocuments : projectDocuments.length === 1 ? projectDocuments : [])
    .filter((file) => !citedIds.has(file.id));
  const unmapped = value.unmapped_fields ?? [];
  const sourceNames = new Map(sources.map((source) => [source.source_id, source.name]));
  const sourceOptions = [...new Map(rows.map((row) => [row.source_id, row.sourceDisplayName]))]
    .sort(([, a], [, b]) => a.localeCompare(b));
  const mobileLabel = "block text-xs font-medium text-ink-3 sm:hidden";
  return <SettingsPanel title="Excel view"
    titleAction={<InfoButton title="Field mapping"
      what="The first column shows where the proposed app gets each field, such as a user account or task log. A listed source may not exist yet."
      actionLabel="Supporting documents"
      action="Uploaded documents and project records explain the rules. They’re separate from where the app gets its data." />}
    description="Review where the app gets and saves each field."
    actions={<>
      <p className="hint">{rows.length} {rows.length === 1 ? "mapping" : "mappings"}</p>
      <LifecycleActions />
    </>}>
    {rows.length > 0 && <div className="flex flex-wrap items-end gap-x-4 gap-y-3 border-b border-line px-4 py-3 sm:px-5">
      <label className="w-full text-xs font-medium text-ink-2 sm:w-60">Find a field
        <input type="search" className="field mt-1 block w-full" placeholder="Search field, source, or rule" value={search} onChange={(event) => setSearch(event.target.value)} />
      </label>
      {sourceOptions.length > 1 && <label className="w-full text-xs font-medium text-ink-2 sm:w-52">App data source
        <select className="field mt-1 block w-full" value={source} onChange={(event) => setSource(event.target.value)} aria-label="Filter by app data source">
          <option value="">All sources</option>
          {sourceOptions.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>}
      {decisionCount > 0 && <label className="flex min-h-10 cursor-pointer items-center gap-2 text-[13px] font-medium text-ink-2">
        <input type="checkbox" className="h-4 w-4 accent-primary" checked={decisionsOnly} onChange={(event) => setDecisionsOnly(event.target.checked)} />
        Only items to review ({decisionCount})
      </label>}
    </div>}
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
      <table role="table" aria-label="Field mappings" className="block w-full border-collapse text-left text-[13px] sm:table">
        <thead role="rowgroup" className="sr-only sm:not-sr-only sm:table-header-group">
          <tr role="row" className="border-b border-line bg-n-25">
            {mappingColumns.map(([label, explanation]) => <th role="columnheader" key={label} scope="col" aria-label={label} className="px-4 py-2.5 font-medium text-ink-3">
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
            const citationGroup = byRow.get(row.mapping_id);
            const startsGroup = previous?.source_id !== row.source_id || previous?.needsDecision !== row.needsDecision;
            return <tr role="row" key={row.mapping_id} className={`grid gap-2 border-b border-line px-4 py-3 [overflow-wrap:anywhere] sm:table-row sm:p-0 ${index > 0 && startsGroup ? "border-t-2 border-t-line-strong" : ""}`}>
              <th role="rowheader" scope="row" className="min-w-0 text-left font-normal sm:w-[24%] sm:px-4 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>{dataSourceLabel}</p>
                <p className="font-semibold text-ink" title={row.source_field}>{row.sourceLabel}</p>
                <p className="text-xs text-ink-3" title={row.sourceName}>{row.sourceDisplayName}</p>
              </th>
              <td role="cell" className="min-w-0 sm:w-[23%] sm:px-4 sm:py-3 sm:align-top">
                <p aria-hidden="true" className={mobileLabel}>Destination</p>
                <p className="font-semibold text-ink" title={row.target_field}>{row.targetLabel}</p>
                <p className="text-xs text-ink-3" title={row.targetName}>{row.targetDisplayName}</p>
              </td>
              <td role="cell" className="min-w-0 leading-5 text-ink-2 sm:w-[36%] sm:px-4 sm:py-3 sm:align-top">
                <span aria-hidden="true" className={mobileLabel}>What happens</span>{row.rule}
                {row.missingRule && row.missingRule !== row.rule && <p className="mt-1 text-xs"><span className="font-medium text-ink">If missing</span> · {row.missingRule}</p>}
                {showSourceGroups && citationGroup && <a href={`#${citationId}-source-${citationGroup}`}
                  aria-label={`Evidence ${citationGroup} for ${row.sourceLabel}`}
                  onClick={() => { if (documentsRef.current) documentsRef.current.open = true; }}
                  className="link mt-1 inline-block text-xs">Evidence {citationGroup}</a>}
              </td>
              <td role="cell" className="sm:px-4 sm:py-3 sm:align-top">
                <MappingStatus row={row} />
              </td>
            </tr>;
          })}
        </tbody>
      </table>
    </BoundedTable> : <p className="hint px-5 py-4" role="status">{rows.length ? "No mappings match your search or filter." : "No field mappings are recorded for this version."}</p>}
    {(groups.length > 0 || documentLinks.length > 0) && <details ref={documentsRef} className="border-t border-line px-5 py-3 text-[13px] text-ink-2">
      <summary className="w-fit cursor-pointer font-medium text-primary-ink">Documents and evidence</summary>
      <div className="mt-2 space-y-2">
        {documentLinks.length > 0 && <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <span className="font-medium text-ink-2">{supportingDocuments.length
            ? documentLinks.length === 1 ? "Supporting document" : "Supporting documents"
            : "Uploaded document"}</span>
          <MappingSources citations={documentLinks} onOpenFile={onOpenFile} />
        </div>}
        {groups.map(({ number, citations, incomplete }) => <div key={number} id={`${citationId}-source-${number}`}
          className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <span className="font-medium text-ink-2">{showSourceGroups ? `Evidence ${number}` : citations.length > 0 && citations.every((file) => file.artifactId && !file.href)
            ? citations.length === 1 && !incomplete ? "Supporting document" : "Supporting documents"
            : "Evidence for these rows"}</span>
          <MappingSources citations={citations} incomplete={incomplete} onOpenFile={onOpenFile} />
        </div>)}
      </div>
    </details>}
    <UnmappedFields fields={unmapped} sourceNames={sourceNames} />
    {(questions.length > 0 || openItems.length > 0) && <details className="border-t border-line px-5 py-3 text-[13px] text-ink-2">
      <summary className="w-fit cursor-pointer font-medium text-primary-ink">What still needs clarification ({questions.length + openItems.length})</summary>
      {questions.length > 0 && <ul className="mt-2 list-disc space-y-1 pl-5 [overflow-wrap:anywhere]">
        {questions.map((question) => <li key={question}>{question}</li>)}
      </ul>}
      {openItems.length > 0 && <ul className="mt-2 space-y-2 [overflow-wrap:anywhere]">
        {openItems.map(({ id, label, items }) => <li key={id}>
          <p className="font-medium text-ink">{label}</p>
          <ul className="list-disc pl-5">{items.map((item) => <li key={item}>{item}</li>)}</ul>
        </li>)}
      </ul>}
    </details>}
  </SettingsPanel>;
});
