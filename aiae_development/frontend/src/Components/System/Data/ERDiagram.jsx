import { useEffect, useMemo, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  ClockIcon,
  CursorArrowRaysIcon,
  GlobeAltIcon,
  KeyIcon,
  LinkIcon,
  MapIcon,
  MegaphoneIcon,
  RectangleGroupIcon,
  ShieldCheckIcon,
  SpeakerWaveIcon,
  Squares2X2Icon,
  UserGroupIcon,
  UserIcon,
  EyeSlashIcon,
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
import { dataModel } from "../../../data/mockData";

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

const PROTECTION_ICON = {
  shield: ShieldCheckIcon,
  globe: GlobeAltIcon,
  clock: ClockIcon,
  mask: EyeSlashIcon,
  people: UserGroupIcon,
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
            className="flex h-[30px] items-center gap-1.5 border-b border-line px-3 text-[12px] last:border-b-0"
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

export default function ERDiagram({
  system,
  onRequestChanges,
  onApprove,
  onContinueToDesign,
  approved = false,
  protectionChecked = [],
  onToggleProtection,
}) {
  const location = useLocation();
  const [drawing, setDrawing] = useState(
    () => location.state?.startErd === true && !modelledSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [technical, setTechnical] = useState(false);
  const [lit, setLit] = useState(null);
  const [fullScreen, setFullScreen] = useState(false);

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
  }, [lit, technical]);

  const checked = protectionChecked.length;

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
              Interactive ER diagram showing relational database tables,
              primary/foreign keys, entity relationships, and compliance rules.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Tables", value: dataModel.entities.length },
              { label: "Relations", value: dataModel.relations.length },
              {
                label: "Protection",
                value: `${checked}/${dataModel.protection.length}`,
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

        </div>

        <section className="border-t border-line px-5 py-4 sm:px-6">
          <h3 className="flex flex-wrap items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
            Data protection
            <span className="text-[12px] font-medium text-ink-3">
              {checked} of {dataModel.protection.length} checked
            </span>
          </h3>

          <div className="mt-3 grid gap-x-6 gap-y-4 md:grid-cols-2">
            {dataModel.protection.map((item) => {
              const Icon = PROTECTION_ICON[item.icon] ?? ShieldCheckIcon;
              const isChecked = protectionChecked.includes(item.id);

              return (
                <article
                  key={item.id}
                  className="flex gap-3 border-b border-line pb-3 last:border-b-0"
                >
                  <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
                    <Icon className="h-4 w-4" {...ICON} />
                  </span>

                  <div className="min-w-0 flex-1">
                    <p className="text-[13px] leading-5 font-semibold text-ink">
                      {item.title}
                    </p>
                    <p className="mt-0.5 text-[12px] leading-5 text-ink-2">
                      {item.detail}
                    </p>
                    <button
                      type="button"
                      onClick={() => onToggleProtection?.(item.id)}
                      aria-pressed={isChecked}
                      className={`btn btn--sm mt-2 ${
                        isChecked ? "btn--primary" : "btn--secondary"
                      }`}
                    >
                      {isChecked ? (
                        <>
                          <CheckIcon
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                            {...ICON}
                          />
                          Checked
                        </>
                      ) : (
                        "Mark checked"
                      )}
                    </button>
                  </div>
                </article>
              );
            })}
          </div>

          <p className="mt-3 flex items-start gap-1.5 text-[12px] leading-5 text-ink-3">
            <ShieldCheckIcon
              className="mt-0.5 h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {dataModel.complianceNote}
          </p>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              Review &amp; sign off
            </p>
            <p className="mt-0.5 max-w-[520px] text-[13px] leading-5 text-ink-3">
              Verify ER diagram relationships, schema types, and data protection
              items to sign off on Phase 3 and unlock Design &amp; Architecture.
            </p>
          </div>

          <div className="flex shrink-0 flex-col gap-2 sm:flex-row">
            {!approved ? (
              <>
                <button
                  type="button"
                  onClick={onRequestChanges}
                  className="btn btn--secondary"
                >
                  <ChatBubbleLeftRightIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Request changes
                </button>
                <button
                  type="button"
                  onClick={onApprove}
                  className="btn btn--approve"
                >
                  <CheckIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Approve Data Model &amp; Unlock Design
                  <ArrowRightIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={onContinueToDesign}
                className="btn btn--primary"
              >
                Continue to Design &amp; Architecture
                <ArrowRightIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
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
        {checked}/{dataModel.protection.length} protection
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
