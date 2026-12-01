import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import {
  ArrowDownTrayIcon,
  ArrowRightIcon,
  ArrowUpTrayIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  ChevronDownIcon,
  CircleStackIcon,
  ClockIcon,
  CloudIcon,
  CodeBracketIcon,
  CpuChipIcon,
  DevicePhoneMobileIcon,
  DocumentTextIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  PhotoIcon,
  KeyIcon,
  LockClosedIcon,
  MapIcon,
  RectangleGroupIcon,
  ServerIcon,
  ShieldCheckIcon,
  Squares2X2Icon,
  UserGroupIcon,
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
import PageHeader from "../../Layout/PageHeader";
import { solutionViews } from "./solutionDesign";
import Drawer from "../../../util/Drawer";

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
  "shield-check": ShieldCheckIcon,
  "check-circle": ShieldCheckIcon,
  "file-text": DocumentTextIcon,
  "file-search": DocumentTextIcon,
  workflow: RectangleGroupIcon,
  history: ClockIcon,
  "chart-bar": CpuChipIcon,
  "list-check": DocumentTextIcon,
  code: CodeBracketIcon,
  systems: ServerIcon,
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
  const [path, labelX, labelY] = getSmoothStepPath({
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
        label={data.label} labelX={labelX} labelY={labelY}
        labelStyle={{fill:"var(--text-2)", fontSize:10}} labelBgStyle={{fill:"var(--bg-surface)"}}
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

function ComponentPanel({ part }) {
  const detail = { ...componentDetail.parts[part.id], ...part };

  return (
    <aside
      aria-label="Component details"
      className="absolute inset-0 z-10 flex w-full max-w-full flex-col border-l border-line bg-surface/95 shadow-lg backdrop-blur-sm"
    >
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

        {part.agents?.length > 0 && <section className="mb-4"><p className={DETAIL_SECTION.heading}>Agents in this component</p><ul className="mt-2 space-y-2 text-[12px] leading-5 text-ink-2">{part.agents.map(agent => <li key={typeof agent === "string" ? agent : agent.label}><strong className="font-semibold text-ink">{typeof agent === "string" ? agent : agent.label}</strong>{typeof agent === "object" && <p>{agent.does}</p>}</li>)}</ul></section>}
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
  const xml = value => String(value).replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
  const W = 1100;
  const H = Math.max(...view.bands.map(band => band.y + band.h)) + 84;
  const subtitle = (y, text) =>
    `<text x="16" y="${y}" font-size="11" fill="#6b7785">${text}</text>`;

  const bands = view.bands
    .map(
      (band) => `<g>
      <rect x="${band.x}" y="${band.y}" width="${band.w}" height="${band.h}" rx="8" fill="#f7f9fb" stroke="#d9dee5" stroke-dasharray="5 4" />
      <text x="${band.x + 12}" y="${band.y + 16}" font-size="11" font-weight="600" fill="#6b7785">${xml(band.label)}</text>
    </g>`,
    )
    .join("");

  const parts = view.tiers[0].nodes
    .map((part) => {
      const w = part.w ?? NODE_W;
      return `<g>
      <rect x="${part.x}" y="${part.y}" width="${w}" height="${NODE_H}" rx="6" fill="#ffffff" stroke="#d9dee5" />
      <text x="${part.x + 10}" y="${part.y + 22}" font-size="12" font-weight="600" fill="#1d2b3a">${xml(part.title)}</text>
      <text x="${part.x + 10}" y="${part.y + 38}" font-size="11" fill="#6b7785">${xml(part.sub)}</text>
      <text x="${part.x + 10}" y="${part.y + 62}" font-size="10" fill="#7c5cff">${(part.reqs ?? []).join(" · ")}</text>
      <text x="${part.x + 10}" y="${part.y + 80}" font-size="10" fill="#a16207">${part.badge ?? ""}</text>
    </g>`;
    })
    .join("");

  const wires = view.tiers[0].edges
    .map(([from, to, out, into]) => {
      const a = view.tiers[0].nodes.find((part) => part.id === from);
      const b = view.tiers[0].nodes.find((part) => part.id === to);
      if (!a || !b) return "";

      const x1 = out === "right" ? a.x + (a.w ?? NODE_W) : out === "left" ? a.x : a.x + (a.w ?? NODE_W) / 2;
      const y1 = out === "bottom" ? a.y + NODE_H : out === "top" ? a.y : a.y + NODE_H / 2;
      const x2 = into === "left" ? b.x : into === "right" ? b.x + (b.w ?? NODE_W) : b.x + (b.w ?? NODE_W) / 2;
      const y2 = into === "top" ? b.y : into === "bottom" ? b.y + NODE_H : b.y + NODE_H / 2;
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
  <text x="16" y="34" font-size="15" font-weight="600" fill="#1d2b3a">${xml(view.title)}</text>
  ${subtitle(52, xml(view.blurb))}
  <g transform="translate(0 64)">${bands}
  ${parts}
  ${wires}</g>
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
      const detail = { ...componentDetail.parts[part.id], ...part };

      lines.push(`  ${part.title}`);
      lines.push(`    ${part.sub}`, `    Purpose: ${detail.what ?? part.sub}`);
      (part.agents ?? []).forEach(agent => lines.push(`    Agent: ${typeof agent === "string" ? agent : agent.label + " — " + agent.does}`));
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

const FIT_FLOOR = 0.1;

/** Frames the whole plan once the canvas knows how big it is. */
function FitOnMount() {
  const { fitView } = useReactFlow();
  const marker = useRef(null);

  useEffect(() => {
    let frame;
    const fit = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => fitView({padding:0.06, minZoom:FIT_FLOOR})); };
    const canvas = marker.current?.closest('.react-flow');
    const observer = new ResizeObserver(fit);
    if (canvas) observer.observe(canvas);
    fit();
    return () => { cancelAnimationFrame(frame); observer.disconnect(); };
  }, [fitView]);

  return <span ref={marker} hidden />;
}


function ArchitectureCanvas({ view, nodes, edges, lit, openPart, onOpenPart, onClear, className = "" }) {
  return (
    <div className={`relative min-h-0 ${className}`}>
      <ReactFlowProvider>
        <ReactFlow
          key={view.id}
          nodes={nodes}
          edges={edges}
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
          minZoom={0.1}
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
  approved = false,
}) {
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const viewId = searchParams.get("kind") === "ai" ? "ai" : "infrastructure";
  const setViewId = (id) => setSearchParams(current => { const next = new URLSearchParams(current); next.set("kind", id === "ai" ? "ai" : "infra"); return next; });
  const views = useMemo(() => solutionViews(system.marketCode, componentDetail.parts), [system.marketCode]);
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
    const previouslyFocused = document.activeElement;
    const dialog = document.querySelector('[data-solution-fullscreen]');
    dialog?.querySelector('button')?.focus();
    const escape = (event) => {
      if (document.querySelector('.drawer-panel')) return;
      if (event.key === "Escape") setFullScreen(false);
      if (event.key === "Tab" && dialog) {
        const items = [...dialog.querySelectorAll('button, a[href], input, select, textarea, [tabindex="0"]')].filter(item => item.getClientRects().length);
        const first = items[0], last = items.at(-1);
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last?.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first?.focus(); }
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    document.addEventListener("keydown", escape);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", escape);
      previouslyFocused?.focus();
    };
  }, [fullScreen]);

  const view = views.find((entry) => entry.id === viewId);
  const tier = view?.tiers[0];

  const { nodes, edges } = useMemo(() => {
    const touched = new Set();

    if (litId) {
      touched.add(litId);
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
      edges: tier.edges.map(([from, to, out, into, label, kind], index) => ({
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
        data: { label, kind, lit: touched.has(from) && touched.has(to) },
      })),
    };
  }, [view, tier, litId]);

  if (drawing) {
    return (
      <Loader
        title="Architecture in progress"
        subtitle="Creating the system architecture from approved requirements and data flows."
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
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
        <nav aria-label="Architecture views" className="grid w-full grid-cols-2 gap-1 rounded-card border border-line bg-surface p-1 sm:w-fit">
          {views.map(entry => {
            const Icon = entry.id === "ai" ? CpuChipIcon : CloudIcon;
            return <button key={entry.id} type="button" aria-pressed={viewId === entry.id}
              onClick={() => {setViewId(entry.id); setLitId(null); setOpenPart(null);}}
              className={`flex min-h-11 min-w-0 items-center justify-center gap-2 rounded-ctl border px-2 py-2 text-[12px] font-semibold sm:text-[13px] ${viewId === entry.id ? "accent-chip" : "border-transparent text-ink-3 hover:bg-n-25"}`}>
              <Icon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON}/><span>{entry.title}</span>
            </button>;
          })}
        </nav>
      <article className="card overflow-hidden px-0 py-0">
        <PageHeader
          eyebrow="Solution Design"
          title={view.title}
          subtitle={view.blurb}
          approvalStatus={approved ? "approved" : "draft"}
          approvalLabel={approved ? "Approved" : "Draft"}
          system={system}
        />

        <div className="flex flex-wrap items-center justify-end gap-2 px-4 py-3 sm:px-6">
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

        <footer className="flex flex-wrap items-center justify-end gap-2 border-t border-line px-4 py-4 sm:px-6">
          {approved ? <span className="tag" data-tone="success">Approved</span> : <>
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary">Request changes</button>
            <button type="button" onClick={onApprove} className="btn btn--approve">Approve</button>
          </>}
        </footer>
      </article>

      {fullScreen && (
        <div
          data-solution-fullscreen
          role="dialog"
          aria-modal="true"
          aria-label={`Architecture · ${view.title}`}
          className="fixed inset-0 z-[60] flex flex-col bg-page"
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
              {system.marketCode === "JP" ? "Japan" : "India"} · Proposed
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

      {openPart && tier.nodes.some(part => part.id === openPart) && <Drawer title={tier.nodes.find(part => part.id === openPart).title} description={view.title} onClose={() => setOpenPart(null)} width={480} bodyClassName="relative !p-0">
        <div className="relative h-full min-h-[540px]"><ComponentPanel key={openPart} part={tier.nodes.find(part => part.id === openPart)} onClose={() => setOpenPart(null)} /></div>
      </Drawer>}
    </div>
  );
}
