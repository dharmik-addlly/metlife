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
  ChevronRightIcon,
  CircleStackIcon,
  ClipboardDocumentIcon,
  ClockIcon,
  CloudIcon,
  CodeBracketIcon,
  CpuChipIcon,
  DevicePhoneMobileIcon,
  DocumentTextIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  FolderIcon,
  InformationCircleIcon,
  PhotoIcon,
  KeyIcon,
  LockClosedIcon,
  LinkIcon,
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
} from "../../../data/mockData";
import Drawer from "../../../util/Drawer";
import { designProgress } from "../../Design/designProgress";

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
  const [accessDrawerOpen, setAccessDrawerOpen] = useState(false);
  const architectureProgress = designProgress.use(system.id);
  const reviewed = Boolean(architectureProgress.approved);

  /* A design review confirmation, not a lifecycle gate: G7 is signed later at
     Plan and G8 at the prototype. This only records that the review was seen. */
  const confirmReview = () => {
    designProgress.write(system.id, (current) => ({
      ...current,
      approved: true,
      reviewedAt: Date.now(),
    }));
    onApprove?.();
  };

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
            <button
              type="button"
              onClick={() => setAccessDrawerOpen(true)}
              className="btn btn--secondary btn--sm"
            >
              <KeyIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Access request notes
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

        <ArchitectureSummary viewId={viewId} />

        <AccessRequirements approved={approved} onOpenRequests={() => setAccessDrawerOpen(true)} />

        <AiLimitsPanel approved={approved} />

        <div className="border-t border-line bg-n-25 p-4 sm:p-6">
          <section
            id="architecture-review"
            aria-labelledby="architecture-review-title"
            className="scroll-mt-28 overflow-hidden rounded-card border border-line bg-surface shadow-sm"
          >
            <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 border-b border-line bg-n-25 px-5 py-4 sm:px-6">
              <div className="min-w-0 flex-[1_1_20rem]">
                <p className="eyebrow">Design review · not a lifecycle gate</p>
                <h2
                  id="architecture-review-title"
                  className="mt-1 text-[18px] leading-6 font-semibold text-ink"
                >
                  {reviewed
                    ? `Architecture ${architecture.version} reviewed`
                    : "Confirm the architecture review"}
                </h2>
                <p className="mt-1 max-w-[620px] text-[13px] leading-5 text-ink-3">
                  {reviewed
                    ? "This exact architecture version is marked as reviewed. Continue to Prototype & Versions. The G7 plan approval and G8 prototype approval are still separately required."
                    : "The Solution Architect and Security Owner have reviewed the system, infrastructure and AI architecture. Marking it reviewed opens the prototype; it does not replace G7 or G8."}
                </p>
              </div>
              <span className="tag shrink-0" data-tone={reviewed ? "success" : "warning"}>
                {reviewed ? "Reviewed" : "Review pending"}
              </span>
            </header>

            <div className="px-5 py-5 sm:px-6">
              <p className="eyebrow">What the review covered</p>
              <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0 text-[13px] leading-5 text-ink-2">
                {[
                  "System architecture: components, data flows and security controls",
                  "Infrastructure architecture: hosting, networking, secrets and observability",
                  "AI architecture: MetIQ, LangGraph, RAG, guardrails and tracing",
                  "Access requirements and AI limits prepared for MetLife review",
                ].map((line) => (
                  <li key={line} className="flex gap-2">
                    <CheckIcon
                      className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                      aria-hidden="true"
                      {...ICON}
                    />
                    {line}
                  </li>
                ))}
              </ul>
            </div>

            <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-n-25 px-5 py-3.5 sm:px-6">
              {reviewed ? (
                <>
                  <p className="text-[13px] leading-5 text-ink-2">
                    The review is recorded for this version. G7 still needs
                    Business Owner and Technical Owner approval at Plan.
                  </p>
                  <button type="button" onClick={onContinue} className="btn btn--primary">
                    Continue to Prototype &amp; Versions
                    <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  </button>
                </>
              ) : (
                <>
                  <p className="max-w-[460px] text-[12px] leading-5 text-ink-3">
                    Not right yet? Ask for changes and AIAE revises the architecture for review again.
                  </p>
                  <div className="flex gap-2">
                    <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
                      <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                      Request changes
                    </button>
                    <button type="button" onClick={confirmReview} className="btn btn--primary">
                      Mark architecture reviewed
                    </button>
                  </div>
                </>
              )}
            </footer>
          </section>
        </div>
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
            <div className="min-w-0">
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

      {accessDrawerOpen && (
        <AccessRequestDrawer onClose={() => setAccessDrawerOpen(false)} />
      )}
    </div>
  );
}

const ARCHITECTURE_SUMMARY = {
  system: [
    ["sparkles", "MetIQ LLM and LangGraph", "Proposed MetIQ and LangGraph routes support drafting and review. Confirm the approved endpoint, model and permitted inputs before execution."],
    ["document", "Approved evidence only", "AIAE retrieves approved system documents and keeps generated statements linked to their sources."],
    ["shield", "AI guardrails", "Input sanitisation, prompt-injection screening, and PII redaction protect model requests and responses."],
    ["chart", "LangSmith traces", "Prompts, tool calls, outputs, latency, and failures are traced for review and support."],
  ],
  infrastructure: [
    ["server", "Application and API", "Deployed in the India region with separate sandbox, user testing, and pilot environments."],
    ["database", "Data and documents", "Azure SQL and encrypted document storage keep system data and uploaded files in India."],
    ["key", "Identity and secrets", "Microsoft Entra ID controls access. Azure Key Vault stores credentials and connection secrets."],
    ["chart", "Monitoring", "Azure Monitor and Application Insights collect logs, metrics, and traces."],
    ["document", "Build and deployment", "JFrog stores approved packages. Infrastructure is created consistently in each environment."],
    ["shield", "Network controls", "Private endpoints and controlled outbound connections restrict access to approved services."],
  ],
  ai: [
    ["sparkles", "MetIQ LLM and LangGraph orchestration", "Approved MetIQ and LangGraph routes support drafting and review. All production rules remain deterministic."],
    ["document", "RAG retrieval with grounded evidence", "The retriever fetches only approved system documents and links every statement to its source."],
    ["shield", "Safety, PII redaction, and guardrails", "Input sanitisation and prompt-injection screening run before the model. PII is masked before context is sent."],
    ["users", "Human-in-the-loop gate", "Review priority routes and human handoff conditions. Supplied legacy scores remain unchanged."],
    ["chart", "LangSmith observability", "Prompts, tool calls, model outputs, latency, and failures are traced for review."],
    ["clock", "Evaluation approach", "Grounding, PII, consent, and repeatability checks block a failed step and return it for review."],
  ],
};

const SUMMARY_ICON = {
  sparkles: CpuChipIcon,
  document: DocumentTextIcon,
  shield: ShieldCheckIcon,
  chart: CpuChipIcon,
  server: ServerIcon,
  database: CircleStackIcon,
  key: KeyIcon,
  users: UserGroupIcon,
  clock: ClockIcon,
};

function ArchitectureSummary({ viewId }) {
  const rows = ARCHITECTURE_SUMMARY[viewId] ?? ARCHITECTURE_SUMMARY.system;
  const heading = viewId === "ai" ? "AI architecture" : viewId === "infrastructure" ? "Infrastructure architecture" : "AI-assisted delivery";
  const copy = viewId === "ai"
    ? "How MetIQ, LangGraph, and the RAG pipeline work together. Production lead routing, consent checks, and priority scoring remain rule-based."
    : viewId === "infrastructure"
      ? "Where this system runs, how it is deployed, and how operational data and services are protected."
      : "AIAE uses AI to draft and review this system from approved evidence. Production lead routing and priority scoring remain rule-based.";

  return (
    <section className="border-t border-line px-5 py-5 sm:px-6">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 shrink-0 place-items-center rounded-card bg-ai-50 text-ai-700">
          {viewId === "ai" ? <CpuChipIcon className="h-5 w-5" {...ICON} /> : <RectangleGroupIcon className="h-5 w-5" {...ICON} />}
        </span>
        <div>
          <h3 className="text-[15px] leading-5 font-semibold text-ink">{heading}</h3>
          <p className="mt-1 max-w-[760px] text-[13px] leading-5 text-ink-2">{copy}</p>
        </div>
      </div>
      <div className="mt-4 grid border-t border-line sm:grid-cols-2">
        {rows.map(([iconKey, title, detail]) => {
          const Icon = SUMMARY_ICON[iconKey] ?? InformationCircleIcon;
          return (
            <div key={title} className="flex gap-2 border-b border-line py-3 pr-3 sm:[&:nth-child(odd)]:border-r sm:[&:nth-child(odd)]:mr-3">
              <Icon className="mt-0.5 h-4 w-4 shrink-0 text-ai-700" {...ICON} />
              <div>
                <p className="text-[13px] leading-5 font-semibold text-ink">{title}</p>
                <p className="mt-0.5 text-[12px] leading-5 text-ink-2">{detail}</p>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function AccessRequirements({ approved, onOpenRequests }) {
  const rows = [
    ["Repository and branch access", "Repository Owner", "01c Baseline", "Approval details needed"],
    ["Azure Pipelines and approved runner", "DevSecOps", "06b Preview", "Approval details needed"],
    ["Azure Container Registry", "Cloud / IT", "06b Preview", "Approval details needed"],
    ["Preview reviewer Entra group", "Identity Owner", "06c Preview review", "Approval details needed"],
  ];
  return (
    <section className="mx-5 mb-5 rounded-card border border-line bg-n-25 p-4 sm:mx-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-card bg-ai-50 text-ai-700"><KeyIcon className="h-5 w-5" {...ICON} /></span>
          <div>
            <h3 className="text-[15px] leading-5 font-semibold text-ink">Access requirements</h3>
            <p className="mt-1 text-[12px] leading-5 text-ink-2">Review the owner, permitted scope and request notes for supporting services.</p>
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <span className="tag" data-tone={approved ? "success" : undefined}>{approved ? "Register accepted" : "Register pending"}</span>
          <button type="button" onClick={onOpenRequests} className="btn btn--secondary btn--sm"><KeyIcon className="h-4 w-4" {...ICON} />Access request notes</button>
        </div>
      </div>
      <div className="mt-3 overflow-x-auto rounded-ctl border border-line bg-surface">
        <table className="w-full min-w-[680px] border-collapse text-[12px]">
          <thead><tr className="border-b border-line text-left text-ink-3"><th className="px-3 py-2 font-semibold">Access</th><th className="px-3 py-2 font-semibold">Owner</th><th className="px-3 py-2 font-semibold">First needed</th><th className="px-3 py-2 font-semibold">Status</th></tr></thead>
          <tbody>{rows.map((row) => <tr key={row[0]} className="border-b border-line last:border-b-0"><th className="px-3 py-2 text-left font-medium text-ink">{row[0]}</th><td className="px-3 py-2 text-ink-2">{row[1]}</td><td className="px-3 py-2 text-ink-2">{row[2]}</td><td className="px-3 py-2"><span className="tag">{row[3]}</span></td></tr>)}</tbody>
        </table>
      </div>
    </section>
  );
}

function AiLimitsPanel({ approved }) {
  const fields = [
    ["Tokens per day", "2,000,000", "tokens"],
    ["Cost ceiling per day", "30,000", "INR"],
    ["Timeout per call", "30", "seconds"],
    ["Retries per call", "2", "retries"],
  ];
  return (
    <section className="mx-5 mb-5 rounded-card border border-line bg-surface p-4 sm:mx-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div><h3 className="text-[15px] leading-5 font-semibold text-ink">AI limits</h3><p className="mt-1 text-[12px] leading-5 text-ink-2">Part of the AI architecture approval. Agents cannot run past these limits.</p></div>
        <span className="tag shrink-0" data-tone={approved ? "success" : "ai"}>{approved ? "Reviewed for this version" : "Review required"}</span>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {fields.map(([label, value, unit]) => <div key={label} className="rounded-ctl border border-line bg-n-25 px-3 py-2"><p className="text-[11px] font-semibold text-ink-3">{label}</p><p className="mt-1 text-[14px] font-semibold text-ink">{value} <span className="text-[11px] font-normal text-ink-3">{unit}</span></p></div>)}
      </div>
      <div className="mt-3 rounded-ctl border border-warning-200 bg-warning-50 px-3 py-2 text-[12px] leading-5 text-warning-700">
        <strong>Failure policy:</strong> Hold the lead, never send an unreviewed message, and alert the system owner.
      </div>
      <p className="mt-3 text-[12px] leading-5 text-ink-2"><strong className="font-semibold">System MetIQ consumer needed.</strong> Allow at least 7 days; it requires a separate consumer, certificate and Key Vault credential.</p>
    </section>
  );
}

const ACCESS_REQUESTS = [
  {
    id: "source",
    number: "01",
    title: "Source and repository baseline",
    shortTitle: "Source & repository",
    description: "Approved source baseline and working branch.",
    owner: "MetLife IT / Repository Owner",
    route: "MetLife source and repository support",
    needed: "Before AIAE reads the approved source baseline",
    icon: FolderIcon,
    text: "Grant scoped read access to the approved lead nurturing source repositories and write access only to the AIAE working branch. Provide the repository URL, branch, approved source inventory, named identity, scope and expiry. Do not grant main-branch write or production access.",
  },
  {
    id: "tools",
    number: "02",
    title: "Engineering tools and pipeline",
    shortTitle: "Engineering tools",
    description: "Build, quality checks and dependency access.",
    owner: "MetLife IT / DevSecOps",
    route: "MetLife DevSecOps support",
    needed: "Before the linked build, scan or preview task",
    icon: CodeBracketIcon,
    text: "Grant this POC scoped approved runner and pipeline, SonarQube, Veracode, container scan and JFrog profiles. Identify the named service identity, approved quality profiles, permitted repository and branch, evidence of grants and expiry. No production deployment.",
  },
  {
    id: "dev",
    number: "03",
    title: "India development environment",
    shortTitle: "Development environment",
    description: "Runtime, registry and private network.",
    owner: "MetLife IT / Cloud and Network",
    route: "MetLife cloud and network support",
    needed: "Before the deployed preview build",
    icon: CloudIcon,
    text: "Provide approved India development capacity, scoped registry push/pull and private network/DNS routes for this POC preview. Supply the approved environment, endpoint, named identity, scope, expiry and grant evidence. No SIT, UAT or production access for AIAE.",
  },
  {
    id: "reviewers",
    number: "04",
    title: "Preview reviewer access",
    shortTitle: "Reviewer access",
    description: "Named reviewers for the application preview.",
    owner: "MetLife IT / Identity Owner",
    route: "MetLife identity support",
    needed: "Before MetLife reviews the deployed preview",
    icon: UserGroupIcon,
    text: "Create or grant the Entra group for named MetLife business reviewers of this POC preview only. Confirm the group, reviewer list, preview URL scope, grant evidence and expiry.",
  },
  {
    id: "integration",
    number: "05",
    title: "System integrations",
    shortTitle: "System integrations",
    description: "Approved APIs and separate model access.",
    owner: "MetLife IT / MetIQ and data owners",
    route: "MetLife integration and data support",
    needed: "Before the linked system integration task",
    icon: LinkIcon,
    text: "Provide the separate lead nurturing system MetIQ consumer, certificate and Key Vault credential, regional sample-data store, and approved system SSO/TLS scope. Allow at least seven days for MetIQ. Never paste secrets into AIAE.",
  },
  {
    id: "security",
    number: "06",
    title: "Runtime security profile",
    shortTitle: "Runtime security",
    description: "Identity, certificates and security controls.",
    owner: "MetLife IT / Security",
    route: "MetLife security support",
    needed: "Before the linked runtime-security task",
    icon: ShieldCheckIcon,
    text: "Provide the approved runtime security profile and coverage for the lead nurturing system, with named identity, scope, expiry and verification evidence.",
  },
];

function AccessRequestDrawer({ onClose }) {
  const [selectedId, setSelectedId] = useState("source");
  const [copied, setCopied] = useState(false);
  const selected = ACCESS_REQUESTS.find((request) => request.id === selectedId) ?? ACCESS_REQUESTS[0];
  const SelectedIcon = selected.icon;

  const copyText = async () => {
    try {
      await navigator.clipboard.writeText(selected.text);
    } catch {
      const textarea = document.querySelector("#access-request-text");
      textarea?.focus();
      textarea?.select();
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <Drawer
      title="Access request notes"
      description="Supporting notes for MetLife IT"
      onClose={onClose}
      width={820}
      bodyClassName="!px-0 !py-0"
    >
      <div className="grid h-full min-h-[620px] lg:grid-cols-[280px_minmax(0,1fr)]">
        <aside className="border-b border-line bg-n-25 p-4 lg:border-r lg:border-b-0">
          <div className="flex items-center justify-between">
            <div>
              <p className="eyebrow">Request library</p>
              <h3 className="mt-1 text-[15px] leading-5 font-semibold text-ink">Choose an access need</h3>
            </div>
            <span className="tag">{ACCESS_REQUESTS.length}</span>
          </div>
          <div className="mt-3 space-y-1.5">
            {ACCESS_REQUESTS.map((request) => {
              const Icon = request.icon;
              const active = selected.id === request.id;
              return (
                <button
                  key={request.id}
                  type="button"
                  onClick={() => setSelectedId(request.id)}
                  aria-pressed={active}
                  className={`flex w-full items-center gap-3 rounded-card border px-3 py-3 text-left transition-colors ${active ? "border-ai-500 bg-ai-50/70" : "border-transparent bg-surface hover:border-line"}`}
                >
                  <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${active ? "bg-ai-100 text-ai-700" : "bg-n-100 text-ink-3"}`}><Icon className="h-4 w-4" {...ICON} /></span>
                  <span className="min-w-0 flex-1"><span className="block text-[13px] font-semibold text-ink">{request.shortTitle}</span><span className="mt-0.5 block text-[11px] leading-4 text-ink-3">{request.description}</span></span>
                  <ChevronRightIcon className="h-4 w-4 shrink-0 text-ink-3" {...ICON} />
                </button>
              );
            })}
          </div>
        </aside>

        <section className="flex min-w-0 flex-col p-5 sm:p-6">
          <header className="flex items-start justify-between gap-4">
            <div>
              <p className="eyebrow">Request {selected.number} / 06</p>
              <h3 className="mt-1 text-[18px] leading-6 font-semibold text-ink">{selected.title}</h3>
            </div>
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-card border border-line bg-n-25 text-ai-700"><SelectedIcon className="h-5 w-5" {...ICON} /></span>
          </header>

          <dl className="mt-5 grid gap-px overflow-hidden rounded-card border border-line bg-line sm:grid-cols-2">
            <div className="bg-surface px-4 py-3"><dt className="eyebrow">Request owner</dt><dd className="mt-1 text-[13px] font-medium text-ink">{selected.owner}</dd></div>
            <div className="bg-surface px-4 py-3"><dt className="eyebrow">Support route</dt><dd className="mt-1 text-[13px] font-medium text-ink">{selected.route}</dd></div>
            <div className="bg-surface px-4 py-3 sm:col-span-2"><dt className="eyebrow">Needed before</dt><dd className="mt-1 text-[13px] font-medium text-ink">{selected.needed}</dd></div>
          </dl>

          <div className="mt-5">
            <div className="mb-2 flex items-center justify-between"><label htmlFor="access-request-text" className="text-[13px] font-semibold text-ink">Prepared request text</label><span className="text-[11px] text-ink-3">Ready to copy</span></div>
            <textarea id="access-request-text" readOnly value={selected.text} rows={7} className="w-full resize-none rounded-card border border-line bg-surface px-3 py-3 text-[13px] leading-5 text-ink-2" />
            <div className="mt-3 flex items-center justify-between gap-3">
              <p className="flex items-center gap-1.5 text-[11px] text-ink-3"><DocumentTextIcon className="h-3.5 w-3.5" {...ICON} />Review the scope before submission.</p>
              <button type="button" onClick={copyText} className="btn btn--primary btn--sm"><ClipboardDocumentIcon className="h-4 w-4" {...ICON} />{copied ? "Copied" : "Copy request text"}</button>
            </div>
          </div>

          <div className="mt-auto pt-5">
            <div className="flex items-start gap-3 rounded-card border border-line bg-n-25 px-4 py-3">
              <UserGroupIcon className="mt-0.5 h-5 w-5 shrink-0 text-ai-700" {...ICON} />
              <div><p className="text-[13px] font-semibold text-ink">MetLife IT submits and confirms access</p><p className="mt-0.5 text-[12px] leading-5 text-ink-2">Use MetLife's support process. Keep the approval reference with the linked work.</p></div>
            </div>
          </div>
        </section>
      </div>
    </Drawer>
  );
}