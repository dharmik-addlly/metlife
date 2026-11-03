import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowDownTrayIcon,
  ArrowRightIcon,
  ArrowUpTrayIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  ChevronDownIcon,
  CircleStackIcon,
  ClockIcon,
  CloudIcon,
  CpuChipIcon,
  DevicePhoneMobileIcon,
  DocumentTextIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  InformationCircleIcon,
  PhotoIcon,
  KeyIcon,
  LockClosedIcon,
  MapIcon,
  RectangleGroupIcon,
  ServerIcon,
  ShieldCheckIcon,
  Squares2X2Icon,
  UserGroupIcon,
  XMarkIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import {
  Background,
  BackgroundVariant,
  BaseEdge,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  getSmoothStepPath,
  useReactFlow,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import DiagramControls from "../../../util/DiagramControls";
import Loader from "../../../util/Loader";
import {
  architecture,
  componentDetail,
  enablerStage04Needs,
  governancePack,
} from "../../../data/mockData";

const ICON = { strokeWidth: 1.75 };
const PRO = { hideAttribution: true };

const PART_ICON = {
  device: DevicePhoneMobileIcon,
  chat: ChatBubbleLeftRightIcon,
  upload: ArrowUpTrayIcon,
  users: UserGroupIcon,
  shield: ShieldCheckIcon,
  route: RectangleGroupIcon,
  clock: ClockIcon,
  computer: Squares2X2Icon,
  target: CpuChipIcon,
  arrow: ArrowRightIcon,
  database: CircleStackIcon,
  document: DocumentTextIcon,
  mail: EnvelopeIcon,
  globe: CloudIcon,
  lock: LockClosedIcon,
  key: KeyIcon,
  server: ServerIcon,
  queue: RectangleGroupIcon,
  chart: CpuChipIcon,
  sparkles: CpuChipIcon,
};

/** Systems AIAE has already drawn, so returning opens the architecture. */
const drawnSystems = new Set();

const NODE_W = 230;
const NODE_H = 104;

const HANDLE_SIDE = {
  left: Position.Left,
  right: Position.Right,
  top: Position.Top,
  bottom: Position.Bottom,
};

/* ------------------------------------------------------------------ nodes */

/** The band a group of components sits in. */
function TierNode({ data }) {
  return (
    <div
      className="rounded-card border border-dashed border-line bg-n-25/60"
      style={{ width: data.width, height: data.height }}
    >
      <p className="px-3 pt-2 text-[11px] leading-4 font-semibold tracking-[0.02em] text-ink-3">
        {data.label}
      </p>
    </div>
  );
}

/** One component, with what it carries pinned to it. */
function PartNode({ data }) {
  const Icon = PART_ICON[data.icon] ?? Squares2X2Icon;

  return (
    <div
      className={`flex flex-col justify-between rounded-card border bg-surface px-3 py-2.5 shadow-xs transition-all duration-150 ${data.lit ? "accent-hairline shadow-md" : "border-line"
        }`}
      style={{
        width: data.w ?? NODE_W,
        height: NODE_H,
        opacity: data.dimmed ? 0.3 : 1,
      }}
    >
      {["left", "right", "top", "bottom"].map((side) => (
        <Handle
          key={side}
          type={side === "left" || side === "top" ? "target" : "source"}
          position={HANDLE_SIDE[side]}
          id={side}
          isConnectable={false}
          className="!h-1.5 !w-1.5 !border-0 !opacity-0"
        />
      ))}

      <div className="flex items-start gap-2">
        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
          <Icon className="h-3.5 w-3.5" {...ICON} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[12px] leading-4 font-semibold text-ink">
            {data.title}
          </span>
          <span className="mt-0.5 block truncate text-[11px] leading-4 text-ink-3">
            {data.sub}
          </span>
        </span>
      </div>

      <ul className="m-0 mt-2 flex list-none flex-wrap items-center gap-1 p-0">
        {data.reqs.map((req) => (
          <li
            key={req}
            className="rounded-xs border border-ai-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 font-medium text-blue-700"
          >
            {req}
          </li>
        ))}
        {data.badge && (
          <li className="inline-flex items-center gap-1 rounded-xs border border-warning-200 bg-warning-50 px-1.5 py-0.5 text-[10px] leading-4 font-medium text-warning-700">
            <LockClosedIcon className="h-2.5 w-2.5" aria-hidden="true" {...ICON} />
            {data.badge}
          </li>
        )}
      </ul>
    </div>
  );
}

const nodeTypes = { tier: TierNode, part: PartNode };

/* ------------------------------------------------------------------ edges */

/** What passes from one part to the next. */
function FlowEdge({
  id,
  markerEnd,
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

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        markerEnd={markerEnd}
        style={{
          stroke: "var(--text-2)",
          strokeWidth: data.lit ? 2.25 : data.kind === "data" ? 2 : 1.5,
          strokeDasharray: data.kind === "data" ? "0.1 3.5" : undefined,
          strokeLinecap: "round",
          transition: "stroke-width 150ms",
        }}
      />

    </>
  );
}

const edgeTypes = { flow: FlowEdge };


/** The sections of the component panel. */
const DETAIL_SECTION = {
  heading: "eyebrow text-ink-3",
  chips:
    "rounded-xs border border-line bg-n-50 px-1.5 py-0.5 text-[11px] leading-4 text-ink-2",
};

function ComponentPanel({ part, onClose, onComment }) {
  const detail = componentDetail.parts[part.id] ?? {};
  const [comment, setComment] = useState("");
  const [comments, setComments] = useState([]);

  const addComment = () => {
    const text = comment.trim();
    if (!text) return;

    setComments((current) => [...current, text]);
    setComment("");
    onComment?.(part, text);
  };

  return (
    <aside
      aria-label="Component details"
      className="absolute inset-y-0 right-0 z-10 flex w-[360px] max-w-full flex-col border-l border-line bg-surface/95 shadow-lg backdrop-blur-sm"
    >
      <header className="flex items-start gap-2 border-b border-line px-4 py-3">
        <span className="min-w-0 flex-1">
          <span className="block text-[14px] leading-5 font-semibold text-ink">
            {part.title}
          </span>
          <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">
            {part.sub}
          </span>
        </span>

        <button
          type="button"
          onClick={onClose}
          aria-label="Close component details"
          className="icon-btn -mt-1.5 -mr-2 shrink-0 text-ink-3 hover:text-ink"
        >
          <XMarkIcon className="h-4 w-4" {...ICON} />
        </button>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">
        <section className="mb-4">
          <p className={DETAIL_SECTION.heading}>What it does</p>
          <p className="mt-1 text-[13px] leading-5 text-ink-2">{detail.what}</p>
        </section>

        {part.reqs?.length > 0 && (
          <section className="mb-4">
            <p className={DETAIL_SECTION.heading}>Requirements it meets</p>
            <ul className="m-0 mt-1.5 flex list-none flex-col gap-1.5 p-0">
              {part.reqs.map((req) => (
                <li key={req} className="flex items-start gap-2">
                  <span className="mt-px shrink-0 rounded-xs border border-ai-200 bg-ai-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 font-medium text-ai-700">
                    {req}
                  </span>
                  <span className="text-[12px] leading-5 text-ink-2">
                    {componentDetail.reqTitles[req] ?? "Requirement"}
                  </span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {detail.data?.length > 0 && (
          <section className="mb-4">
            <p className={DETAIL_SECTION.heading}>Data it touches</p>
            <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-1 p-0">
              {detail.data.map((item) => (
                <li key={item} className={DETAIL_SECTION.chips}>
                  {item}
                </li>
              ))}
            </ul>
          </section>
        )}

        {detail.controls?.length > 0 && (
          <section className="mb-4">
            <p className={DETAIL_SECTION.heading}>Controls</p>
            <ul className="m-0 mt-1.5 flex list-none flex-col gap-1 p-0">
              {detail.controls.map((control) => (
                <li
                  key={control}
                  className="flex items-start gap-1.5 text-[12px] leading-5 text-ink-2"
                >
                  <ShieldCheckIcon
                    className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                  {control}
                </li>
              ))}
            </ul>
          </section>
        )}

        {detail.questions?.length > 0 && (
          <section className="mb-4">
            <p className={DETAIL_SECTION.heading}>Still to settle</p>
            <ul className="m-0 mt-1.5 flex list-none flex-col gap-1 p-0">
              {detail.questions.map((question) => (
                <li
                  key={question}
                  className="flex items-start gap-1.5 rounded-ctl border border-warning-200 bg-warning-50 px-2 py-1.5 text-[12px] leading-5 text-warning-700"
                >
                  <ExclamationTriangleIcon
                    className="mt-0.5 h-3.5 w-3.5 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  {question}
                </li>
              ))}
            </ul>
          </section>
        )}

        <section>
          <p className={DETAIL_SECTION.heading}>Comments</p>

          {comments.length > 0 ? (
            <ul className="m-0 mt-1.5 flex list-none flex-col gap-1.5 p-0">
              {comments.map((text, index) => (
                <li
                  key={`${text}-${index}`}
                  className="rounded-ctl border border-line bg-n-50 px-2 py-1.5 text-[12px] leading-5 text-ink-2"
                >
                  {text}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-1 text-[12px] text-ink-3">No comments yet.</p>
          )}

          <textarea
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            rows={3}
            placeholder="What should change here?"
            className="mt-2 w-full resize-none rounded-ctl border border-line bg-surface px-2.5 py-2 text-[13px] leading-5 text-ink placeholder:text-ink-3"
          />

          <div className="mt-2 flex justify-end">
            <button
              type="button"
              onClick={addComment}
              disabled={!comment.trim()}
              className="btn btn--secondary btn--sm"
            >
              <ChatBubbleLeftRightIcon
                className="h-3.5 w-3.5"
                aria-hidden="true"
                {...ICON}
              />
              Add comment
            </button>
          </div>
        </section>
      </div>
    </aside>
  );
}


/* ---------------------------------------------------------------- export */

/** Hands a file to the browser without leaving the page. */
function download(filename, mime, content) {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const link = document.createElement("a");

  link.href = url;
  link.download = filename;
  link.click();

  URL.revokeObjectURL(url);
}

function toSvg(view) {
  const W = 1180;
  const H = 660;
  const subtitle = (y, text) =>
    `<text x="16" y="${y}" font-size="11" fill="#6b7785">${text}</text>`;

  const bands = view.bands
    .map(
      (band) => `<g>
      <rect x="${band.x}" y="${band.y}" width="${band.w}" height="${band.h}" rx="8" fill="#f7f9fb" stroke="#d9dee5" stroke-dasharray="5 4" />
      <text x="${band.x + 12}" y="${band.y + 16}" font-size="11" font-weight="600" fill="#6b7785">${band.label}</text>
    </g>`,
    )
    .join("");

  const parts = view.tiers[0].nodes
    .map((part) => {
      const w = part.w ?? NODE_W;
      return `<g>
      <rect x="${part.x}" y="${part.y}" width="${w}" height="${NODE_H}" rx="6" fill="#ffffff" stroke="#d9dee5" />
      <text x="${part.x + 10}" y="${part.y + 22}" font-size="12" font-weight="600" fill="#1d2b3a">${part.title}</text>
      <text x="${part.x + 10}" y="${part.y + 38}" font-size="11" fill="#6b7785">${part.sub}</text>
      <text x="${part.x + 10}" y="${part.y + 62}" font-size="10" fill="#7c5cff">${(part.reqs ?? []).join(" · ")}</text>
      <text x="${part.x + 10}" y="${part.y + 80}" font-size="10" fill="#a16207">${part.badge ?? ""}</text>
    </g>`;
    })
    .join("");

  const wires = view.tiers[0].edges
    .map(([from, to, out]) => {
      const a = view.tiers[0].nodes.find((part) => part.id === from);
      const b = view.tiers[0].nodes.find((part) => part.id === to);
      if (!a || !b) return "";

      const x1 = out === "right" ? a.x + (a.w ?? NODE_W) : a.x + (a.w ?? NODE_W) / 2;
      const y1 = out === "bottom" ? a.y + NODE_H : a.y + NODE_H / 2;
      const x2 = b.x;
      const y2 = b.y + NODE_H / 2;
      const mid = (x1 + x2) / 2;

      return `<path d="M ${x1} ${y1} H ${mid} V ${y2} H ${x2}" fill="none" stroke="#6b7785" stroke-width="1.4" marker-end="url(#arrow)" />`;
    })
    .join("");

  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" font-family="Inter, system-ui, sans-serif">
  <defs>
    <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 0 L 10 5 L 0 10 z" fill="#6b7785" />
    </marker>
  </defs>
  <rect width="${W}" height="${H}" fill="#ffffff" />
  <text x="16" y="34" font-size="15" font-weight="600" fill="#1d2b3a">${view.title}</text>
  ${subtitle(52, view.blurb)}
  ${bands}
  ${parts}
  ${wires}
</svg>`;
}

/** The same plan as words, for somewhere a picture will not go. */
function toText(view) {
  const lines = [
    view.title.toUpperCase(),
    view.blurb,
    "",
  ];

  view.bands.forEach((band) => {
    const inBand = view.tiers[0].nodes.filter((part) => {
      const y = part.y;
      return y >= band.y && y < band.y + band.h;
    });

    lines.push(band.label, "-".repeat(band.label.length), "");

    inBand.forEach((part) => {
      const detail = componentDetail.parts[part.id] ?? {};

      lines.push(`  ${part.title}`);
      lines.push(`    ${part.sub}`);
      if ((part.reqs ?? []).length) {
        lines.push(
          `    Requirements: ${part.reqs
            .map((req) => `${req} ${componentDetail.reqTitles[req] ?? ""}`.trim())
            .join("; ")}`,
        );
      }
      if (detail.controls?.length) {
        lines.push(`    Controls: ${detail.controls.join("; ")}`);
      }
      lines.push("");
    });

  });

  return lines.join("\n");
}


/** What can be taken away from the diagram. */
function DownloadMenu({ view }) {
  const [open, setOpen] = useState(false);
  const wrap = useRef(null);

  useEffect(() => {
    if (!open) return undefined;

    const away = (event) => {
      if (!wrap.current?.contains(event.target)) setOpen(false);
    };
    const escape = (event) => event.key === "Escape" && setOpen(false);

    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", escape);

    return () => {
      document.removeEventListener("pointerdown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);

  const take = (kind) => {
    setOpen(false);

    if (kind === "svg") {
      download(
        `architecture-${view.id}.svg`,
        "image/svg+xml",
        toSvg(view),
      );
      return;
    }

    download(`architecture-${view.id}.txt`, "text/plain", toText(view));
  };

  return (
    <div ref={wrap} className="relative">
      <button
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-expanded={open}
        aria-haspopup="menu"
        className="btn btn--secondary btn--sm"
      >
        <ArrowDownTrayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Download
        <ChevronDownIcon
          className={`h-3.5 w-3.5 shrink-0 transition-transform duration-150 ${open ? "rotate-180" : ""
            }`}
          aria-hidden="true"
          {...ICON}
        />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute top-full right-0 z-20 mt-1 w-[240px] overflow-hidden rounded-ctl border border-line bg-surface py-1 shadow-md"
        >
          {[
            ["svg", PhotoIcon, "SVG of this view"],
            ["text", DocumentTextIcon, "Diagram description (text)"],
          ].map(([kind, Icon, label]) => (
            <button
              key={kind}
              type="button"
              role="menuitem"
              onClick={() => take(kind)}
              className="flex w-full items-center gap-2 px-3 py-2 text-left text-[13px] text-ink-2 transition-colors duration-150 hover:bg-n-50 hover:text-ink"
            >
              <Icon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
              {label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

const FIT_FLOOR = 0.55;

/** Frames the whole plan once the canvas knows how big it is. */
function FitOnMount() {
  const { fitView } = useReactFlow();

  useEffect(() => {
    const frame = requestAnimationFrame(() =>
      fitView({ padding: 0.06, minZoom: FIT_FLOOR }),
    );
    // A canvas that has just opened can settle a frame or two later.
    const settle = setTimeout(
      () => fitView({ padding: 0.06, minZoom: FIT_FLOOR }),
      140,
    );

    return () => {
      cancelAnimationFrame(frame);
      clearTimeout(settle);
    };
  }, [fitView]);

  return null;
}


function ArchitectureCanvas({ view, tier, nodes, edges, lit, openPart, onOpenPart, onClear, className = "" }) {
  return (
    <div className={`relative min-h-0 ${className}`}>
      <ReactFlowProvider>
        <ReactFlow
          key={view.id}
          defaultNodes={nodes}
          defaultEdges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          onNodeClick={(_, node) => {
            if (node.type !== "part") return;
            onOpenPart(openPart === node.id ? null : node.id);
          }}
          onNodeMouseEnter={(_, node) => node.type === "part" && lit(node.id)}
          onNodeMouseLeave={() => lit(null)}
          onPaneClick={onClear}
          nodesDraggable={false}
          nodesConnectable={false}
          elementsSelectable={false}
          fitView
          fitViewOptions={{ padding: 0.06, minZoom: FIT_FLOOR }}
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
          <FitOnMount />
        </ReactFlow>

        {openPart && (
          <ComponentPanel
            part={tier.nodes.find((part) => part.id === openPart)}
            onClose={onClear}
          />
        )}

        <div className="absolute right-4 bottom-4">
          <DiagramControls padding={0.06} />
        </div>
      </ReactFlowProvider>
    </div>
  );
}

export default function Architecture({
  system,
  onRequestChanges,
  onApprove,
  onContinue,
  approved = false,
}) {
  const location = useLocation();
  const [viewId, setViewId] = useState("system");
  const [drawing, setDrawing] = useState(
    () => location.state?.startArchitecture === true && !drawnSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [litId, setLitId] = useState(null);
  const [openPart, setOpenPart] = useState(null);
  const [fullScreen, setFullScreen] = useState(false);

  useEffect(() => {
    if (!drawing) return undefined;

    const total = architecture.prepareSteps.length;
    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, total)),
      620,
    );
    const done = setTimeout(() => {
      drawnSystems.add(system.id);
      setDrawing(false);
    }, 620 * (total + 1));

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

  const view = architecture.views.find((entry) => entry.id === viewId);
  const tier = view?.tiers[0];

  const { nodes, edges } = useMemo(() => {
    const touched = new Set();

    if (litId) {
      tier.edges.forEach(([from, to]) => {
        if (from === litId) touched.add(to);
        if (to === litId) touched.add(from);
      });
    }

    return {
      nodes: [
        ...view.bands.map((band, index) => ({
          id: `band-${index}`,
          type: "tier",
          position: { x: band.x, y: band.y },
          draggable: false,
          selectable: false,
          data: { label: band.label, width: band.w, height: band.h },
        })),
        ...tier.nodes.map((part) => ({
          id: part.id,
          type: "part",
          position: { x: part.x, y: part.y },
          data: {
            ...part,
            lit: touched.has(part.id),
            dimmed: litId ? !touched.has(part.id) : false,
          },
        })),
      ],
      edges: tier.edges.map(([from, to, out, into, , kind], index) => ({
        id: `flow-${index}`,
        source: from,
        sourceHandle: out,
        target: to,
        targetHandle: into,
        type: "flow",
        markerEnd: {
          type: MarkerType.ArrowClosed,
          width: 14,
          height: 14,
          color: "var(--text-2)",
        },
        data: { kind, lit: touched.has(from) && touched.has(to) },
      })),
    };
  }, [view, tier, litId]);

  if (drawing) {
    return (
      <Loader
        title="Architecture in progress"
        subtitle="Creating the system architecture from approved requirements and data flows. The other design job continues in the background."
        lines={architecture.prepareSteps}
        current={step}
        agent={{
          title: "Architecture agent",
          icon: MapIcon,
          desc: "Drafts how the system handles a lead, from sign-up to advisor handoff",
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
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE System Architecture · Version {architecture.version}
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              System Architecture · India Lead Nurturing System
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Components, data flows, and security controls from lead capture to
              sales handoff.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-6 gap-2 sm:grid-cols-5">
            {[
              { label: "Version", value: architecture.version },
              { label: "Views", value: architecture.views.length },
              { label: "Decisions", value: architecture.decisions },
              { label: "Region", value: architecture.region },
              { label: "Status", value: approved ? "Approved" : "AI Draft" },
            ].map((stat, index) => (
              <div
                key={stat.label}
                className={`min-w-0 rounded-ctl border border-line bg-n-25 px-3 py-2 text-center sm:col-span-1 sm:min-w-[86px] ${index < 3 ? "col-span-2" : "col-span-3"
                  }`}
              >
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="mt-1 truncate text-[13px] leading-5 font-semibold text-ink">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="grid gap-2 border-b border-line p-4 sm:grid-cols-3 sm:p-5">
          {architecture.views.map((entry) => {
            const selected = entry.id === viewId;

            return (
              <button
                key={entry.id}
                type="button"
                onClick={() => {
                  setViewId(entry.id);
                  setLitId(null);
                  setOpenPart(null);
                }}
                aria-pressed={selected}
                className={`flex flex-col gap-2 rounded-card border px-4 py-3 text-left transition-colors duration-150 ${selected
                    ? "accent-chip"
                    : "border-line bg-surface hover:border-line-strong"
                  }`}
              >
                <span className="flex items-start gap-2">
                  <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
                    {entry.id === "system" ? (
                      <RectangleGroupIcon className="h-4 w-4" {...ICON} />
                    ) : entry.id === "infrastructure" ? (
                      <CloudIcon className="h-4 w-4" {...ICON} />
                    ) : (
                      <CpuChipIcon className="h-4 w-4" {...ICON} />
                    )}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[13px] leading-5 font-semibold text-ink">
                      {entry.title}
                    </span>
                    <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">
                      {entry.blurb}
                    </span>
                  </span>
                </span>

                <span className="flex justify-end">
                  <span
                    role="button"
                    tabIndex={0}
                    onClick={(event) => {
                      event.stopPropagation();
                      onRequestChanges?.();
                    }}
                    onKeyDown={(event) => {
                      if (event.key === "Enter") onRequestChanges?.();
                    }}
                    className="btn btn--secondary btn--sm"
                  >
                    <ChatBubbleLeftRightIcon
                      className="h-3.5 w-3.5"
                      aria-hidden="true"
                      {...ICON}
                    />
                    Request changes
                  </span>
                </span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 sm:px-6">
          <p className="flex items-center gap-1.5 text-[13px] leading-5 text-ink-2">
            <InformationCircleIcon
              className="h-4 w-4 shrink-0 text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
            {view?.summary}
          </p>

          <div className="flex flex-wrap items-center gap-2 sm:shrink-0">
            <span className="tag" data-tone="ai">
              India POC · {architecture.region}
            </span>
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary btn--sm"
            >
              <ChatBubbleLeftRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Request changes
            </button>
            <DownloadMenu view={view} />
            <button
              type="button"
              onClick={() => setFullScreen(true)}
              className="btn btn--secondary btn--sm"
            >
              <ArrowsPointingOutIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Full screen
            </button>
          </div>
        </div>

        <div className="border-t border-line">
          <ArchitectureCanvas
            view={view}
            tier={tier}
            nodes={nodes}
            edges={edges}
            lit={setLitId}
            openPart={openPart}
            onOpenPart={setOpenPart}
            onClear={() => {
              setOpenPart(null);
              setLitId(null);
            }}
            className="h-[420px] sm:h-[560px] lg:h-[640px]"
          />
        </div>

        <section className="grid grid-cols-1 gap-x-8 gap-y-5 border-t border-line px-5 py-5 sm:px-6 lg:grid-cols-2">
          <div>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              Enabler specification
            </h3>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
              The exact access this architecture needs.{" "}
              {approved
                ? "Written to Enabler readiness for MetLife to raise."
                : "Approving writes these rows to Enabler readiness."}
            </p>
            <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
              {enablerStage04Needs.map((need) => (
                <li key={need.id} className="flex items-start justify-between gap-3 rounded-ctl border border-line px-3 py-2">
                  <span className="min-w-0">
                    <span className="block text-[13px] leading-5 font-medium text-ink">{need.title}</span>
                    <span className="block text-[12px] leading-4 text-ink-3">{need.summary}</span>
                  </span>
                  <span className="tag shrink-0" data-tone={approved ? "success" : undefined}>
                    {approved ? "In 00a" : "Pending"}
                  </span>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              Governance support pack
            </h3>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
              Material for MetLife's registration and AI ARB. AIAE prepares it;
              MetLife submits and decides.
            </p>
            <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
              {governancePack.map((item) => (
                <li key={item.id} className="flex items-start justify-between gap-3 rounded-ctl border border-line px-3 py-2">
                  <span className="min-w-0">
                    <span className="block text-[13px] leading-5 font-medium text-ink">{item.title}</span>
                    <span className="block text-[12px] leading-4 text-ink-3">{item.detail}</span>
                  </span>
                  <span className="tag shrink-0">Prepared · not approved</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              Architecture approval · Version {architecture.version}
            </p>
            <p className="mt-0.5 max-w-[520px] text-[13px] leading-5 text-ink-3">
              Review System, Infrastructure, and AI architecture, then approve to
              continue.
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
                  <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Approve Architecture
                </button>
              </>
            ) : (
              <button type="button" onClick={onContinue} className="btn btn--primary">
                Continue to Prototype &amp; Versions
                <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              </button>
            )}
          </div>
        </footer>
      </article>

      {fullScreen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={`Architecture · ${view.title}`}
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
                Architecture · {view.title}
              </p>
              <p className="truncate text-[12px] leading-4 text-ink-3">{view.blurb}</p>
            </div>
            <span className="tag hidden md:inline-flex" data-tone="ai">
              India POC · {architecture.region}
            </span>
            <DownloadMenu view={view} />
          </header>
          <ArchitectureCanvas
            view={view}
            tier={tier}
            nodes={nodes}
            edges={edges}
            lit={setLitId}
            openPart={openPart}
            onOpenPart={setOpenPart}
            onClear={() => {
              setOpenPart(null);
              setLitId(null);
            }}
            className="min-h-0 flex-1"
          />
        </div>
      )}
    </div>
  );
}