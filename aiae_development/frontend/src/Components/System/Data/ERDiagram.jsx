import { useCallback, useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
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
import Loader from "../../../util/Loader";
import {
  dataModel,
  mappingRequirements,
  modelGate,
} from "../../../data/mockData";
import { flowProgress, mappingProgress, modelProgress } from "./dataProgress";
import SignoffGate from "../SignoffGate";
import ModelProtection from "./ModelProtection";
import { fieldOrigin } from "./modelOrigin";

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
      style={{ width: NODE_W, opacity: data.dimmed ? 0.3 : 1 }}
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
            aria-label={`${data.title}, ${field.label}: show where its value comes from`}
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
            className={`nodrag nopan flex h-[30px] cursor-pointer items-center gap-1.5 border-b border-line px-3 text-[12px] transition-colors duration-150 last:border-b-0 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ai-600 ${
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
              {data.technical ? field.id : field.label}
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
              <span className="shrink-0 font-mono text-[10px] text-ink-3">
                {field.type}
              </span>
            )}

            {field.pii && (
              <span className="shrink-0 text-ink-300" title="Personal data">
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
  const [path] = getSmoothStepPath({
    sourceX,
    sourceY,
    targetX,
    targetY,
    sourcePosition,
    targetPosition,
    borderRadius: 0,
  });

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
function FitWhenSettled() {
  const { fitView } = useReactFlow();
  const pane = useStore((state) => state.domNode);

  useEffect(() => {
    const fit = () => fitView({ padding: 0.1, minZoom: 0.5 });
    fit();

    // Follow the canvas's real size rather than guessing how long a dialog
    // takes to open: every time it changes, the whole schema is framed again.
    const watcher = pane ? new ResizeObserver(fit) : null;
    watcher?.observe(pane);

    return () => watcher?.disconnect();
  }, [fitView, pane]);

  return null;
}

/** The key to the schema symbols, placed by whoever is showing it. */
function ERDLegend({ className = "" }) {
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
      <li className="flex items-center gap-1.5">
        <span className="text-ink-300">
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
      </li>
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
  className,
}) {
  const canvas = (
    <div className={className}>
      <ReactFlow
        nodes={nodes}
        nodeTypes={nodeTypes}
        edges={edges}
        edgeTypes={edgeTypes}
        onNodeMouseEnter={(_, node) => onLit(node.id)}
        onNodeMouseLeave={() => onLit(null)}
        onPaneClick={() => onLit(null)}
        fitView
        fitViewOptions={{ padding: 0.1, minZoom: 0.5 }}
        minZoom={0.3}
        maxZoom={1.5}
        proOptions={PRO}
        className="bg-transparent"
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={18}
          size={1.5}
          color="var(--border)"
        />
        <FitWhenSettled />
      </ReactFlow>

      {controls && (
        <div className="absolute right-4 bottom-4">
          <DiagramControls />
        </div>
      )}

      {legend && (
        <ERDLegend className="border-t border-line bg-surface px-4 py-2.5 md:absolute md:bottom-4 md:left-4 md:rounded-ctl md:border md:px-3 md:py-2 md:shadow-xs" />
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
              ? "Yes. It is covered by the data-protection items."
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
  const signoffs = modelState.signoffs ?? {};
  const compliance = modelState.compliance ?? null;
  const held = modelState.held ?? {};
  const [drawing, setDrawing] = useState(
    () => location.state?.startErd === true && !modelledSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [technical, setTechnical] = useState(false);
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

  const items = dataModel.protection;
  const heldCount = items.filter((item) => held[item.id]).length;
  const confirmed = compliance ? items.length - heldCount : 0;
  const protectionDone = items.every((item) => held[item.id] || compliance);
  const noSource = Object.values(origins).filter((origin) => origin.kind === "none").length;
  const heldColumns = Object.values(origins).filter((origin) => origin.kind === "held").length;

  const selectedEntity = selected
    ? dataModel.entities.find((entity) => entity.id === selected.entity)
    : null;
  const selectedField = selectedEntity?.fields.find((field) => field.id === selected.field);

  const writeModel = (change) =>
    modelProgress.write(system.id, (current) => change(current));

  const confirmCompliance = () =>
    writeModel((current) => ({
      ...current,
      compliance: { by: modelGate.compliance.name, at: Date.now() },
    }));
  const undoCompliance = () => writeModel((current) => ({ ...current, compliance: null }));
  const holdItem = (id, next) =>
    writeModel((current) => ({ ...current, held: { ...(current.held ?? {}), [id]: next } }));
  const releaseItem = (id) =>
    writeModel((current) => {
      const { [id]: removed, ...rest } = current.held ?? {};
      void removed;
      return { ...current, held: rest };
    });

  /** One owner approves. When every owner has, the model is approved and locked. */
  const sign = (roleId) =>
    writeModel((current) => {
      if (current.signoffs?.[roleId]) return current;

      const next = {
        ...(current.signoffs ?? {}),
        [roleId]: { at: new Date().toISOString() },
      };

      return {
        ...current,
        signoffs: next,
        approved: modelGate.signers.every((signer) => next[signer.id]),
      };
    });

  if (drawing) {
    return (
      <Loader
        title="Generating Entity Relationship Diagram (ERD) in progress"
        subtitle="Synthesizing relational schema, primary & foreign keys, table cardinality, and compliance controls."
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
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Data Design · Phase 3
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Entity Relationship Diagram (ERD) &amp; Data Model
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              The tables that hold a lead&rsquo;s data, how they link, and where
              every column&rsquo;s value comes from. Open a column in the diagram
              to see its source.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Tables", value: dataModel.entities.length },
              { label: "Relations", value: dataModel.relations.length },
              {
                label: "Protection",
                value: `${confirmed}/${dataModel.protection.length}`,
              },
              { label: "Status", value: approved ? "Approved" : "In Review" },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-2 text-center sm:min-w-[86px]"
              >
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 sm:px-6">
          <div className="min-w-0">
            <h3 className="flex flex-wrap items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
              Entity Relationship Diagram (ERD)
              <span className="rounded-full bg-n-100 px-2 py-0.5 text-[12px] font-semibold text-ink-2 tabular-nums">
                {dataModel.entities.length} tables
              </span>
            </h3>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
              Visual schema canvas showing primary/foreign keys and table
              relationships.
            </p>
          </div>

<div className="flex shrink-0 items-center gap-2">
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
              className="flex shrink-0 overflow-hidden rounded-ctl border border-line max-sm:w-full"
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
                    ? "bg-primary text-surface"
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
            className="relative h-[480px] sm:h-[560px] lg:h-[620px]"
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

        <section aria-label="Tables and relationships" className="border-t border-line bg-n-25 px-5 py-5 sm:px-6">
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="min-w-0">
              <h3 className="text-[15px] leading-6 font-semibold text-ink">Tables</h3>
              <ul className="m-0 mt-2 flex list-none flex-col p-0">
                {dataModel.entities.map((entity) => {
                  const heldHere = entity.fields.filter(
                    (field) => origins[`${entity.id}.${field.id}`].kind === "held",
                  ).length;

                  return (
                    <li
                      key={entity.id}
                      className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line py-2 last:border-b-0"
                    >
                      <span className="min-w-0 flex-[1_1_9rem] text-[13px] leading-5 font-medium text-ink">
                        {entity.title}
                      </span>
                      <span className="text-[12px] leading-4 text-ink-3">
                        {entity.fields.length} columns
                      </span>
                      {heldHere > 0 && (
                        <span className="tag" data-tone="info">{heldHere} held</span>
                      )}
                      {(mappingRequirements[entity.id] ?? []).map((id) => (
                        <span
                          key={id}
                          title="The requirement this table serves"
                          className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[11px] leading-4 font-medium text-ink-2"
                        >
                          {id}
                        </span>
                      ))}
                    </li>
                  );
                })}
              </ul>
            </div>

            <div className="min-w-0">
              <h3 className="text-[15px] leading-6 font-semibold text-ink">Relationships</h3>
              <ul className="m-0 mt-2 flex list-none flex-col p-0">
                {dataModel.relations.map((relation) => {
                  const from = relation.from.split(".")[0];
                  const to = relation.to.split(".")[0];

                  return (
                    <li
                      key={`${relation.from}-${relation.to}`}
                      onMouseEnter={() => setLit(from)}
                      onMouseLeave={() => setLit(null)}
                      className="border-b border-line py-2 last:border-b-0"
                    >
                      <p className="flex flex-wrap items-center gap-x-2 text-[13px] leading-5 font-medium text-ink">
                        {titleOf(from)}
                        <span aria-hidden="true" className="text-ink-3">→</span>
                        {titleOf(to)}
                        <span className="tag">{cardinality[relation.card] ?? relation.card}</span>
                      </p>
                      <p className="text-[12px] leading-5 text-ink-3">{relation.label}</p>
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>
        </section>

        <ModelProtection
          compliance={compliance}
          held={held}
          locked={approved}
          onConfirm={confirmCompliance}
          onUndoConfirm={undoCompliance}
          onHold={holdItem}
          onRelease={releaseItem}
        />

        <div className="border-t border-line bg-n-25 p-4 sm:p-6">
          <SignoffGate
            id="model-signoff"
            code={modelGate.code}
            title="Approve the data model"
            approvedTitle="Data model approved"
            intro={`The Data Owner and the Technical Owner approve the data structure together. Approving locks the model and opens ${modelGate.unlocks}.`}
            approvedIntro={`The data model is locked. ${modelGate.unlocks} is next.`}
            covers={[
              `${dataModel.entities.length} tables and ${dataModel.relations.length} relationships between them`,
              heldColumns > 0
                ? `Where every column's value comes from. ${heldColumns} ${heldColumns === 1 ? "column is" : "columns are"} held, with the reason recorded on Field mapping`
                : "Where every column's value comes from",
              `${items.length - heldCount} data-protection items confirmed by Compliance${heldCount > 0 ? `, ${heldCount} held with an owner` : ""}`,
            ]}
            checks={[
              {
                met: flowApproved,
                label: flowApproved ? "Data flow approved" : "Data flow is not approved yet",
              },
              {
                met: noSource === 0,
                label:
                  noSource === 0
                    ? "Every column has a source or a recorded reason"
                    : `${noSource} ${noSource === 1 ? "column has" : "columns have"} no source and no decision`,
              },
              {
                met: protectionDone,
                label: protectionDone
                  ? "Compliance has confirmed the protection items"
                  : "Compliance has not confirmed the protection items yet",
              },
            ]}
            signers={modelGate.signers}
            signoffs={signoffs}
            approved={approved}
            onSign={sign}
            onRequestChanges={onRequestChanges}
            requestHint="Not right yet? Ask for changes. AIAE revises the model and both owners approve it again."
            onContinue={onContinueToDesign}
            continueLabel={`Continue to ${modelGate.unlocks}`}
            confirmDescription="You are agreeing that the tables, their relationships and the source of each column are right. After both owners approve, any change needs a new version."
            confirmNote={`Approving locks the data model and opens ${modelGate.unlocks}.`}
          />
        </div>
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
        className="flex shrink-0 overflow-hidden rounded-ctl border border-line"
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
                ? "bg-primary text-surface"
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
      <span className="tag hidden lg:inline-flex">
        <ShieldCheckIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        {confirmed}/{dataModel.protection.length} protection
      </span>
    </header>

    <ERDCanvas
      nodes={nodes}
      edges={edges}
      nodeTypes={nodeTypes}
      onLit={setLit}
      legend
      className="relative min-h-0 flex-1"
    />
  </div>
)}
    </div>
  );
}
