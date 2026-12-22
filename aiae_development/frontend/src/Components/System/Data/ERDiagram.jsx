import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  ListBulletIcon,
  ArrowsPointingOutIcon,
  CursorArrowRaysIcon,
  KeyIcon,
  LinkIcon,
  MapIcon,
  MegaphoneIcon,
  RectangleGroupIcon,
  ShieldCheckIcon,
  SpeakerWaveIcon,
  Squares2X2Icon,
  UserIcon,
  ArrowLeftIcon,
  TableCellsIcon,
} from "@heroicons/react/24/outline";
import {
  Background,
  BackgroundVariant,
  BaseEdge,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  getSmoothStepPath,
  useReactFlow,
  useStore,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import DiagramControls from "../../../util/DiagramControls";
import DiagramWorkspace from "../../../util/DiagramWorkspace";
import Loader from "../../../util/Loader";
import Drawer from "../../../util/Drawer";
import { titleizeKey } from "../../../features/systems/systemMappers";
import {
  dataModel,
  mappingRequirements,
  modelGate,
} from "../../../data/mockData";
import { flowProgress, mappingProgress, modelProgress } from "./dataProgress";
import { fieldOrigin } from "./modelOrigin";
import PageHeader from "../../Layout/PageHeader";
import LifecycleActions from "../Lifecycle/LifecycleActions";

const ICON = { strokeWidth: 1.75 };

const PRO = { hideAttribution: true };

const TABLE_ICON = {
  user: UserIcon,
  shield: ShieldCheckIcon,
  route: RectangleGroupIcon,
  message: SpeakerWaveIcon,
  target: CursorArrowRaysIcon,
  handoff: ArrowRightIcon,
  megaphone: MegaphoneIcon,
  document: Squares2X2Icon,
  table: TableCellsIcon,
};

const modelledSystems = new Set();

const NODE_W = 236;

const LAYOUT = {
  priority_score: { x: 0, y: 0 },
  campaign: { x: 0, y: 262 },
  sales_handoff: { x: 0, y: 404 },
  lead: { x: 340, y: 180 },
  consent: { x: 680, y: 0 },
  journey_assignment: { x: 680, y: 322 },
  message_event: { x: 680, y: 524 },
};

function TableNode({ data }) {
  const Icon = TABLE_ICON[data.icon] ?? Squares2X2Icon;

  return (
    <div
      className={`overflow-hidden rounded-card border bg-surface shadow-xs transition-all duration-150 ${
        data.lit ? "border-blue-500 shadow-md" : "border-line"
      }`}
      style={{ width: data.width ?? NODE_W, opacity: data.dimmed ? 0.3 : 1 }}
    >
      <header className="flex items-center gap-2 border-b border-line bg-n-50 px-3 py-2.5">
        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-success-50 text-success-700">
          <Icon className="h-3.5 w-3.5" {...ICON} />
        </span>
        <span className="min-w-0 flex-1 truncate text-[13px] leading-5 font-semibold text-ink">
          {data.title}
        </span>
      </header>

      <ul className="m-0 flex list-none flex-col p-0">
        {data.fields.map((field) => (
          <li
            key={field.id}
            role="button"
            tabIndex={0}
            aria-pressed={data.selected === field.id}
            aria-label={`${data.title}, ${field.label}${data.saved ? ", show field details" : ": show where its value comes from"}`}
            onClick={(event) => {
              event.stopPropagation();
              data.onField(data.id, field.id);
            }}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                data.onField(data.id, field.id);
              }
            }}
            className={`nodrag nopan relative flex h-[30px] cursor-pointer items-center gap-1.5 border-b border-line px-3 text-[12px] transition-colors duration-150 last:border-b-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ai-600 ${
              data.selected === field.id ? "bg-blue-25" : "hover:bg-n-25"
            }`}
          >
            <Handle
              type="target"
              position={Position.Left}
              id={field.id}
              className="!h-1.5 !w-1.5 !border-0 !bg-transparent"
            />

            {field.pk && (
              <KeyIcon
                className="h-3 w-3 shrink-0 text-warning-600"
                title="Primary key"
                aria-label="Primary key"
                {...ICON}
              />
            )}
            {field.fk && (
              <LinkIcon
                className="h-3 w-3 shrink-0 text-warning-600"
                title="Link to another record"
                aria-label="Link to another record"
                {...ICON}
              />
            )}

            <span className="min-w-0 flex-1 truncate text-ink">
              {data.technical && !data.saved ? field.id : field.label}
            </span>

            {data.flags?.[field.id] && (
              <span
                className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                  data.flags[field.id] === "none" ? "bg-warning-500" : "bg-n-400"
                }`}
                title={
                  data.flags[field.id] === "none"
                    ? "No source yet"
                    : "Held: no source, reason recorded"
                }
                aria-hidden="true"
              />
            )}

            {data.technical && (
              <span className="max-w-[7.5rem] shrink-0 truncate font-mono text-[11px] text-ink-3"
                title={field.type}>
                {field.type}
              </span>
            )}

            {field.pii && (
              <span className="shrink-0 text-ink-3" title="Personal data">
                <svg
                  viewBox="0 0 16 16"
                  className="h-2.5 w-2.5"
                  fill="currentColor"
                  aria-label="Personal data"
                >
                  <path d="M8 1a3 3 0 0 0-3 3v2H4.5A1.5 1.5 0 0 0 3 7.5v6A1.5 1.5 0 0 0 4.5 15h7a1.5 1.5 0 0 0 1.5-1.5v-6A1.5 1.5 0 0 0 11.5 6H11V4a3 3 0 0 0-3-3Zm0 1.5A1.5 1.5 0 0 1 9.5 4v2h-3V4A1.5 1.5 0 0 1 8 2.5Z" />
                </svg>
              </span>
            )}

            <Handle
              type="source"
              position={Position.Right}
              id={field.id}
              className="!h-1.5 !w-1.5 !border-0 !bg-transparent"
            />
            {data.saved && <>
              <Handle type="source" position={Position.Left} id={`left:${field.id}`}
                className="!h-1.5 !w-1.5 !border-0 !bg-transparent" />
              <Handle type="target" position={Position.Right} id={`right:${field.id}`}
                className="!h-1.5 !w-1.5 !border-0 !bg-transparent" />
            </>}
          </li>
        ))}
      </ul>
    </div>
  );
}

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
  const [smoothPath] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: data.cardinality ? 7 : 0,
    offset: data.offset ?? 20,
  });

  const path = data.sameColumn
    ? `M ${sourceX} ${sourceY} H ${sourceX + data.offset} V ${targetY} H ${targetX}`
    : smoothPath;

  if (data.cardinality) {
    const fromMany = data.cardinality === "many_to_many";
    const toMany = data.cardinality !== "one_to_one";
    const marks = (x, y, direction, many, minimum) => {
      if (data.cardinality === "unknown" || minimum == null) return null;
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
    return <g className={data.lit ? "text-ai-700" : "text-ink-3"}>
      <BaseEdge id={id} path={path} style={{
        stroke: "currentColor", strokeWidth: data.lit ? 2 : 1.35, strokeDasharray: data.proposed ? "4 3" : undefined,
      }} />
      {marks(sourceX, sourceY, sourcePosition === Position.Left ? -1 : 1, fromMany, data.fromMinimum)}
      {marks(targetX, targetY, targetPosition === Position.Right ? 1 : -1, toMany, data.toMinimum)}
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

const nodeTypes = { table: TableNode };
const edgeTypes = { relation: RelationEdge };

/**
 * The schema canvas, drawn once and reused.
 *
 * The page gives it a fixed height it fits inside; the fullscreen dialog gives
 * it the height of the dialog instead, so both show the same graph rather than
 * the modal being a second, separately kept copy of it.
 */
/* The whole schema is framed again once the canvas has its real size. A canvas
   that has just opened, such as the full-screen dialog, is measured before it has
   finished laying out, and framing it then leaves the diagram cropped. */
function FitWhenSettled({ minimumZoom = 0.1, maximumZoom = 1.5 }) {
  const { fitView } = useReactFlow();
  const pane = useStore((state) => state.domNode);

  useEffect(() => {
    const fit = () => fitView({ padding: 0.1, minZoom: minimumZoom, maxZoom: maximumZoom });
    fit();

    // Follow the canvas's real size rather than guessing how long a dialog
    // takes to open: every time it changes, the whole schema is framed again.
    const watcher = pane ? new ResizeObserver(fit) : null;
    watcher?.observe(pane);

    return () => watcher?.disconnect();
  }, [fitView, maximumZoom, minimumZoom, pane]);

  return null;
}

/** The key to the schema symbols, placed by whoever is showing it. */
function ERDLegend({ className = "", personalData = true }) {
  return (
    <ul
      className={`m-0 pointer-events-none flex list-none flex-wrap items-center gap-x-4 gap-y-1.5 text-[12px] text-ink-2 ${className}`}
    >
      <li className="flex items-center gap-1.5">
        <KeyIcon className="h-3.5 w-3.5 text-warning-600" {...ICON} />
        Key
      </li>
      <li className="flex items-center gap-1.5">
        <LinkIcon className="h-3.5 w-3.5 text-warning-600" {...ICON} />
        Link to another record
      </li>
      {personalData && <li className="flex items-center gap-1.5">
        <span className="text-ink-3">
          <svg
            viewBox="0 0 16 16"
            className="h-3 w-3"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M8 1a3 3 0 0 0-3 3v2H4.5A1.5 1.5 0 0 0 3 7.5v6A1.5 1.5 0 0 0 4.5 15h7a1.5 1.5 0 0 0 1.5-1.5v-6A1.5 1.5 0 0 0 11.5 6H11V4a3 3 0 0 0-3-3Zm0 1.5A1.5 1.5 0 0 1 9.5 4v2h-3V4A1.5 1.5 0 0 1 8 2.5Z" />
          </svg>
        </span>
        Personal data
      </li>}
      <li className="flex items-center gap-1.5">
        <svg width="26" height="12" aria-hidden="true">
          <path
            d="M25 6 H12 M17 2 L12 6 L17 10"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.25"
          />
        </svg>
        Many
      </li>
    </ul>
  );
}

/**
 * The schema canvas, drawn once and reused.
 *
 * The page gives it a fixed height it fits inside; the full screen dialog gives
 * it a height of its own and carries the key and the zoom control in its
 * footer, so both show the same graph rather than the modal being a second,
 * separately kept copy of it.
 */
function ERDCanvas({
  nodes,
  edges,
  nodeTypes,
  onLit,
  provider = true,
  controls = true,
  legend = false,
  minimumZoom = 0.1,
  interactive = true,
  compact = false,
  height,
  className,
}) {
  const canvas = (
    <div className={className} style={height ? { height } : undefined}>
      <ReactFlow
        nodes={nodes}
        nodeTypes={nodeTypes}
        edges={edges}
        edgeTypes={edgeTypes}
        onNodeMouseEnter={(_, node) => onLit(node.id)}
        onNodeMouseLeave={() => onLit(null)}
        onPaneClick={() => onLit(null)}
        fitView
        fitViewOptions={{ padding: 0.1, minZoom: minimumZoom, maxZoom: compact ? 0.85 : 1 }}
        minZoom={0.1}
        maxZoom={1.5}
        proOptions={PRO}
        nodesConnectable={interactive}
        nodesDraggable={interactive}
        zoomOnScroll={interactive}
        panOnDrag={!compact}
        zoomOnPinch={!compact}
        className={compact ? "bg-transparent [&_.react-flow__pane]:touch-pan-y" : "bg-transparent"}
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={18}
          size={1.5}
          color="var(--border)"
        />
        <FitWhenSettled minimumZoom={minimumZoom} maximumZoom={compact ? 0.85 : interactive ? 1.5 : 1} />
      </ReactFlow>

      {controls && (
        <div className="absolute right-4 bottom-4">
          <DiagramControls />
        </div>
      )}

      {legend && (
        <ERDLegend personalData={interactive} className="border-t border-line bg-surface px-4 py-2.5 md:absolute md:bottom-4 md:left-4 md:rounded-ctl md:border md:px-3 md:py-2 md:shadow-xs" />
      )}
    </div>
  );

  return provider ? <ReactFlowProvider>{canvas}</ReactFlowProvider> : canvas;
}

/** A column, opened: its type, its keys, and where its value comes from. */
function FieldDetail({ entity, field, origin, onClose }) {
  const requirements = mappingRequirements[entity.id] ?? [];
  const tone =
    origin.kind === "mapped"
      ? "success"
      : origin.kind === "none"
        ? "warning"
        : origin.kind === "held"
          ? "info"
          : null;
  const toneLabel = {
    mapped: "Mapped",
    none: "No source",
    held: "Held",
  }[origin.kind];

  return (
    <aside
      aria-label="Column details"
      className="absolute inset-y-0 right-0 z-10 w-[340px] max-w-full overflow-y-auto border-l border-line bg-surface/95 shadow-lg backdrop-blur-sm"
    >
      <header className="flex items-start gap-2 border-b border-line px-4 py-3">
        <div className="min-w-0 flex-1">
          <p className="text-[14px] leading-5 font-semibold text-ink">
            {entity.title} · {field.label}
          </p>
          <p className="font-mono text-[12px] leading-4 text-ink-3">
            {entity.id}.{field.id}
          </p>
        </div>
        <button type="button" onClick={onClose} className="link shrink-0 text-[12px]">
          Close
        </button>
      </header>

      <dl className="m-0 flex flex-col gap-3 px-4 py-4 [&>div>dd]:m-0">
        <div>
          <dt className="eyebrow">Type</dt>
          <dd className="mt-0.5 font-mono text-[13px] leading-5 text-ink">{field.type}</dd>
        </div>
        <div>
          <dt className="eyebrow">Key</dt>
          <dd className="mt-0.5 text-[13px] leading-5 text-ink">
            {field.pk ? "Primary key" : field.fk ? `Links to ${field.fk}` : "Not a key"}
          </dd>
        </div>
        <div>
          <dt className="eyebrow">Personal data</dt>
          <dd className="mt-0.5 text-[13px] leading-5 text-ink">
            {field.pii
              ? "Yes. This field contains personal data."
              : "No"}
          </dd>
        </div>
        <div>
          <dt className="eyebrow">Where the value comes from</dt>
          <dd className="mt-1 text-[13px] leading-5 text-ink-2">
            {tone && (
              <span className="tag mb-1.5" data-tone={tone}>
                {toneLabel}
              </span>
            )}
            <span className="block">{origin.text}</span>
          </dd>
        </div>
        {requirements.length > 0 && (
          <div>
            <dt className="eyebrow">Serves</dt>
            <dd className="mt-1 flex flex-wrap gap-1.5">
              {requirements.map((id) => (
                <span
                  key={id}
                  className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[12px] leading-4 font-medium text-ink-2"
                >
                  {id}
                </span>
              ))}
            </dd>
          </div>
        )}
      </dl>
    </aside>
  );
}

const SAVED_TABLE_WIDTH = 270;

function savedEntityPositions(entities, relationships, compact) {
  const counts = new Map(entities.map((entity) => [entity.entity_id, 0]));
  for (const relation of relationships) {
    for (const id of [relation.from_entity_id, relation.to_entity_id]) {
      counts.set(id, (counts.get(id) ?? 0) + 1);
    }
  }
  const columnCount = Math.min(compact ? 1 : 3, entities.length);
  const columns = Array.from({ length: columnCount }, () => []);
  const heights = columns.map(() => 0);
  const ranked = [...entities].sort((a, b) => counts.get(b.entity_id) - counts.get(a.entity_id));
  const center = Math.floor(columnCount / 2);
  for (const entity of ranked) {
    const column = heights.every((height) => height === 0) ? center : heights.indexOf(Math.min(...heights));
    columns[column].push(entity);
    heights[column] += 88 + entity.fields.length * 30;
  }
  return new Map(columns.flatMap((items, index) => {
    let y = (Math.max(...heights) - heights[index]) / 2;
    return items.map((entity) => {
      const position = { x: index * (SAVED_TABLE_WIDTH + 104), y };
      y += 88 + entity.fields.length * 30;
      return [entity.entity_id, position];
    });
  }));
}

export function SavedEntityDiagram({ value }) {
  const [tab, setTab] = useState("diagram");
  const tabsId = useId();
  const recovery = value.recovery_records ?? [];
  const tabs = [{ id: "diagram", label: "ER diagram" }];
  if (recovery.length) tabs.push({ id: "recovery", label: "Workflow recovery" });
  tabs.push({ id: "notes", label: "Model notes" });
  const [selected, setSelected] = useState(null);
  const [lit, setLit] = useState(null);
  const [compact, setCompact] = useState(() => matchMedia("(max-width: 639px)").matches);
  useEffect(() => {
    const media = matchMedia("(max-width: 639px)");
    const update = () => setCompact(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  const pickField = (entity, field) => setSelected({ entity, field });
  const selectTab = (id) => { setSelected(null); setLit(null); setTab(id); };
  const { entities, relationships } = value;
  const positions = savedEntityPositions(entities, relationships, compact);
  const byId = new Map(entities.map((entity) => [entity.entity_id, entity]));
  const entity = byId.get(selected?.entity);
  const field = entity?.fields.find(({ name }) => name === selected?.field);
  const relationName = (edge) =>
    `${byId.get(edge.from_entity_id)?.name}.${edge.from_field} to ${byId.get(edge.to_entity_id)?.name}.${edge.to_field}`;
  const connected = (id, name) => relationships.filter((edge) =>
    (edge.from_entity_id === id && edge.from_field === name) || (edge.to_entity_id === id && edge.to_field === name));
  const nodes = entities.map(({ entity_id: id, name, fields }) => ({
    id,
    type: "table",
    position: positions.get(id),
    data: {
      id, title: name, icon: "table", width: SAVED_TABLE_WIDTH, technical: true, saved: true,
      lit: id === lit, onField: pickField, selected: selected?.entity === id ? selected.field : undefined,
      fields: fields.map((column) => ({
        id: column.name, label: column.name, type: column.data_type, pk: column.primary_key,
        fk: !column.primary_key && connected(id, column.name).some((edge) => {
          if (edge.status === "proposed") return false;
          const peer = edge.from_entity_id === id ? [edge.to_entity_id, edge.to_field] : [edge.from_entity_id, edge.from_field];
          const peerFields = byId.get(peer[0])?.fields ?? [];
          const singlePrimary = peerFields.filter((item) => item.primary_key).length === 1;
          return peerFields.some((item) => item.name === peer[1] && (item.unique || (item.primary_key && singlePrimary)));
        }),
      })),
    },
  }));
  const lanes = new Map();
  const edges = relationships.flatMap((edge) => {
    const sourceX = positions.get(edge.from_entity_id)?.x;
    const targetX = positions.get(edge.to_entity_id)?.x;
    if (sourceX === undefined || targetX === undefined) return [];
    const sameColumn = sourceX === targetX;
    const lane = `${sourceX}:${targetX}`;
    const count = lanes.get(lane) ?? 0;
    lanes.set(lane, count + 1);
    const label = `${relationName(edge)} · ${titleizeKey(edge.cardinality)}${edge.status === "proposed" ? " · Proposed" : ""}`;
    return [{
      id: edge.relationship_id, type: "relation", source: edge.from_entity_id, target: edge.to_entity_id,
      sourceHandle: sourceX > targetX ? `left:${edge.from_field}` : edge.from_field,
      targetHandle: sourceX >= targetX ? `right:${edge.to_field}` : edge.to_field,
      ariaLabel: label,
      data: {
        label, cardinality: edge.cardinality, sameColumn, offset: 24 + (count % 7) * 7,
        fromMinimum: edge.from_minimum, toMinimum: edge.to_minimum,
        proposed: edge.status === "proposed", lit: edge.from_entity_id === lit || edge.to_entity_id === lit,
      },
    }];
  });
  return (
    <section aria-label="Entity relationship diagram" className="flex min-h-0 flex-1 flex-col gap-3">
      <div className="flex min-w-0 shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line">
        <div className="flex min-w-0 gap-1 overflow-x-auto overflow-y-hidden" role="tablist" aria-label="Entity model views"
          onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
            const index = tabs.findIndex((item) => item.id === tab);
            const next = event.key === "Home" ? 0 : event.key === "End" ? tabs.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + tabs.length) % tabs.length;
            event.preventDefault();
            selectTab(tabs[next].id);
            event.currentTarget.querySelectorAll('[role="tab"]')[next]?.focus();
          }}>
          {tabs.map((item) => <button key={item.id} id={`${tabsId}-tab-${item.id}`} type="button" role="tab"
            aria-selected={tab === item.id} aria-controls={`${tabsId}-panel-${item.id}`} tabIndex={tab === item.id ? 0 : -1}
            onClick={() => selectTab(item.id)}
            className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors sm:py-2.5 ${tab === item.id ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"}`}>
            {item.label}
          </button>)}
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-2 pb-2"><LifecycleActions /></div>
      </div>
      {tabs.filter((item) => item.id !== tab).map((item) => <div key={item.id} id={`${tabsId}-panel-${item.id}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${item.id}`} hidden />)}
      <div id={`${tabsId}-panel-${tab}`} role="tabpanel" aria-labelledby={`${tabsId}-tab-${tab}`} tabIndex={-1}
        className={tab === "diagram" ? "flex min-h-0 flex-1 flex-col" : "min-h-0 flex-1 overflow-y-auto [overflow-wrap:anywhere]"}>
        {tab === "diagram" ? entities.length ? <DiagramWorkspace title="ER diagram" canvasClassName="flex flex-col overflow-hidden">
          <ERDCanvas key={compact ? "stacked" : "columns"} nodes={nodes} edges={edges} nodeTypes={nodeTypes} onLit={setLit}
          minimumZoom={0.72} legend interactive={false} compact={compact}
          className="relative min-h-[220px] flex-1 overflow-hidden" />
        </DiagramWorkspace> : <p className="card p-5 text-sm leading-7 text-ink-2">{value.design_rationale || "—"}</p> : tab === "recovery" ? (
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
            <section className="card px-5 py-5 sm:px-6"><h3 className="type-section-title mb-3">Data controls</h3>
              {value.data_controls?.length ? <ul className="m-0 list-disc space-y-3 pl-5 text-[14px] leading-7 text-ink-2">{value.data_controls.map((item, index) => <li key={index} className="whitespace-pre-wrap">{item}</li>)}</ul> : <p className="text-[14px] text-ink-3">—</p>}
            </section>
          </div>
        )}
      </div>
      {field && <Drawer title={field.name} description={entity.name} onClose={() => setSelected(null)}>
        <p className="text-sm leading-6">{field.rationale}</p>
        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm">
          {[["Data type", field.data_type], ["Primary key", field.primary_key ? "Yes" : "No"],
            ["Required", field.required == null ? "Unknown" : field.required ? "Yes" : "No"], ["Unique", field.unique ? "Yes" : "No"],
            ["Classification", titleizeKey(field.data_classification)], ["Evidence", titleizeKey(field.evidence_status)]].map(([label, item]) =>
            <div key={label}><dt className="hint">{label}</dt><dd className="mt-1 font-medium">{item}</dd></div>
          )}
        </dl>
        {connected(entity.entity_id, field.name).length > 0 && <section className="mt-5 border-t border-line pt-4">
          <h3 className="text-sm font-semibold">Relationships</h3>
          <ul className="mt-2 space-y-2 text-sm">{connected(entity.entity_id, field.name).map((edge) =>
            <li key={edge.relationship_id} className="rounded-ctl border border-line p-3">
              <p className="break-words font-medium">{relationName(edge)}</p>
              <p className="hint">{titleizeKey(edge.cardinality)} · {titleizeKey(edge.status)}</p>
              {edge.rationale && <p className="mt-1 leading-5 text-ink-2">{edge.rationale}</p>}
            </li>
          )}</ul>
        </section>}
        {[["Field mappings", field.mapping_ids], ["Source references", field.source_references]].map(([label, items]) =>
          items?.length > 0 && <section key={label} className="mt-5 border-t border-line pt-4">
            <h3 className="text-sm font-semibold">{label}</h3>
            <ul className="ml-5 mt-1 list-disc space-y-1 break-words text-sm text-ink-2">{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
          </section>
        )}
      </Drawer>}
    </section>
  );
}

const cardinality = { "many-one": "Many to one", "zero-one": "Zero or one" };
const titleOf = (id) => dataModel.entities.find((entity) => entity.id === id)?.title ?? id;

export default function ERDiagram({
  system,
  onRequestChanges,
  onContinueToDesign,
}) {
  const location = useLocation();

  const modelState = modelProgress.use(system.id);
  const flowApproved = Boolean(flowProgress.use(system.id).approved);
  const mappingDecisions = mappingProgress.use(system.id).decisions;
  const decisions = useMemo(() => mappingDecisions ?? {}, [mappingDecisions]);
  const approved = Boolean(modelState.approved);
  const [drawing, setDrawing] = useState(
    () => location.state?.startErd === true && !modelledSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [technical, setTechnical] = useState(false);
  const [view, setView] = useState("diagram");
  const [lit, setLit] = useState(null);
  const [fullScreen, setFullScreen] = useState(false);
  const [selected, setSelected] = useState(null);

  useEffect(() => {
    if (!drawing) return undefined;

    const total = dataModel.prepareSteps.length;
    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, total)),
      620,
    );
    const done = setTimeout(
      () => {
        modelledSystems.add(system.id);
        setDrawing(false);
      },
      620 * (total + 1),
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [drawing, system.id]);

  useEffect(() => {
    if (!fullScreen) return undefined;
    const escape = (event) => event.key === "Escape" && setFullScreen(false);
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", escape);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", escape);
    };
}, [fullScreen]);

  /* Where each column's value comes from, read from the approved mapping. */
  const origins = useMemo(() => {
    const map = {};
    dataModel.entities.forEach((entity) => {
      entity.fields.forEach((field) => {
        map[`${entity.id}.${field.id}`] = fieldOrigin(entity.id, field, decisions);
      });
    });
    return map;
  }, [decisions]);

  const pickField = useCallback(
    (entityId, fieldId) =>
      setSelected((current) =>
        current?.entity === entityId && current?.field === fieldId
          ? null
          : { entity: entityId, field: fieldId },
      ),
    [],
  );

  const { nodes, edges } = useMemo(() => {
    const connected = new Set();

    if (lit) {
      dataModel.relations.forEach((relation) => {
        if (relation.from.startsWith(`${lit}.`))
          connected.add(relation.to.split(".")[0]);
        if (relation.to.startsWith(`${lit}.`))
          connected.add(relation.from.split(".")[0]);
      });
    }

    const touched = lit ? new Set([lit, ...connected]) : null;

    return {
      nodes: dataModel.entities.map((entity) => ({
        id: entity.id,
        type: "table",
        position: LAYOUT[entity.id] ?? { x: 0, y: 0 },
        data: {
          ...entity,
          technical,
          onField: pickField,
          selected: selected?.entity === entity.id ? selected.field : null,
          flags: Object.fromEntries(
            entity.fields
              .map((field) => [field.id, origins[`${entity.id}.${field.id}`].kind])
              .filter(([, kind]) => kind === "none" || kind === "held"),
          ),
          lit: touched?.has(entity.id) ?? false,
          dimmed: touched ? !touched.has(entity.id) : false,
        },
      })),
      edges: dataModel.relations.map((relation, index) => ({
        id: `rel-${index}`,
        source: relation.from.split(".")[0],
        sourceHandle: relation.from.split(".")[1],
        target: relation.to.split(".")[0],
        targetHandle: relation.to.split(".")[1],
        type: "relation",
        data: {
          label: relation.label,
          many: relation.card === "many-one",
          lit: touched
            ? touched.has(relation.from.split(".")[0]) &&
              touched.has(relation.to.split(".")[0])
            : false,
        },
      })),
    };
  }, [lit, technical, selected, origins, pickField]);

  const noSource = Object.values(origins).filter((origin) => origin.kind === "none").length;
  const blockers = [
    !flowApproved && "Approve Data flow before approving the data model.",
    noSource > 0 && `${noSource} ${noSource === 1 ? "column has" : "columns have"} no source and no recorded decision.`,
  ].filter(Boolean);

  const selectedEntity = selected
    ? dataModel.entities.find((entity) => entity.id === selected.entity)
    : null;
  const selectedField = selectedEntity?.fields.find((field) => field.id === selected.field);

  const writeModel = (change) =>
    modelProgress.write(system.id, (current) => change(current));

  const approve = () => {
    if (approved || blockers.length > 0) return;
    const signer = modelGate.signers[0];
    if (!signer) return;

    writeModel((current) => ({
      ...current,
      signoffs: {
        ...(current.signoffs ?? {}),
        [signer.id]: { at: new Date().toISOString() },
      },
      approved: true,
    }));
  };

  if (drawing) {
    return (
      <Loader
        title="Generating Entity Relationship Diagram (ERD) in progress"
        subtitle="Synthesizing relational schema, primary & foreign keys, table cardinality, and field provenance."
        lines={dataModel.prepareSteps}
        current={step}
        agent={{
          title: "Data Model agent",
          icon: MapIcon,
          desc: "Validates foreign key relationships, personal data (PII) tags, and relational integrity",
        }}
      />
    );
  }

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <PageHeader
          eyebrow="Data Design · Phase 3"
          title="Entity Relationship Diagram (ERD) & Data Model"
          subtitle="The tables that hold a lead's data, how they link, and where every column's value comes from. Open a column in the diagram to see its source."
          stats={[
            { label: "Tables", value: dataModel.entities.length },
            { label: "Relations", value: dataModel.relations.length },
          ]}
          approvalStatus={approved ? "approved" : "in-review"}
          approvalLabel={approved ? "Approved" : "In Review"}
        />

        <nav aria-label="Data model view" className="flex flex-wrap gap-1 border-b border-line px-4 sm:px-6">
          {[
            { id: "diagram", label: "ER Diagram", icon: MapIcon },
            { id: "details", label: "Tables & relationships", icon: ListBulletIcon },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              aria-pressed={view === id}
              onClick={() => {
                setView(id);
                setSelected(null);
                setLit(null);
              }}
              className={`flex min-h-11 items-center gap-2 border-b-2 px-3 text-[13px] font-medium transition-colors ${
                view === id ? "border-primary text-primary-ink" : "border-transparent text-ink-2 hover:text-primary-ink"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              {label}
            </button>
          ))}
        </nav>

        {view === "diagram" ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
              <div className="min-w-0">
                <h3 className="flex flex-wrap items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
                  Entity Relationship Diagram (ERD)
                  <span className="rounded-full bg-n-100 px-2 py-0.5 text-[12px] font-semibold text-ink-2 tabular-nums">
                    {dataModel.entities.length} tables
                  </span>
                </h3>
                <p className="type-subtitle mt-0.5 text-ink-3">
                  Visual schema canvas showing primary/foreign keys and table
                  relationships.
                </p>
              </div>

    <div className="flex min-w-0 flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setFullScreen(true)}
                  className="btn btn--secondary btn--sm shrink-0"
                  aria-haspopup="dialog"
                >
                  <ArrowsPointingOutIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Full screen
                </button>

                <div
                  role="group"
                  aria-label="Column names"
                  className="flex min-w-0 overflow-hidden rounded-ctl border border-line max-sm:w-full"
                >
                {[
                  [false, "Business names"],
                  [true, "Technical schema (PK/FK)"],
                ].map(([value, label]) => (
                  <button
                    key={label}
                    type="button"
                    onClick={() => setTechnical(value)}
                    aria-pressed={technical === value}
                    className={`px-3 py-2.5 text-[12px] font-medium transition-colors duration-150 max-sm:flex-1 pointer-fine:md:py-1.5 ${
                      technical === value
                        ? "bg-primary text-on-solid"
                        : "bg-surface text-ink-2 hover:bg-n-50"
                    }`}
                  >
                    {label}
                  </button>
                ))}
                </div>
              </div>
            </div>

            <div className="relative border-t border-line">
              <ERDCanvas
                nodes={nodes}
                edges={edges}
                nodeTypes={nodeTypes}
                onLit={setLit}
                legend
                className="relative h-[440px] min-w-0 overflow-hidden sm:h-[560px] lg:h-[620px]"
              />

              {selectedEntity && selectedField && (
                <FieldDetail
                  entity={selectedEntity}
                  field={selectedField}
                  origin={origins[`${selectedEntity.id}.${selectedField.id}`]}
                  onClose={() => setSelected(null)}
                />
              )}
            </div>

          </>
        ) : (
          <section aria-label="Tables and relationships" className="bg-n-25 px-4 py-5 sm:px-6">
            <div className="mb-4">
              <h3 className="type-section-title">Data model overview</h3>
              <p className="type-subtitle mt-1 text-ink-3">Review the tables, their fields and how records are connected.</p>
            </div>
            <div className="grid min-w-0 gap-4 xl:grid-cols-2">
              <section className="card min-w-0 overflow-hidden">
                <header className="flex items-center justify-between border-b border-line px-4 py-3">
                  <h4 className="text-[14px] font-semibold text-ink">Tables</h4>
                  <span className="tag">{dataModel.entities.length} tables</span>
                </header>
                <div className="divide-y divide-line">
                  {dataModel.entities.map((entity) => {
                    const Icon = TABLE_ICON[entity.icon] ?? Squares2X2Icon;
                    return (
                      <details key={entity.id} className="group px-4 py-3">
                        <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 [&::-webkit-details-marker]:hidden">
                          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-700">
                            <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
                          </span>
                          <span className="min-w-0 flex-1 text-[13px] font-medium text-ink">{entity.title}</span>
                          <span className="text-[12px] text-ink-3">{entity.fields.length} columns</span>
                          <span className="text-ink-3 transition-transform group-open:rotate-90" aria-hidden="true">›</span>
                        </summary>
                        <div className="mt-3 flex flex-wrap gap-1.5">
                          {(mappingRequirements[entity.id] ?? []).map((id) => <span key={id} className="tag">{id}</span>)}
                        </div>
                        <ul className="mt-2 divide-y divide-line rounded-ctl border border-line">
                          {entity.fields.map((field) => (
                            <li key={field.id} className="flex flex-wrap items-center gap-2 px-3 py-2 text-[12px]">
                              <span className="min-w-0 flex-1 wrap-anywhere text-ink">{field.label}</span>
                              {field.pk && <span className="tag" data-tone="warning">PK</span>}
                              {field.fk && <span className="tag" data-tone="ai">FK</span>}
                              <span className="font-mono text-ink-3">{field.type}</span>
                              {field.pii && <span className="tag">Personal data</span>}
                              {origins[`${entity.id}.${field.id}`]?.kind === "none" && <span className="tag" data-tone="warning">No source</span>}
                              {origins[`${entity.id}.${field.id}`]?.kind === "held" && <span className="tag" data-tone="info">Held</span>}
                            </li>
                          ))}
                        </ul>
                      </details>
                    );
                  })}
                </div>
              </section>
              <section className="card min-w-0 overflow-hidden">
                <header className="flex items-center justify-between border-b border-line px-4 py-3">
                  <h4 className="text-[14px] font-semibold text-ink">Relationships</h4>
                  <span className="tag">{dataModel.relations.length} relations</span>
                </header>
                <ul className="divide-y divide-line">
                  {dataModel.relations.map((relation) => {
                    const [from, fromField] = relation.from.split(".");
                    const [to, toField] = relation.to.split(".");
                    return (
                      <li key={`${relation.from}-${relation.to}`} className="px-4 py-3">
                        <div className="flex flex-wrap items-center gap-2 text-[13px] font-medium text-ink">
                          <span>{titleOf(from)}</span>
                          <ArrowRightIcon className="h-3.5 w-3.5 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
                          <span>{titleOf(to)}</span>
                          <span className="tag" data-tone="info">{cardinality[relation.card] ?? relation.card}</span>
                        </div>
                        <p className="mt-1 wrap-anywhere font-mono text-[11px] text-ink-3">{fromField} → {toField}</p>
                        <p className="mt-1 text-[12px] leading-5 text-ink-2">{relation.label}</p>
                      </li>
                    );
                  })}
                </ul>
              </section>
            </div>
          </section>
        )}

        <footer id="model-signoff" aria-label="Data model approval" className="flex flex-col gap-3 border-t border-line bg-n-25 px-4 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] font-semibold text-ink">{approved ? "Data model approved" : "Review data model"}</p>
            <p className="type-subtitle mt-0.5">{modelGate.unlocks} is next</p>
            {!approved && blockers.map((blocker) => (
              <p key={blocker} className="mt-1 text-[12px] leading-5 text-warning-700">{blocker}</p>
            ))}
          </div>
          <div className="flex flex-col gap-2 sm:flex-row lg:shrink-0">
            {approved ? (
              <button type="button" onClick={onContinueToDesign} className="btn btn--primary">
                Continue to {modelGate.unlocks}
                <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              </button>
            ) : (
              <>
                <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
                  <ChatBubbleLeftRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  Request changes
                </button>
                <button type="button" onClick={approve} disabled={blockers.length > 0 || !modelGate.signers.length} title={blockers[0]} className="btn btn--approve">
                  Approve
                </button>
              </>
            )}
          </div>
        </footer>
      </article>

      {fullScreen && (
  <div
    role="dialog"
    aria-modal="true"
    aria-label="Entity Relationship Diagram"
    className="fixed inset-0 z-[80] flex flex-col bg-page"
  >
    <header className="flex flex-wrap items-center gap-2 border-b border-line bg-surface px-4 py-3 sm:px-5">
      <button
        type="button"
        onClick={() => setFullScreen(false)}
        className="btn btn--secondary btn--sm shrink-0"
      >
        <ArrowLeftIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Back
      </button>
      <div className="min-w-0 flex-1">
        <p className="truncate text-[14px] leading-5 font-semibold text-ink">
          Entity Relationship Diagram
        </p>
        <p className="truncate text-[12px] leading-4 text-ink-3">
          Visual schema canvas showing primary/foreign keys and table
          relationships.
        </p>
      </div>
      <div
        role="group"
        aria-label="Column names"
        className="flex min-w-0 flex-wrap overflow-hidden rounded-ctl border border-line"
      >
        {[
          [false, "Business names"],
          [true, "Technical schema (PK/FK)"],
        ].map(([value, label]) => (
          <button
            key={label}
            type="button"
            onClick={() => setTechnical(value)}
            aria-pressed={technical === value}
            className={`px-3 py-1.5 text-[12px] font-medium transition-colors duration-150 ${
              technical === value
                ? "bg-primary text-on-solid"
                : "bg-surface text-ink-2 hover:bg-n-50"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      <span className="tag hidden lg:inline-flex">
        {dataModel.entities.length} tables
      </span>
      <span className="tag hidden lg:inline-flex">
        {dataModel.relations.length} relations
      </span>
    </header>

    <div className="relative min-h-0 flex-1">
    <ERDCanvas
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      onLit={setLit}
      legend
      className="relative h-full min-h-0"
    />
    {selectedEntity && selectedField && (
      <FieldDetail entity={selectedEntity} field={selectedField} origin={origins[`${selectedEntity.id}.${selectedField.id}`]} onClose={() => setSelected(null)} />
    )}
    </div>
  </div>
)}
    </div>
  );
}
