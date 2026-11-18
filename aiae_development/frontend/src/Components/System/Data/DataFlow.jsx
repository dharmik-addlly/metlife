import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowsPointingOutIcon,
  CheckIcon,
  ArrowsRightLeftIcon,
  DocumentTextIcon,
  ExclamationTriangleIcon,
  ListBulletIcon,
  MapIcon,
  ShieldCheckIcon,
  SignalIcon,
  ArrowLeftIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { dataFlow, dataFlowGraph, flowGate } from "../../../data/mockData";
import { flowProgress, mappingProgress } from "./dataProgress";
import SignoffGate from "../SignoffGate";
import { stageIssues, stageState } from "./flowIssues";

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

/** What a stage's state says on its card in the diagram. */
const FLAG = {
  attention: { text: "Needs a decision", tone: "warning" },
  held: { text: "Part of it is held", tone: "info" },
};

function FlowCard({ card, flag, register, highlighted }) {
  const Icon = TONE_ICON[card.tone] ?? null;
  const shown = flag ? FLAG[flag] : null;

  return (
    <div
      ref={(node) => register(node, card.id)}
      className={`rounded-ctl border bg-surface px-2.5 py-2 transition-shadow duration-150 ${
        highlighted
          ? "border-blue-500 shadow-md"
          : shown?.tone === "warning"
            ? "border-warning-200 shadow-xs"
            : "border-line shadow-xs"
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

      {shown && (
        <p className="mt-1.5">
          <span className="tag" data-tone={shown.tone}>
            {shown.text}
          </span>
        </p>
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

function Pipeline({ bare = false, flags = {} }) {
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
                              flag={card.lane === "sys" ? flags[card.stage] : null}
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

/** One field a stage reads or writes, marked when the mapping holds or has not settled it. */
function FieldChip({ field, tone, issue }) {
  const base = "rounded-xs border px-1.5 py-0.5 font-mono text-[12px] leading-4";

  if (issue?.kind === "held") {
    return (
      <span
        title={issue.text}
        className={`${base} border-line bg-n-50 text-ink-3 line-through`}
      >
        {field}
      </span>
    );
  }

  if (issue) {
    return (
      <span
        title={issue.text}
        className={`${base} border-warning-200 bg-warning-50 text-warning-700`}
      >
        {field}
      </span>
    );
  }

  return <span className={`${base} ${tone}`}>{field}</span>;
}

/** One stage: what it does, what it reads and writes, who owns it, and what happens when it fails. */
function StageContract({ stage, number, issues }) {
  const state = stageState(issues);
  const issueOf = (ref) => issues.find((issue) => issue.ref === ref);

  return (
    <article
      id={`stage-${stage.id}`}
      className="card card--flush flex scroll-mt-28 flex-col px-4 py-4"
    >
      <header className="flex flex-wrap items-center gap-2">
        <span
          aria-hidden="true"
          className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-primary text-[11px] font-bold text-on-solid"
        >
          {number}
        </span>
        <h4 className="min-w-0 flex-1 text-[15px] leading-6 font-semibold text-ink">
          {stage.label}
        </h4>
        {state === "attention" && (
          <span className="tag shrink-0" data-tone="warning">Needs a decision</span>
        )}
        {state === "held" && (
          <span className="tag shrink-0" data-tone="info">Part of it is held</span>
        )}
      </header>

      <p className="mt-2 text-[13px] leading-5 text-ink-2">{stage.does}</p>

      <dl className="m-0 mt-3 flex flex-col gap-2.5">
        {[
          ["Reads", stage.reads, "text-blue-800 bg-blue-50 border-blue-100"],
          ["Writes", stage.writes, "text-success-700 bg-success-50 border-success-200"],
        ].map(([label, refs, tone]) => (
          <div key={label}>
            <dt className="eyebrow">{label}</dt>
            <dd className="m-0 mt-1 flex flex-wrap gap-1">
              {refs.map((ref) => (
                <FieldChip key={ref} field={ref} tone={tone} issue={issueOf(ref)} />
              ))}
            </dd>
          </div>
        ))}
      </dl>

      {issues.length > 0 && (
        <ul className="m-0 mt-3 flex list-none flex-col gap-1.5 p-0">
          {issues.map((issue) => (
            <li
              key={issue.ref}
              className={`flex items-start gap-1.5 rounded-ctl border px-2.5 py-2 text-[12px] leading-[18px] ${
                issue.kind === "held"
                  ? "border-line bg-n-25 text-ink-2"
                  : "border-warning-200 bg-warning-50 text-warning-700"
              }`}
            >
              <ExclamationTriangleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
              <span>{issue.text}</span>
            </li>
          ))}
        </ul>
      )}

      {stage.rules?.length > 0 && (
        <ul className="m-0 mt-3 flex list-none flex-col gap-1.5 p-0">
          {stage.rules.map((rule) => (
            <li key={rule} className="flex items-start gap-1.5 text-[12px] leading-5 text-ink-2">
              <ShieldCheckIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
              <span>{rule}</span>
            </li>
          ))}
        </ul>
      )}

      <dl className="m-0 mt-4 grid gap-2 border-t border-line pt-3 text-[12px] leading-5 sm:grid-cols-[auto_minmax(0,1fr)] sm:gap-x-3 [&>dd]:m-0">
        <dt className="eyebrow self-start pt-0.5">Owner</dt>
        <dd className="text-ink">{stage.owner}</dd>
        <dt className="eyebrow self-start pt-0.5">If it fails</dt>
        <dd className="text-ink-2">{stage.ifFails}</dd>
      </dl>
    </article>
  );
}

export default function DataFlow({
  system,
  onRequestChanges,
  onContinueToModel,
}) {
  const location = useLocation();
  const navigate = useNavigate();

  const flowState = flowProgress.use(system.id);
  const mappingState = mappingProgress.use(system.id);
  const approved = Boolean(flowState.approved);
  const signoffs = flowState.signoffs ?? {};
  const decisions = mappingState.decisions ?? {};
  const resolved = mappingState.resolved ?? [];

  const [tracing, setTracing] = useState(
    () =>
      location.state?.startFlow === true && !tracedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [fullScreen, setFullScreen] = useState(false);
  const [tab, setTab] = useState("diagram");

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

  /* Each stage, checked against what Field mapping decided. */
  const stages = dataFlow.stages.map((stage) => {
    const issues = stageIssues(stage, decisions, resolved);
    return { stage, issues, state: stageState(issues) };
  });
  const flags = Object.fromEntries(
    stages.filter((entry) => entry.state !== "ready").map((entry) => [entry.stage.id, entry.state]),
  );
  const attention = stages.filter((entry) => entry.state === "attention");
  const held = stages.filter((entry) => entry.state === "held");
  const mappingApproved = Boolean(mappingState.approved);

  /** One owner approves. When every owner has, the flow is approved and locked. */
  const sign = useCallback(
    (roleId) =>
      flowProgress.write(system.id, (current) => {
        if (current.signoffs?.[roleId]) return current;

        const next = {
          ...(current.signoffs ?? {}),
          [roleId]: { at: new Date().toISOString() },
        };

        return {
          ...current,
          signoffs: next,
          approved: flowGate.signers.every((signer) => next[signer.id]),
        };
      }),
    [system.id],
  );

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
            <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-2">
              How a lead&rsquo;s data moves from capture to sales handoff: what each
              stage reads, what it writes, who owns it and what happens when it
              fails. It is built from the approved field mapping.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2">
            {[
              { label: "Stages", value: dataFlow.stages.length },
              { label: "Need a decision", value: attention.length },
              { label: "Status", value: approved ? "Approved" : "In review" },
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

        {attention.length > 0 ? (
          <div role="status" className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-warning-200 bg-warning-50 px-5 py-3 sm:px-6">
            <ExclamationTriangleIcon className="h-4 w-4 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
            <p className="min-w-0 flex-[1_1_20rem] text-[13px] leading-5 text-warning-700">
              <span className="font-semibold">
                {attention.length} {attention.length === 1 ? "stage depends" : "stages depend"} on mapping decisions that are not made yet:
              </span>{" "}
              {attention.map((entry) => entry.stage.label).join(", ")}.
            </p>
            <button
              type="button"
              onClick={() => navigate(`/systems/${system.id}/data/mapping`)}
              className="btn btn--secondary btn--sm shrink-0"
            >
              Open Field mapping
            </button>
          </div>
        ) : held.length > 0 ? (
          <div role="status" className="flex items-start gap-3 border-b border-line bg-n-25 px-5 py-3 sm:px-6">
            <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
            <p className="text-[13px] leading-5 text-ink-2">
              <span className="font-semibold text-ink">
                {held.length}{" "}
                {held.length === 1 ? "stage holds part of its data." : "stages hold part of their data."}
              </span>{" "}
              Field mapping left a field out or found no source for it, and the reason
              is recorded: {held.map((entry) => entry.stage.label).join(", ")}. Those
              fields are crossed out below.
            </p>
          </div>
        ) : null}

        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3 sm:px-6">
          <div
            role="tablist"
            aria-label="Data flow view"
            className="inline-flex gap-1 rounded-ctl border border-line-strong bg-n-25 p-1"
          >
            {[
              ["diagram", "Diagram", MapIcon, 0],
              ["stages", "Stage contracts", ListBulletIcon, attention.length],
            ].map(([id, label, Icon, count]) => (
              <button
                key={id}
                type="button"
                role="tab"
                aria-selected={tab === id}
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 rounded-sm border border-transparent px-3 py-1.5 text-[13px] leading-5 transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 ${
                  tab === id
                    ? "accent-chip font-semibold"
                    : "font-medium text-ink-2 hover:border-line hover:bg-surface hover:text-ink"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                {label}
                {count > 0 && (
                  <span className="rounded-full bg-warning-50 px-1.5 text-[11px] leading-4 font-semibold text-warning-700 tabular-nums">
                    {count}
                  </span>
                )}
              </button>
            ))}
          </div>

          <p className="min-w-0 flex-1 text-[13px] leading-5 text-ink-3 max-md:hidden">
            {tab === "diagram"
              ? "Sources on top, the lead nurturing system in the middle, destinations below."
              : dataFlow.everyStep}
          </p>

          {tab === "diagram" && (
            <button
              type="button"
              onClick={() => setFullScreen(true)}
              className="btn btn--secondary btn--sm shrink-0"
              aria-haspopup="dialog"
            >
              <ArrowsPointingOutIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Full screen
            </button>
          )}
        </div>

        {tab === "diagram" ? (
          <Pipeline bare flags={flags} />
        ) : (
          <section aria-label="Stage contracts" className="bg-n-25 px-5 py-5 sm:px-6">
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {stages.map((entry, index) => (
                <StageContract
                  key={entry.stage.id}
                  stage={entry.stage}
                  number={index + 1}
                  issues={entry.issues}
                />
              ))}
            </div>
          </section>
        )}

        <div className="border-t border-line bg-n-25 p-4 sm:p-6">
          <SignoffGate
            id="flow-signoff"
            code={flowGate.code}
            title="Approve the data flow"
            approvedTitle="Data flow approved"
            intro={`The Data Owner and the Technical Owner approve how data moves, together. Approving locks the flow and opens the ${flowGate.unlocks}.`}
            approvedIntro={`The data flow is locked. The ${flowGate.unlocks} is next.`}
            covers={[
              `${dataFlow.stages.length} stages, each with what it reads, what it writes and its rules`,
              "An owner for every stage, and what happens when it fails",
              held.length > 0
                ? `${held.length} ${held.length === 1 ? "stage holds part of its data" : "stages hold part of their data"}, with the reason recorded on Field mapping`
                : "No stage depends on a field that is held or left out",
            ]}
            checks={[
              {
                met: mappingApproved,
                label: mappingApproved
                  ? "Field mapping approved"
                  : "Field mapping is not approved yet",
              },
              {
                met: attention.length === 0,
                label:
                  attention.length === 0
                    ? "Every stage agrees with the mapping"
                    : `${attention.length} ${attention.length === 1 ? "stage" : "stages"} wait on a mapping decision`,
              },
            ]}
            signers={flowGate.signers}
            signoffs={signoffs}
            approved={approved}
            onSign={sign}
            onRequestChanges={onRequestChanges}
            requestHint="Not right yet? Ask for changes. AIAE revises the flow and both owners approve it again."
            onContinue={onContinueToModel}
            continueLabel={`Continue to ${flowGate.unlocks}`}
            confirmDescription="You are agreeing that the stages, their inputs and outputs, and their rules are right. After both owners approve, any change needs a new version."
            confirmNote={`Approving locks the data flow and opens the ${flowGate.unlocks}.`}
          />
        </div>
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
                Sources, the lead nurturing system and destinations, stage by stage.
              </p>
            </div>
            <span className="tag hidden md:inline-flex">
              {dataFlow.stages.length} stages
            </span>
            {attention.length > 0 ? (
              <span className="tag hidden md:inline-flex" data-tone="warning">
                {attention.length} need a decision
              </span>
            ) : (
              <span className="tag hidden md:inline-flex" data-tone="success">
                <CheckIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
                {approved ? "Approved" : "Agrees with the mapping"}
              </span>
            )}
          </header>

          <div className="flex min-h-0 flex-1 flex-col overflow-auto bg-surface">
            <Pipeline bare flags={flags} />
          </div>
        </div>
      )}
    </div>
  );
}
