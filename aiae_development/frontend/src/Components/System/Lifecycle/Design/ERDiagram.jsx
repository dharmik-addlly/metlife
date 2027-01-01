import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { ChevronDownIcon, KeyIcon, LinkIcon, TableCellsIcon } from "@heroicons/react/24/outline";
import {
  Background,
  BackgroundVariant,
  BaseEdge,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  useOptionsStore,
  useViewportStore,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import DiagramControls from "../../../../util/DiagramControls.jsx";
import DiagramWorkspace from "../../../../util/DiagramWorkspace.jsx";
import { boxWidth, entityGraph, entityKind, portY, relationshipPath } from "./entityLayout.js";
import { titleizeKey } from "../../../../features/systems/systemMappers.js";
import LifecycleActions from "../Shared/LifecycleActions.jsx";

const PRO = { hideAttribution: true };

function RelationEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
}) {
  const startY = sourceY + (data.startOffset ?? 0);
  const endY = targetY + (data.endOffset ?? 0);
  const path = relationshipPath(sourceX, startY, targetX, endY, data);
  if (data.cardinality) {
    const fromMany = data.cardinality === "many_to_many";
    const toMany = data.cardinality !== "one_to_one";
    const marks = (x, y, direction, many, minimum) => {
      if (data.cardinality === "unknown" || minimum == null || (data.crowded && !data.selected)) return null;
      const end = x + direction * 4;
      const bar = x + direction * (many ? 16 : 8);
      return (
        <g fill="none" stroke="currentColor" strokeWidth="1.25">
          {many && <path d={`M ${end} ${y - 5} L ${bar} ${y} L ${end} ${y + 5}`} />}
          <path d={`M ${bar} ${y - 5} V ${y + 5}`} />
          {minimum === 0 && <circle cx={bar + direction * 6} cy={y} r={3} fill="var(--surface)" />}
        </g>
      );
    };
    return <g opacity={data.dimmed ? 0.08 : data.crowded && !data.lit ? 0.66 : 1} className={data.lit ? "text-ai-700" : "text-ink-3"}>
      {data.crowded && <path d={path} fill="none" className="stroke-surface" strokeWidth={5} pointerEvents="none" />}
      <BaseEdge id={id} path={path} interactionWidth={data.crowded ? 7 : 16} style={{
        stroke: "currentColor", strokeWidth: data.lit ? 2 : 1.35, strokeDasharray: data.proposed ? "4 3" : undefined,
      }} />
      {marks(sourceX, startY, sourcePosition === Position.Left ? -1 : 1, fromMany, data.fromMinimum)}
      {marks(targetX, endY, targetPosition === Position.Right ? 1 : -1, toMany, data.toMinimum)}
      <title>{data.label}</title>
    </g>;
  }

  const feet = data.many
    ? `M ${targetX} ${targetY} l -8 -4 M ${targetX} ${targetY} l -8 4`
    : `M ${targetX} ${targetY} l -8 -6 M ${targetX} ${targetY} l -8 6`;
  const bar = data.many
    ? `M ${sourceX} ${sourceY - 6} V ${sourceY + 6}`
    : `M ${sourceX + 7} ${sourceY - 4} l -7 4 l 7 4`;

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        style={{
          stroke: "var(--text-3)",
          strokeWidth: data.lit ? 1.75 : 1.25,
          transition: "stroke-width 150ms",
        }}
      />
      <path
        d={`M ${sourceX} ${sourceY} ${bar}`}
        fill="none"
        stroke="var(--text-3)"
        strokeWidth="1.25"
        strokeLinecap="round"
      />
      <path
        d={feet}
        fill="none"
        stroke="var(--text-3)"
        strokeWidth="1.25"
        strokeLinecap="round"
      />

      <title>{data.label}</title>
    </>
  );
}

const edgeTypes = { relation: RelationEdge };

// Fit after React Flow measures the canvas and its nodes.
function FitWhenSettled() {
  const { fitView } = useReactFlow();
  const pane = useOptionsStore((state) => state.domNode);

  useEffect(() => {
    const fit = () => fitView({ padding: 0.1, minZoom: 0.1, maxZoom: 1 });
    fit();

    // Follow the canvas's real size rather than guessing how long a dialog
    // takes to open: every time it changes, the whole schema is framed again.
    const watcher = pane ? new ResizeObserver(fit) : null;
    watcher?.observe(pane);

    return () => watcher?.disconnect();
  }, [fitView, pane]);

  return null;
}

function ERDCanvas({ nodes, edges, onRelation, autoFit }) {
  const container = useRef(null);
  return (
    <ReactFlowProvider>
      <div ref={container} className="relative min-h-[220px] flex-1 overflow-hidden pb-12 sm:pb-0">
        <ReactFlow
          nodes={nodes}
          nodeTypes={recordTypes}
          edges={edges}
          edgeTypes={edgeTypes}
          elementsSelectable={false}
          nodesFocusable={false}
          onEdgeClick={(_, edge) => onRelation(edge.data.edge)}
          onPaneClick={() => onRelation(null)}
          onMoveStart={() => container.current?.querySelector(":popover-open")?.hidePopover()}
          fitView
          fitViewOptions={{ padding: 0.1, minZoom: 0.1, maxZoom: 1 }}
          minZoom={0.1}
          maxZoom={1.5}
          proOptions={PRO}
          nodesConnectable={false}
          nodesDraggable={false}
          zoomOnScroll={false}
          panOnDrag
          zoomOnPinch
          zoomOnDoubleClick={false}
          className="bg-transparent"
        >
          <Background variant={BackgroundVariant.Dots} gap={18} size={1.5} color="var(--border)" />
          {autoFit && <FitWhenSettled />}
        </ReactFlow>
        <div className="absolute right-2 bottom-2 sm:right-4 sm:bottom-4">
          <DiagramControls />
        </div>
      </div>
    </ReactFlowProvider>
  );
}

function showFieldDescription(row, tip) {
  if (tip.matches(":popover-open")) return;
  const box = row.getBoundingClientRect();
  tip.showPopover();
  const { width, height } = tip.getBoundingClientRect();
  const below = box.bottom + 6;
  const top = below + height <= window.innerHeight - 10 ? below : box.top - height - 6;
  tip.style.left = Math.max(10, Math.min(box.left, window.innerWidth - width - 10)) + "px";
  tip.style.top = Math.max(10, top) + "px";
}

function RecordField({ field, foreignKey, overview }) {
  const tipId = useId();
  const tip = useRef(null);
  const description = field.rationale?.trim();
  const show = (event) => showFieldDescription(event.currentTarget, tip.current);
  const hide = () => tip.current?.hidePopover();
  const content = <>
    <span className="w-3.5 shrink-0 text-warning-600">
      {field.primary_key ? <KeyIcon aria-label="Primary key" /> :
        foreignKey && <LinkIcon aria-label="Link to another record" />}
    </span>
    <span className={"min-w-0 flex-1 truncate text-ink" + (overview ? " text-base" : "")}>{field.name}</span>
    {!overview && <span className="max-w-[40%] truncate font-mono text-xs text-ink-2">{field.data_type}</span>}
  </>;
  const row = "flex h-[30px] w-full items-center gap-2 border-b border-line px-3 text-left text-[13px]";
  if (!description) return <div className={row} title={field.name + " · " + field.data_type}>{content}</div>;
  return <>
    <button type="button" aria-describedby={tipId}
      className={row + " nodrag cursor-help hover:bg-blue-25 focus-visible:outline-offset-[-2px]"}
      onPointerEnter={(event) => { if (event.pointerType === "mouse") show(event); }}
      onPointerLeave={(event) => { if (event.pointerType === "mouse") hide(); }}
      onFocus={(event) => { if (event.currentTarget.matches(":focus-visible")) show(event); }}
      onBlur={hide}
      onClick={show}>
      {content}
    </button>
    <div ref={tip} id={tipId} popover="auto" role="tooltip"
      className="pointer-events-none fixed inset-auto m-0 w-max max-w-[min(340px,calc(100vw-20px))] rounded-ctl border border-line bg-raised px-3 py-2 text-left text-sm leading-5 text-ink shadow-lg [overflow-wrap:anywhere]">
      <strong className="block font-semibold">{field.name} · {field.data_type}</strong>
      {description}
      {field.unique && !field.primary_key && <span className="block font-medium">Unique value</span>}
    </div>
  </>;
}

function RecordNode({ data }) {
  const { entity, rows, foreignKeys, more, expanded, toggle, active, select, connected, large, kind } = data;
  const overview = useViewportStore((s) => large && s.transform[2] < 0.8);
  const { fitView, getNode, getViewport, setViewport } = useReactFlow();
  const pane = useOptionsStore((s) => s.domNode);
  useEffect(() => {
    // Small diagrams expand in place. Pan only enough to expose newly added
    // rows, and refit only if the full table cannot fit at the current zoom.
    if (!expanded || large || !pane) return;
    const { x, y, zoom } = getViewport();
    const top = getNode(entity.entity_id).position.y;
    const overflow = y + (top + data.height) * zoom - pane.clientHeight;
    if (overflow <= 0) return;
    if (data.height * zoom > pane.clientHeight) {
      void fitView({ padding: 0.1, minZoom: 0.1, maxZoom: zoom });
    } else {
      void setViewport({ x, y: y - overflow, zoom });
    }
  }, [data.height, entity.entity_id, expanded, fitView, getNode, getViewport, large, pane, setViewport]);

  function toggleFields() {
    toggle(entity.entity_id);
    if (expanded || !large || !pane) return;
    // A tall table can exceed the canvas. Anchor its first row within reach.
    const { x, y } = getNode(entity.entity_id).position;
    const zoom = Math.min(1, (pane.clientWidth - 24) / boxWidth);
    void setViewport({ x: (pane.clientWidth - boxWidth * zoom) / 2 - x * zoom, y: 24 - y * zoom, zoom }, { duration: 180 });
  }
  const contract = kind === "request" ? "Request" : kind === "export" ? "Export" : null;
  return <div style={{ width: boxWidth }} className={"pointer-events-auto flex flex-col overflow-hidden rounded-card border bg-surface " + (active ? "border-primary ring-2 ring-primary" : "border-line")}>
    {[Position.Left, Position.Right].map((position) => <span key={position}>
      {["source", "target"].map((type) =>
        <Handle key={type} type={type} id={position} position={position}
          style={{ top: portY }} className="!h-px !w-px !min-h-0 !min-w-0 !border-0 !bg-transparent" />)}
    </span>)}
    <header className={"flex h-[42px] items-center gap-2 border-b border-line px-3 font-semibold text-ink " +
      (overview ? "text-[17px] " : "text-sm ") + (contract ? "bg-blue-25" : "bg-n-50")}>
      <TableCellsIcon className="h-4 w-4 shrink-0 text-success-700" aria-hidden="true" />
      {connected ? <button type="button" title={entity.name} aria-pressed={active}
        onClick={() => select(active ? null : entity)}
        className="nodrag nopan min-w-0 flex-1 cursor-pointer truncate text-left hover:text-primary-ink">
        {entity.name}
      </button> : <span className="min-w-0 flex-1 truncate" title={entity.name}>{entity.name}</span>}
      {contract ? <span className="shrink-0 text-sm text-primary-ink">{contract}</span>
        : !overview && <span className="shrink-0 text-xs font-normal text-ink-2">{entity.fields.length} {entity.fields.length === 1 ? "field" : "fields"}</span>}
    </header>
    {more && <button type="button" aria-expanded={expanded} onClick={toggleFields}
      aria-label={(expanded ? "Collapse table " : "Show full table ") + entity.name}
      className={"nodrag nopan flex h-[30px] cursor-pointer items-center justify-center gap-1 font-medium text-primary-ink hover:bg-blue-25 " +
        (overview ? "text-base " : "text-xs ") + (expanded ? "border-b border-line" : "order-last border-t border-line")}>
      {expanded ? "Collapse table" : "Show full table"}
      <ChevronDownIcon className={expanded ? "h-4 w-4 rotate-180" : "h-4 w-4"} aria-hidden="true" />
    </button>}
    {rows.map((field) => <RecordField key={field.name} field={field} overview={overview} foreignKey={foreignKeys.has(field.name)} />)}
  </div>;
}

const recordTypes = { record: RecordNode };

function relationshipLabel(edge, byId) {
  return byId.get(edge.from_entity_id).name + "." + edge.from_field + " → " +
    byId.get(edge.to_entity_id).name + "." + edge.to_field;
}

function ModelExplorer({ value, byId, toolbarTarget }) {
  const [selection, select] = useState(null);
  const activeId = selection?.entity_id;
  const relation = selection?.relationship_id ? selection : null;
  const [expanded, setExpanded] = useState(() => new Set());
  const toggle = useCallback((id) => setExpanded((current) => {
    const next = new Set(current);
    if (!next.delete(id)) next.add(id);
    return next;
  }), []);
  const graph = useMemo(() => entityGraph(value, expanded), [value, expanded]);
  const nodes = useMemo(() => graph.nodes.map((node) => ({
    ...node, data: { ...node.data, toggle, select, active: node.id === activeId },
  })), [graph, toggle, activeId]);
  const edges = graph.edges.map((item) => {
    const { edge } = item.data;
    const lit = activeId ? item.source === activeId || item.target === activeId : relation === edge;
    const label = relationshipLabel(edge, byId) + " · " + titleizeKey(edge.cardinality) +
      (edge.status === "proposed" ? " · Proposed" : "");
    return { ...item, ariaLabel: label, zIndex: lit ? 4 : 0,
      data: { ...item.data, label, lit, crowded: graph.edges.length > 10, dimmed: selection && !lit, selected: relation === edge,
        cardinality: edge.cardinality, fromMinimum: edge.from_minimum, toMinimum: edge.to_minimum,
        proposed: edge.status === "proposed" } };
  });
  const count = activeId ? edges.filter((edge) => edge.data.lit).length : edges.length;
  const contracts = nodes.filter((node) => node.data.kind !== "record").length;
  const connections = count + (count === 1 ? " relationship" : " relationships");
  return <DiagramWorkspace title="ER diagram" toolbarTarget={toolbarTarget} canvasClassName="flex flex-col overflow-auto">
    <ERDCanvas nodes={nodes} edges={edges} onRelation={select} autoFit={nodes.length <= 4 || !expanded.size} />
    {/* Reserve three mobile lines so a relationship label doesn't shift the canvas. */}
    <p role="status" className="box-content min-h-[3lh] shrink-0 border-t border-line px-3 py-2 text-xs text-ink-2 [overflow-wrap:anywhere] sm:min-h-[1lh]">
      {activeId ? selection.name + " · " + connections + " · Select the table again to clear."
        : relation ? relationshipLabel(relation, byId) + " · " + titleizeKey(relation.cardinality) + " · " + titleizeKey(relation.status)
        : (contracts ? nodes.length + " entities · " + contracts + " contracts" : nodes.length + (nodes.length === 1 ? " table" : " tables")) + " · " + connections +
          (edges.length ? " · Select a table to highlight connections or a line to see the linked fields." : "")}
    </p>
  </DiagramWorkspace>;
}

function ModelConstraints({ entities }) {
  const rules = entities.flatMap((entity) => (entity.unique_rules ?? []).map((rule) => ({ ...rule, name: entity.name })));
  const contracts = entities.filter((entity) => entityKind(entity) !== "record");
  if (!rules.length && !contracts.length) return null;
  return <section className="card space-y-3 px-5 py-5 sm:px-6">
    {rules.length > 0 && <>
      <h3 className="type-section-title">Uniqueness rules</h3>
      <ul className="list-disc space-y-2 pl-5 text-sm text-ink-2">{rules.map((rule, index) =>
        <li key={index}><strong>{rule.name}</strong> · {rule.fields.join(" + ")} must be unique{rule.condition && " when " + rule.condition}.</li>)}</ul>
    </>}
    {contracts.length > 0 && <>
      <h3 className="type-section-title">Requests and exports</h3>
      <p className="text-sm text-ink-2">These describe data entering or leaving the application. They do not represent stored tables.</p>
      <ul className="list-disc space-y-2 pl-5 text-sm text-ink-2">{contracts.map((e) =>
        <li key={e.entity_id}><strong>{e.name}</strong> · {e.purpose}</li>)}</ul>
    </>}
  </section>;
}

export function SavedEntityDiagram({ value }) {
  const [tab, setTab] = useState("diagram");
  const [toolbarTarget, setToolbarTarget] = useState(null);
  const tabsId = useId();
  const recovery = value.recovery_records ?? [];
  const tabs = [{ id: "diagram", label: "ER diagram" }];
  if (recovery.length) tabs.push({ id: "recovery", label: "Workflow recovery" });
  tabs.push({ id: "notes", label: "Model notes" });
  const { entities } = value;
  const byId = new Map(entities.map((entity) => [entity.entity_id, entity]));
  return (
    <section aria-label="Entity relationship diagram" className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex min-w-0 shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line">
        <div className="flex min-w-0 gap-1 overflow-x-auto overflow-y-hidden" role="tablist" aria-label="Entity model views"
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
        <div className="flex min-w-0 flex-wrap items-center gap-2 pb-2">
          <div ref={setToolbarTarget} className="empty:hidden" />
          <LifecycleActions />
        </div>
      </div>
      {tabs.filter((item) => item.id !== tab).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
      <div id={`${tabsId}-panel-${tab}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${tab}`} tabIndex={-1}
        className={tab === "diagram" ? "flex min-h-0 flex-1 flex-col" : "min-h-0 flex-1 overflow-y-auto [overflow-wrap:anywhere]"}>
        {tab === "diagram" ? entities.length ? <ModelExplorer value={value} byId={byId} toolbarTarget={toolbarTarget} />
          : <p className="card p-5 text-sm leading-7 text-ink-2">{value.design_rationale || "—"}</p> : tab === "recovery" ? (
          <div className="card overflow-x-auto">
            <table className="w-full text-left text-sm text-ink-2">
              <caption className="sr-only">Workflow state and restart behavior by entity</caption>
              <thead className="border-b border-line text-ink"><tr>
                {["Entity", "Recovery key", "Resume trigger", "Restart and replay behavior"].map((heading) =>
                  <th key={heading} scope="col" className="px-4 py-3">{heading}</th>)}
              </tr></thead>
              <tbody>{recovery.map((record) => (
                <tr key={record.entity_id} className="border-b border-line align-top last:border-b-0">
                  <th scope="row" className="px-4 py-3">{byId.get(record.entity_id)?.name ?? record.entity_id}</th>
                  <td className="px-4 py-3 font-mono">{record.identity_fields.join(", ")}</td>
                  <td className="px-4 py-3">{record.resume_trigger}</td>
                  <td className="px-4 py-3">{record.recovery_rule}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        ) : (
          <div className="mx-auto w-full min-w-0 max-w-[900px] space-y-4 pb-1">
            <section className="card px-5 py-5 sm:px-6"><h3 className="type-section-title mb-3">Design rationale</h3><p className="whitespace-pre-wrap text-[14px] leading-7 text-ink-2">{value.design_rationale || "—"}</p></section>
            <ModelConstraints entities={entities} />
            <section className="card px-5 py-5 sm:px-6"><h3 className="type-section-title mb-3">Data controls</h3>
              {value.data_controls?.length ? <ul className="m-0 list-disc space-y-3 pl-5 text-[14px] leading-7 text-ink-2">{value.data_controls.map((item, index) => <li key={index} className="whitespace-pre-wrap">{item}</li>)}</ul> : <p className="text-[14px] text-ink-3">—</p>}
            </section>
          </div>
        )}
      </div>
    </section>
  );
}
