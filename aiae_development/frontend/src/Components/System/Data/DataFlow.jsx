import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ArrowsPointingOutIcon,
  ChatBubbleLeftRightIcon,
  CheckIcon,
  CircleStackIcon,
  ArrowsRightLeftIcon,
  DocumentTextIcon,
  MapIcon,
  ShieldCheckIcon,
  SignalIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { dataFlow, dataFlowGraph } from "../../../data/mockData";
import { flowProgress } from "./dataProgress";

const ICON = { strokeWidth: 1.75 };

const TONE_ICON = {
  data: DocumentTextIcon,
  decision: ArrowsRightLeftIcon,
  system: SignalIcon,
  step: null,
};

const COLUMNS = (stages) =>
  `var(--lane) repeat(${stages}, 208px)`;
const tracedSystems = new Set();

function FlowCard({ card, register, highlighted }) {
  const Icon = TONE_ICON[card.tone] ?? null;

  return (
    <div
      ref={(node) => register(node, card.id)}
      className={`rounded-ctl border bg-surface px-2.5 py-2 transition-shadow duration-150 ${
        highlighted ? "border-blue-500 shadow-md" : "border-line shadow-xs"
      }`}
    >
      <p className="flex items-center gap-1.5 text-[12px] leading-4 font-semibold text-ink">
        {Icon && (
          <span className="grid h-5 w-5 shrink-0 place-items-center rounded-xs bg-n-100 text-ink-2">
            <Icon className="h-3 w-3" {...ICON} />
          </span>
        )}
        <span className="min-w-0 flex-1">{card.title}</span>
      </p>

      {card.body && (
        <p className="mt-1 text-[11px] leading-4 text-ink-3">{card.body}</p>
      )}

      {card.req?.length > 0 && (
        <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-1 p-0">
          {card.req.map((req) => (
            <li
              key={req}
              className="rounded-xs border border-ai-200 bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] leading-4 font-medium text-blue-700"
            >
              {req}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function FlowConnector({ from, to, bend, arrow, hot }) {
  if (!from || !to) return null;

  const head = to.x > from.x ? 1 : -1;
  const size = hot ? 6 : 4.5;

  return (
    <g>
      <path
        d={`M ${from.x} ${from.y} H ${bend} V ${to.y} H ${to.x}`}
        fill="none"
        stroke="var(--text-3)"
        strokeWidth={hot ? 2.5 : 1.5}
        strokeDasharray="0.1 4"
        strokeLinecap="round"
        style={{ transition: "stroke-width 150ms" }}
      />

      {arrow && (
        <path
          d={`M ${to.x - head * size} ${to.y - size * 0.8} L ${to.x} ${to.y} L ${
            to.x - head * size
          } ${to.y + size * 0.8}`}
          fill="none"
          stroke="var(--text-3)"
          strokeWidth={hot ? 2.5 : 1.5}
          strokeLinecap="round"
          strokeLinejoin="round"
          style={{ transition: "stroke-width 150ms" }}
        />
      )}
    </g>
  );
}

function FlowLabel({ from, to, bend, label }) {
  if (!label || !from || !to) return null;

  const top = Math.min(from.y, to.y) - 13;
  const width = label.length * 5.4 + 14;

  return (
    <g>
      <rect
        x={bend - width / 2}
        y={top}
        width={width}
        height="18"
        rx="9"
        fill="var(--bg-surface)"
        stroke="var(--border)"
      />
      <text
        x={bend}
        y={top + 12.5}
        textAnchor="middle"
        fontSize="10.5"
        fill="var(--text-2)"
      >
        {label}
      </text>
    </g>
  );
}

function Pipeline({ bare = false }) {
  const { cards, edges } = dataFlowGraph;
  const scroller = useRef(null);
  const board = useRef(null);
  const cardNodes = useRef(new Map());
  const [wires, setWires] = useState([]);
  const [open, setOpen] = useState(null);
  const [hovered, setHovered] = useState(null);
  const [atEnd, setAtEnd] = useState(false);

  const register = useCallback((node, id) => {
    if (node) cardNodes.current.set(id, node);
    else cardNodes.current.delete(id);
  }, []);


  const measure = useCallback(() => {
    const frame = board.current?.getBoundingClientRect();
    if (!frame) return;

    const track = scroller.current;
    if (track) {
      setAtEnd(track.scrollLeft + track.clientWidth >= track.scrollWidth - 2);
    }

    setWires(
      edges
        .map((edge) => {
          const from = cardNodes.current.get(edge.from);
          const to = cardNodes.current.get(edge.to);
          if (!from || !to) return null;

          const a = from.getBoundingClientRect();
          const b = to.getBoundingClientRect();

          const exit = a.right - frame.left;
          const across = b.left - frame.left > exit;

          const bend = across ? (exit + b.left - frame.left) / 2 : exit + 20;

          return {
            ...edge,
            fromId: edge.from,
            toId: edge.to,
            control: edge.kind === "control",
            from: { x: exit, y: a.top + a.height / 2 - frame.top },
            to: {
              x: across ? b.left - frame.left : b.right - frame.left,
              y: b.top + b.height / 2 - frame.top,
            },
            bend,
          };
        })
        .filter(Boolean),
    );
  }, [edges]);

  useLayoutEffect(() => {
    measure();
  }, [measure]);

  useEffect(() => {
    const node = board.current;
    if (!node) return undefined;

    const observer = new ResizeObserver(measure);
    observer.observe(node);

    const scrollerNode = scroller.current;
    scrollerNode?.addEventListener("scroll", measure, { passive: true });

    return () => {
      observer.disconnect();
      scrollerNode?.removeEventListener("scroll", measure);
    };
  }, [measure]);

  const reading = hovered ?? open;

  const touches = useCallback(
    (a, b) =>
      (a === reading && b !== reading) || (b === reading && a !== reading),
    [reading],
  );

  const inPath = useCallback(
    (id) => reading !== null && edges.some((edge) => touches(edge.from, id)),
    [edges, reading, touches],
  );

  return (
    <div
      className={`${bare ? "my-auto" : "border-t border-line"} px-5 py-4 sm:px-6`}
    >
      <div
        ref={scroller}
        className={`overflow-x-auto pb-2 ${
          atEnd
            ? ""
            : "[mask-image:linear-gradient(to_right,#000_calc(100%-40px),transparent)]"
        }`}
      >
        <div
          ref={board}
          className="relative w-max min-w-full [--lane:96px] sm:[--lane:132px]"
        >
          <div
            className="grid gap-6"
            style={{ gridTemplateColumns: COLUMNS(dataFlow.stages.length) }}
          >
            <p className="eyebrow sticky left-0 z-30 self-end bg-surface pb-2 pl-1">
              Lane
            </p>
            {dataFlow.stages.map((stage, index) => (
              <p key={stage.id} className="flex items-center gap-1.5 pb-2">
                <span
                  aria-hidden="true"
                  className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-primary text-[10px] font-bold text-white"
                >
                  {index + 1}
                </span>
                <span className="text-[12px] font-semibold text-ink">
                  {stage.label}
                </span>
              </p>
            ))}
          </div>

          <div className="pointer-events-none absolute inset-0 z-0">
            <svg className="h-full w-full" aria-hidden="true">
              {wires.map((wire) => (
                <FlowConnector
                  key={`${wire.from.id}-${wire.to.id}`}
                  {...wire}
                  hot={touches(wire.fromId, wire.toId)}
                  arrow={wire.control}
                />
              ))}
            </svg>
          </div>

          <div className="pointer-events-none absolute inset-0 z-20">
            <svg className="h-full w-full" aria-hidden="true">
              {wires.map((wire) => (
                <FlowLabel key={`${wire.from.id}-${wire.to.id}`} {...wire} />
              ))}
            </svg>
          </div>

          <div className="relative z-10 grid gap-2">
            {dataFlow.lanes.map((lane) => (
              <div
                key={lane.id}
                className="grid items-start gap-6"
                style={{ gridTemplateColumns: COLUMNS(dataFlow.stages.length) }}
              >
                <p className="sticky left-0 z-30 rounded-ctl bg-n-100 px-3 py-2 text-[12px] leading-4 font-semibold text-ink-2">
                  {lane.label}
                </p>

                {dataFlow.stages.map((stage) => {
                  const here = cards.filter(
                    (card) => card.stage === stage.id && card.lane === lane.id,
                  );

                  return (
                    <div
                      key={stage.id}
                      className={`min-h-[88px] rounded-ctl border border-dashed p-1.5 ${
                        here.length ? "border-transparent" : "border-line/70"
                      }`}
                    >
                      <div className="flex flex-col gap-2">
                        {here.map((card) => (
                          <button
                            key={card.id}
                            type="button"
                            onClick={() =>
                              setOpen(open === card.id ? null : card.id)
                            }
                            aria-pressed={open === card.id}
                            onMouseEnter={() => setHovered(card.id)}
                            onMouseLeave={() => setHovered(null)}
                            onFocus={() => setHovered(card.id)}
                            onBlur={() => setHovered(null)}
                            className="block w-full cursor-pointer text-left"
                          >
                            <FlowCard
                              card={card}
                              register={register}
                              dimmed={Boolean(reading) && !inPath(card.id)}
                              highlighted={
                                open === card.id || inPath(card.id)
                              }
                            />
                          </button>
                        ))}
                      </div>
                    </div>
                  );
                })}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

function StageContract({ stage, number }) {
  return (
    <article className="card card--flush flex flex-col px-4 py-3.5">
      <header className="flex items-center gap-2">
        <span
          aria-hidden="true"
          className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-primary text-[10px] font-bold text-white"
        >
          {number}
        </span>
        <h4 className="text-[13px] leading-5 font-semibold text-ink">
          {stage.label}
        </h4>
      </header>

      <p className="mt-2 text-[12px] leading-5 text-ink-2">{stage.does}</p>

      <dl className="m-0 mt-3 flex flex-col gap-2">
        {[
          ["Reads", stage.reads, "text-blue-800 bg-blue-50 border-blue-100"],
          [
            "Writes",
            stage.writes,
            "text-success-700 bg-success-50 border-success-200",
          ],
        ].map(([label, refs, tone]) => (
          <div key={label}>
            <dt className="eyebrow">{label}</dt>
            <dd className="m-0 mt-1 flex flex-wrap gap-1">
              {refs.map((ref) => (
                <span
                  key={ref}
                  className={`rounded-xs border px-1.5 py-0.5 font-mono text-[10px] leading-4 ${tone}`}
                >
                  {ref}
                </span>
              ))}
            </dd>
          </div>
        ))}
      </dl>

      {stage.rules?.length > 0 && (
        <ul className="m-0 mt-3 flex list-none flex-col gap-1.5 p-0">
          {stage.rules.map((rule) => (
            <li
              key={rule}
              className="flex items-start gap-1.5 text-[11px] text-ink-3"
            >
              <ShieldCheckIcon
                className="mt-0.5 h-3 w-3 shrink-0 text-ink-300"
                aria-hidden="true"
                {...ICON}
              />
              <span>{rule}</span>
            </li>
          ))}
        </ul>
      )}
    </article>
  );
}

export default function DataFlow({
  system,
  onRequestChanges,
  onApprove,
  onContinueToModel,
  approved = false,
}) {
  const location = useLocation();

  const [tracing, setTracing] = useState(
    () =>
      location.state?.startFlow === true && !tracedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [fullScreen, setFullScreen] = useState(false);

  useEffect(() => {
    if (!tracing) return undefined;

    const total = dataFlow.prepareSteps.length;
    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, total)),
      620,
    );
    const done = setTimeout(() => {
      tracedSystems.add(system.id);
      setTracing(false);
    }, 620 * (total + 1));

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [tracing, system.id]);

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

  const links = dataFlowGraph.edges.length;

  const approve = useCallback(() => {
    flowProgress.write(system.id, { approved: true });
    onApprove?.();
  }, [system.id, onApprove]);

  if (tracing) {
    return (
      <Loader
        title="Tracing lead data flow in progress"
        subtitle="Connecting lead ingress channels, identity checks, journey routing, and CRM handoff contracts."
        lines={dataFlow.prepareSteps}
        current={step}
        agent={{
          title: "Data Flow agent",
          icon: MapIcon,
          desc: "Validates stage-by-stage data contracts, opt-in gates, and cadence scheduling",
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
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-blue-500" />
              AIAE Data Design · Phase 3
            </p>
            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              End-to-End Data Flow
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Trace how customer records flow through capture, deduplication,
              consent checks, nurture journeys, and CRM handoff.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2">
            {[
              { label: "Stages", value: dataFlow.stages.length },
              { label: "Data Links", value: links },
              { label: "Status", value: approved ? "Approved" : "Verified" },
            ].map((stat) => (
              <div
                key={stat.label}
                className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:min-w-[86px] sm:px-3"
              >
                <dt className="eyebrow">{stat.label}</dt>
                <dd className="mt-1 text-[15px] leading-5 font-semibold text-ink tabular-nums">
                  {stat.value}
                </dd>
              </div>
            ))}
          </dl>
        </header>

        <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 sm:px-6">
          <h3 className="flex items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
            Pipeline Stages
            <span className="rounded-full bg-n-100 px-2 py-0.5 text-[12px] font-semibold text-ink-2 tabular-nums">
              {dataFlow.stages.length}
            </span>
          </h3>

          <div className="flex flex-wrap items-center gap-3">
            <p className="text-[13px] leading-5 text-ink-3">
              Visual lifecycle graph and per-stage input/output data contracts.
            </p>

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
          </div>
        </div>

        <Pipeline />

        <section className="border-t border-line px-5 py-4 sm:px-6">
          <h3 className="flex items-center gap-1.5 text-[14px] leading-5 font-semibold text-ink">
            <CircleStackIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
            Stage Input &amp; Output Contracts
          </h3>
          <p className="mt-0.5 text-[13px] leading-5 text-ink-3">
            {dataFlow.everyStep}
          </p>

          <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {dataFlow.stages.map((stage, index) => (
              <StageContract key={stage.id} stage={stage} number={index + 1} />
            ))}
          </div>
        </section>

        <footer className="flex flex-col gap-3 border-t border-line px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              Review &amp; sign off
            </p>
            <p className="mt-0.5 max-w-[460px] text-[13px] leading-5 text-ink-3">
              Verify that data ingress, journey triggers, and downstream handoffs
              match your architecture before checking the ER Diagram.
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
                  onClick={approve}
                  className="btn btn--approve"
                >
                  <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Approve Data Flow
                  <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                </button>
              </>
            ) : (
              <button
                type="button"
                onClick={onContinueToModel}
                className="btn btn--primary"
              >
                Continue to ER Diagram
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
    aria-label="Data flow · Pipeline"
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
          Data flow · Pipeline
        </p>
        <p className="truncate text-[12px] leading-4 text-ink-3">
          Visual lifecycle graph and per-stage input/output data contracts.
        </p>
      </div>
      <span className="tag hidden md:inline-flex">
        {dataFlow.stages.length} stages
      </span>
      <span className="tag hidden md:inline-flex">{links} data links</span>
      <span className="tag hidden md:inline-flex" data-tone="success">
        <CheckIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
        {approved ? "Approved" : "Verified"}
      </span>
    </header>

    <div className="flex min-h-0 flex-1 flex-col overflow-auto bg-surface">
      <Pipeline bare />
    </div>
  </div>
)}
    </div>
  );
}
