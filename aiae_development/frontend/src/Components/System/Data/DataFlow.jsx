import { useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CircleStackIcon,
  ExclamationTriangleIcon,
  MapIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../../util/Drawer";
import Loader from "../../../util/Loader";
import { applicationFlow, dataFlow, flowGate } from "../../../data/mockData";
import {
  flowProgress,
  mappingProgress,
  resolveSources,
  sourcesProgress,
} from "./dataProgress";
import PageHeader from "../../Layout/PageHeader";

const ICON = { strokeWidth: 1.75 };
const NEXT_STAGE = "ER Diagram";
const tracedSystems = new Set();

const pad = (number) => String(number).padStart(2, "0");

/** Japan uses email only; India keeps the broader channel wording. */
function localizeStep(step, japan, destination, sources) {
  let next = { ...step, actions: [...(step.actions ?? [])] };

  if (step.id === "capture") {
    next.input = `${sources.length ? sources.join(", ") : "No input source selected"}.`;
  }

  if (japan && step.id === "consent") {
    next = {
      ...next,
      caption: "Confirm email permission",
      output: "Email permission allowed, or an email contact hold.",
      actions: next.actions.map((action, index) =>
        index === 0
          ? "Check permission before every email."
          : index === 1
            ? "Apply opt-in withdrawal and do-not-email instructions."
            : action,
      ),
      branch: { ...next.branch, text: "Missing or withdrawn consent → no email" },
    };
  }

  if (japan && step.id === "nurture") {
    next = {
      ...next,
      caption: "Send permitted emails",
      actions: next.actions.map((action, index) =>
        index === 0 ? "Select approved email content for the lead’s current journey." : action,
      ),
      branch: { ...next.branch, text: "Outside contact window → wait until allowed" },
    };
  }

  if (step.id === "handoff") {
    next.actions[1] = `Pass it to ${destination}.`;
  }

  if (japan && step.id === "outcome") {
    next.actions[2] =
      "For the Japan POC, no automatic outcome sync is assumed; external updates need an explicit return path.";
  }

  return next;
}

/** The prototype's connected flow, worded for the active system and its sources. */
function buildApplicationFlow({ definition, japan, destination, sources }) {
  let number = 0;
  const byId = Object.create(null);
  const order = [];

  const phases = definition.phases.map((phase) => ({
    ...phase,
    steps: phase.steps.map((step) => {
      const localized = definition === applicationFlow
        ? localizeStep(step, japan, destination, sources)
        : { ...step, actions: step.actions ?? [] };
      number += 1;
      const numbered = { ...localized, number };
      byId[numbered.id] = numbered;
      order.push(numbered.id);
      return numbered;
    }),
  }));

  return {
    ...definition,
    phases,
    byId,
    order,
    startId: definition.edges?.find(edge => edge.from === "start")?.to ?? order[0],
    total: number,
  };
}

function center(box, side) {
  const x = (box.left + box.right) / 2;
  const y = (box.top + box.bottom) / 2;
  return side === "left" ? { x: box.left, y } : side === "right" ? { x: box.right, y } : side === "top" ? { x, y: box.top } : { x, y: box.bottom };
}

const line = (points) => points.map((p, i) => `${i ? "L" : "M"} ${p.x} ${p.y}`).join(" ");

const LEGEND_CLASSES = {
  terminal: "h-[11px] w-4 rounded-full border-blue-500 bg-blue-50",
  process: "h-[11px] w-4 rounded-xs border-blue-300 bg-surface",
  decision: "size-[11px] rotate-45 border-success-600 bg-success-50",
  branch: "h-[11px] w-4 rounded-xs border-warning-600 bg-warning-50",
};

function StepNode({ step, register, onOpen, isFirst, startLabel, layout }) {
  const desktop = layout === "desktop";
  const tablet = layout === "tablet";
  const decision = step.shape === "decision";
  const terminal = step.shape === "terminal";
  const slotClasses = desktop
    ? "row-span-2 grid-rows-subgrid items-start"
    : `items-center gap-y-[26px] ${tablet ? "grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)] gap-x-[42px]" : "grid-cols-1"}`;
  const shapeClasses = decision
    ? `group border-0 bg-transparent ${desktop ? "min-h-28 w-full max-w-[180px] px-[20%]" : "min-h-[116px] w-full max-w-[220px] px-[18%]"} pt-[27px] pb-[18px]`
    : terminal
      ? "rounded-full border-success-600 bg-success-50"
      : "rounded-ctl border-blue-300 bg-surface";

  return (
    <li
      ref={el => register(el, `slot:${step.id}`)}
      className={`relative grid min-w-0 justify-items-center [direction:ltr] ${slotClasses}`}
    >
      {isFirst && (
        <span
          ref={el => register(el, "start")}
          className={`z-[2] min-w-20 max-w-full rounded-full border border-blue-500 bg-blue-50 px-3.5 py-1 text-center text-[11px] font-medium text-blue-700 ${desktop ? "absolute -top-12 left-1/2 -translate-x-1/2" : "col-start-1 row-start-1 min-h-8"}`}
        >
          {startLabel}
        </span>
      )}
      <div className={`grid w-full min-w-0 place-items-center ${desktop ? "h-full min-h-28" : `col-start-1 ${isFirst ? "row-start-2" : "row-start-1"}`}`}>
        <button
          ref={el => register(el, step.id)}
          type="button"
          onClick={() => onOpen(step)}
          aria-label={`Step ${step.number}: ${step.title}. View details.`}
          className={`relative z-[2] flex w-full cursor-pointer flex-col items-center justify-center gap-1 text-center text-ink [overflow-wrap:anywhere] focus-visible:outline-2 focus-visible:outline-offset-[3px] focus-visible:outline-focus ${decision ? "" : desktop ? "min-h-20" : "min-h-[84px] max-w-[280px]"} ${decision ? "" : "border px-[9px] pt-[23px] pb-2.5 hover:border-focus hover:shadow-xs"} ${shapeClasses}`}
        >
          {decision && (
            <svg className="pointer-events-none absolute inset-0 size-full" viewBox="0 0 180 112" preserveAspectRatio="none" aria-hidden="true">
              <polygon points="90,1 179,56 90,111 1,56" vectorEffect="non-scaling-stroke" className="fill-success-50 stroke-success-600 group-hover:stroke-focus" strokeWidth="1.2" />
            </svg>
          )}
          <span className={`absolute text-[10px] font-medium ${decision ? "top-[17px] left-1/2 -translate-x-1/2 text-ink-3" : terminal ? "top-[5px] left-1/2 -translate-x-1/2 text-success-700" : "top-[5px] left-2 text-ink-3"}`}>
            {pad(step.number)}
          </span>
          <strong className={`relative max-w-full font-semibold leading-[1.4] ${desktop ? "text-xs" : "text-[13px]"}`}>
            {step.title}
          </strong>
          {!decision && step.caption && (
            <span className={`text-ink-3 leading-[1.4] ${desktop ? "text-[11px]" : "text-xs"}`}>{step.caption}</span>
          )}
        </button>
      </div>
      {step.branch && (
        <div
          ref={el => register(el, `${step.id}-branch`)}
          className={`relative z-[2] grid w-full place-items-center rounded-ctl border border-warning-600 bg-warning-50 px-[9px] py-[7px] text-center leading-[1.4] text-warning-700 [overflow-wrap:anywhere] ${desktop ? "mt-[26px] min-h-[42px] text-[11px]" : `min-h-11 max-w-[240px] text-xs ${tablet ? `col-start-2 ${isFirst ? "row-start-2" : "row-start-1"}` : `col-start-1 ${isFirst ? "row-start-3" : "row-start-2"}`}`}`}
        >
          {step.branch.text}
        </div>
      )}
    </li>
  );
}

function ApplicationFlow({ flow, selectedSources, onOpenStep }) {
  const root = useRef(null);
  const viewport = useRef(null);
  const [layout, setLayout] = useState("mobile");
  const nodes = useRef(new Map());
  const [edges, setEdges] = useState([]);
  const marker = useId().replace(/:/g, "");
  const register = useCallback((node, id) => {
    if (node) nodes.current.set(id, node); else nodes.current.delete(id);
  }, []);
  const columns = Math.max(1, ...flow.phases.map(p => p.steps.length));
  // Use available diagram width, not the device viewport: sidebars can change it.
  useLayoutEffect(() => {
    const el = viewport.current;
    if (!el) return undefined;
    const update = () => {
      const width = el.clientWidth;
      setLayout(width >= Math.max(760, columns * 185 + 48) ? "desktop" : width >= 500 ? "tablet" : "mobile");
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, [columns]);
  const measure = useCallback(() => {
    const frame = root.current?.getBoundingClientRect();
    if (!frame) return;
    const box = id => {
      const r = nodes.current.get(id)?.getBoundingClientRect();
      return r && { left: r.left-frame.left, right: r.right-frame.left, top: r.top-frame.top, bottom: r.bottom-frame.top };
    };
    const phaseByStep = new Map();
    flow.phases.forEach((p, i) => p.steps.forEach(s => { phaseByStep.set(s.id, i); phaseByStep.set(`${s.id}-branch`, i); }));
    const result = [];
    const add = (edge, points, at) => result.push({...edge, d: line(points), at: at || {x:(points[0].x+points[1].x)/2,y:(points[0].y+points[1].y)/2}});
    const connections = flow.edges ?? [
      ...(flow.order.length ? [{from:"start", to:flow.order[0]}] : []),
      ...flow.order.flatMap((id,i) => {
        const step = flow.byId[id]; const next = flow.order[i+1];
        return [...(next ? [{from:id,to:next,label:step.shape === "decision" ? "Yes" : undefined}] : []),
          ...(step.branch ? [{from:id,to:`${id}-branch`,kind:"alternative",label:step.shape === "decision" ? "No" : undefined}, ...(step.branch.backTo ? [{from:`${id}-branch`,to:step.branch.backTo,kind:"loop"}] : [])] : [])];
      })
    ];
    const lanes = new Map();
    const crossLanes = {left:0,right:0};
    connections.forEach((edge, index) => {
      const a = box(edge.from), b = box(edge.to); if (!a || !b) return;
      const pa = phaseByStep.get(edge.from), pb = phaseByStep.get(edge.to);
      const ac = center(a,"bottom"), bc = center(b,"top");
      const e = {...edge,id:edge.id ?? `${edge.from}-${edge.to}-${index}`};
      if (layout !== "desktop") {
        const phaseA = box(`phase:${pa}`);
        const midpoint = (p, q) => ({x:(p.x+q.x)/2,y:(p.y+q.y)/2});
        const down = (p, q) => {
          const y = (p.y+q.y)/2;
          add(e,[p,{x:p.x,y},{x:q.x,y},q],{x:(p.x+q.x)/2,y});
        };
        if (edge.from === "start") {
          down(ac,bc);
        } else if (edge.kind === "alternative" && pa === pb) {
          if (layout === "tablet") {
            const p = center(a,"right"), q = center(b,"left"), x = (p.x+q.x)/2;
            add(e,[p,{x,y:p.y},{x,y:q.y},q],midpoint(p,q));
          } else down(ac,bc);
        } else if (edge.kind === "loop") {
          // Return paths use the right-hand gutter; never run through a node.
          const key = `compact:${pa}`;
          const n = lanes.get(key) || 0; lanes.set(key,n+1);
          const p = center(a,"right");
          const x = pa === pb && phaseA ? phaseA.right-9-(n%3)*5 : frame.width-4-(n%3)*3;
          if (layout === "tablet") {
            const q = center(b,"top"), y = q.y-13;
            add(e,[p,{x,y:p.y},{x,y},{x:q.x,y},q],{x,y:(p.y+y)/2});
          } else {
            const q = center(b,"right");
            add(e,[p,{x,y:p.y},{x,y:q.y},q],{x,y:(p.y+q.y)/2});
          }
        } else if (pa === pb && b.top > a.bottom && (layout === "tablet" || !box(`${edge.from}-branch`))) {
          down(ac,bc);
        } else {
          // Bypass exception cards and phase headings using a separate left lane.
          const p = center(a,"left"), q = center(b,"top");
          const x = pa === pb && phaseA ? phaseA.left+10 : 5;
          const y = q.y-15;
          add(e,[p,{x,y:p.y},{x,y},{x:q.x,y},q],{x:Math.max(18,x),y:p.y+20});
        }
      } else if (edge.from === "start" || (edge.kind === "alternative" && pa === pb && Math.abs(ac.x-bc.x)<5)) {
        const mid = (ac.y+bc.y)/2; add(e,[ac,{x:ac.x,y:mid},{x:bc.x,y:mid},bc],{x:ac.x,y:mid});
      } else if (edge.kind === "loop" && pa === pb) {
        const phase = box(`phase:${pa}`); if (!phase) return;
        const slot = box(`slot:${edge.to}`);
        const n = lanes.get(pa) || 0; lanes.set(pa,n+1);
        const y = phase.bottom - 12 - n*14;
        const side = bc.x <= ac.x ? "left" : "right";
        const end = center(b,side);
        const x = side === "left" ? (slot?.left ?? b.left)-12 : (slot?.right ?? b.right)+12;
        add(e,[ac,{x:ac.x,y},{x,y},{x,y:end.y},end]);
      } else if (pa !== pb || edge.kind === "loop") {
        const direction = flow.phases[pa]?.direction ?? (pa % 2 === 0 ? "ltr" : "rtl");
        const side = direction === "rtl" ? "left" : "right";
        const aPoint = center(a,side), bPoint = center(b,side);
        const lane = crossLanes[side]++;
        const x = side === "right" ? frame.width-10-lane%3*6 : 10+lane%3*6;
        // Standard cross-phase links leave the end of one row and enter the next.
        add(e,[aPoint,{x,y:aPoint.y},{x,y:bPoint.y},bPoint],{x,y:(aPoint.y+bPoint.y)/2});
      } else {
        const right = bc.x > ac.x; const p = center(a,right?"right":"left"), q = center(b,right?"left":"right");
        const x = (p.x+q.x)/2;
        add(e,[p,{x,y:p.y},{x,y:q.y},q],{x,y:(p.y+q.y)/2});
      }
    });
    setEdges(result);
  }, [flow, layout]);
  useLayoutEffect(() => {
    measure();
    const observer = new ResizeObserver(measure);
    if (root.current) observer.observe(root.current);
    nodes.current.forEach(el => observer.observe(el));
    let alive = true;
    document.fonts?.ready.then(() => { if (alive) measure(); });
    return () => { alive = false; observer.disconnect(); };
  }, [measure]);
  return (
    <div className="min-w-0 max-w-full bg-surface px-2.5 py-5 [overflow-wrap:anywhere] @min-[661px]:px-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="eyebrow">{flow.eyebrow}</p>
            <h3 className="mt-1 text-[18px] leading-6 font-semibold tracking-[-0.02em] text-ink">
              {flow.title}
            </h3>
            <p className="mt-1 text-[12px] leading-5 text-ink-2">{flow.intro}</p>
          </div>
          <span className="tag shrink-0">
            <MapIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
            Proposed flow
          </span>
        </div>

        <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2" aria-label="Flowchart symbols">
          {flow.legend.map((item) => (
            <span key={item.id} className="inline-flex items-center gap-1.5 text-[11px] leading-4 text-ink-2">
              <i
                aria-hidden="true"
                className={`block shrink-0 border ${LEGEND_CLASSES[item.id] ?? LEGEND_CLASSES.process}`}
              />
              {item.label}
            </span>
          ))}
        </div>

        {selectedSources.length > 0 && (
          <div className="mb-6 flex items-start gap-3 rounded-ctl border border-blue-100 bg-blue-50 px-3.5 py-3">
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-blue-100 bg-surface text-blue-600">
              <CircleStackIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <h4 className="text-[12px] leading-5 font-semibold text-ink">
                Selected lead sources <span className="text-blue-700">{pad(selectedSources.length)}</span>
              </h4>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {selectedSources.map((source) => (
                  <span key={source.id} className="min-w-0 max-w-full [overflow-wrap:anywhere] rounded-sm border border-blue-100 bg-surface px-1.5 py-0.5 text-[10px] leading-4 text-ink-2">
                    {source.name}
                  </span>
                ))}
              </div>
            </div>
          </div>
        )}


      <div ref={viewport} className="w-full min-w-0 max-w-full overflow-x-hidden pb-[5px]" role="region" aria-label="Application flow diagram">
        <div ref={root} className={`relative isolate flex w-full min-w-0 max-w-full flex-col ${layout === "desktop" ? "gap-6 px-6" : "gap-[26px] px-2.5 @min-[361px]:px-3.5"}`} data-layout={layout}>
          <svg className="pointer-events-none absolute inset-0 z-[1] size-full overflow-visible" aria-hidden="true">
            <defs>{["main","alternative","loop"].map(kind => <marker key={kind} id={`${marker}-${kind}`} markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path className={kind === "main" ? "fill-blue-600" : "fill-warning-600"} d="M0 0 L6 3 L0 6 Z" /></marker>)}</defs>
            {edges.map(wire => { const kind = wire.kind || "main"; const width = Math.max(26,wire.label?.length*6+12 || 0); return <g key={wire.id} className={kind === "main" ? "text-blue-600" : "text-warning-600"}>
              <path fill="none" stroke="currentColor" strokeWidth="1.35" strokeLinejoin="round" strokeLinecap="round" strokeDasharray={kind === "loop" ? "4 3" : undefined} d={wire.d} markerEnd={`url(#${marker}-${kind})`} />
              {wire.label && <g><rect className={kind === "alternative" ? "fill-warning-50 stroke-warning-200" : "fill-surface stroke-line"} x={wire.at.x-width/2} y={wire.at.y-9} width={width} height="18" rx="9"/><text className={`text-[10px] ${kind === "alternative" ? "fill-warning-700" : "fill-ink-2"}`} x={wire.at.x} y={wire.at.y+3.5} textAnchor="middle">{wire.label}</text></g>}
            </g>; })}
          </svg>
          {flow.phases.map((phase,i) => {
            const reverse = phase.direction ? phase.direction === "rtl" : i%2===1;
            const first = phase.steps.some(s => s.id === flow.startId);
            const loops = flow.edges ? flow.edges.filter(e=>e.kind === "loop" && phase.steps.some(s=>`${s.id}-branch`===e.from)).length : phase.steps.filter(s=>s.branch?.backTo).length;
            return <section key={phase.id} ref={el=>register(el,`phase:${i}`)} className={`min-w-0 rounded-card border border-line bg-canvas pt-4 pb-6 ${layout === "desktop" ? "px-3" : layout === "tablet" ? "px-[30px]" : "px-6 @min-[361px]:px-[27px]"}`} aria-label={phase.title} style={{paddingBottom:layout === "desktop" ? 24+loops*14 : undefined}}>
              <header className={`relative flex items-start gap-2.5 ${layout === "desktop" ? "mb-[18px]" : "mb-[22px]"} ${layout === "mobile" ? "-mx-2.5" : ""}`}>
                <span className="grid h-[27px] min-w-[27px] shrink-0 place-items-center rounded-ctl bg-blue-50 text-[11px] font-semibold text-blue-700">{pad(i+1)}</span>
                <div className="min-w-0 [overflow-wrap:anywhere]">
                  <h4 className="m-0 text-[13px] font-semibold text-ink">{phase.title}</h4>
                  <p className="mt-[3px] text-xs leading-normal text-ink-2">{phase.summary}</p>
                </div>
              </header>
              <ol className={`m-0 grid list-none items-start p-0 ${layout === "desktop" ? `grid-rows-[auto_auto] gap-x-[38px] gap-y-0 ${first ? "pt-[52px]" : ""}` : "grid-cols-1 gap-y-[34px]"}`} style={{gridTemplateColumns:layout === "desktop" ? `repeat(${Math.max(1,phase.steps.length)}, minmax(0,1fr))` : undefined,direction:layout === "desktop" && reverse ? "rtl" : "ltr"}}>
                {phase.steps.map(step=><StepNode key={step.id} step={step} register={register} onOpen={onOpenStep} isFirst={step.id===flow.startId} startLabel={flow.start} layout={layout}/>)}
              </ol>
            </section>;
          })}
        </div>
      </div>
          <div
            className="mt-5 flex items-start gap-3 rounded-card border border-success-200 bg-success-50 px-4 py-3.5"
          >
            <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-success-200 bg-surface text-success-700">
              <CheckCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </span>
            <div>
              <p className="text-[9px] font-semibold tracking-[0.08em] text-success-700 uppercase">
                {flow.end.eyebrow}
              </p>
              <h4 className="mt-0.5 text-[13px] leading-5 font-semibold text-ink">{flow.end.title}</h4>
              <p className="mt-0.5 text-[11px] leading-4 text-ink-2">{flow.end.body}</p>
            </div>
          </div>

    </div>
  );
}

function StepDetail({ step, total, onClose }) {
  return (
    <Drawer
      title={step.title}
      description={`Step ${step.number} of ${total} · Application flow`}
      width={520}
      onClose={onClose}
    >
      <dl className="m-0 flex flex-col gap-5">
        <div>
          <dt className="eyebrow">Who acts</dt>
          <dd className="m-0 mt-1 text-[13px] leading-5 text-ink">{step.actor}</dd>
        </div>
        <div>
          <dt className="eyebrow">Inputs</dt>
          <dd className="m-0 mt-1 text-[13px] leading-5 text-ink-2">{step.input}</dd>
        </div>
        <div>
          <dt className="eyebrow">What happens</dt>
          <dd className="m-0 mt-1">
            <ul className="m-0 flex list-none flex-col gap-2 p-0">
              {step.actions.map((action) => (
                <li key={action} className="flex gap-2 text-[13px] leading-5 text-ink-2">
                  <CheckCircleIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ai-600" aria-hidden="true" {...ICON} />
                  <span>{action}</span>
                </li>
              ))}
            </ul>
          </dd>
        </div>
        <div>
          <dt className="eyebrow">Output</dt>
          <dd className="m-0 mt-1 text-[13px] leading-5 text-ink-2">{step.output}</dd>
        </div>
      </dl>

      {step.branch && (
        <div className="mt-5 flex items-start gap-2 rounded-ctl border border-warning-200 bg-warning-50 px-3 py-2.5 text-[12px] leading-5 text-warning-700">
          <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <span>{step.branch.text}</span>
        </div>
      )}
    </Drawer>
  );
}

export default function DataFlow({ system, onRequestChanges, onContinueToModel, flowDefinition = applicationFlow }) {
  const location = useLocation();

  const flowState = flowProgress.use(system.id);
  const mappingState = mappingProgress.use(system.id);
  const sourceState = sourcesProgress.use(system.id);

  const approved = Boolean(flowState.approved);
  const mappingApproved = Boolean(mappingState.approved);
  const [tracing, setTracing] = useState(
    () => location.state?.startFlow === true && !tracedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const [selection, setSelection] = useState(null);
  const activeStep = selection?.systemId === system.id && selection.definition === flowDefinition ? selection.step : null;
  const setActiveStep = (step) => setSelection(step ? { systemId: system.id, definition: flowDefinition, step } : null);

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

  const sources = useMemo(() => resolveSources(sourceState), [sourceState]);
  const selectedIds = useMemo(() => sourceState.selected ?? sources.map((source) => source.id), [sourceState.selected, sources]);
  const selectedSources = useMemo(() => sources.filter(
    (source) => source.direction === "in" && selectedIds.includes(source.id),
  ), [sources, selectedIds]);
  const destination =
    sources.find((source) => source.direction === "out" && selectedIds.includes(source.id)) ??
    sources.find((source) => source.direction === "out");
  const destinationLabel = destination
    ? `${destination.name} (${destination.system})`
    : "the advisor destination";

  const flow = useMemo(
    () =>
      buildApplicationFlow({
        definition: flowDefinition,
        japan: system.marketCode === "JP",
        destination: destinationLabel,
        sources: selectedSources.map((source) => source.name),
      }),
    [flowDefinition, system.marketCode, destinationLabel, selectedSources],
  );

  const blockers = [
    mappingApproved ? null : "Approve Field mapping before approving the data flow",
  ].filter(Boolean);

  const sign = useCallback(
    (roleId) => {
      if (blockers.length > 0) return;

      flowProgress.write(system.id, (current) => {
        if (current.signoffs?.[roleId]) return current;

        const signoffs = {
          ...(current.signoffs ?? {}),
          [roleId]: { at: new Date().toISOString() },
        };

        return {
          ...current,
          signoffs,
          approved: flowGate.signers.every((signer) => signoffs[signer.id]),
        };
      });
    },
    [blockers.length, system.id],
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
    <div className="@container mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      <article className="card max-w-full min-w-0 overflow-hidden px-0 py-0">
        <PageHeader
          eyebrow="Data Design · Phase 3"
          title="Data flow"
          subtitle="The complete user and data journey, from login to the final outcome and sign-out."
          approvalStatus={approved ? "approved" : "in-review"}
          approvalLabel={approved ? "Approved" : "In review"}
        />

        <ApplicationFlow
          flow={flow}
          selectedSources={selectedSources}
          onOpenStep={setActiveStep}
        />

        <footer
          id="flow-signoff"
          aria-label="Data flow approval"
          className="flex flex-col gap-3 border-t border-line bg-n-25 px-3.5 py-4 [overflow-wrap:anywhere] @min-[661px]:px-6 @min-[661px]:flex-row @min-[661px]:items-center @min-[661px]:justify-between"
        >
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              {approved ? "Data flow approved" : "Review data flow"}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">{NEXT_STAGE} is next</p>
            {!approved && blockers.length > 0 && (
              <p className="mt-1 max-w-[560px] text-[12px] leading-5 text-warning-700">
                {blockers[0]}
              </p>
            )}
          </div>

          <div className="flex w-full min-w-0 flex-col flex-wrap gap-2 @min-[661px]:w-auto @min-[661px]:flex-row [&_.btn]:h-auto [&_.btn]:min-h-11 [&_.btn]:max-w-full [&_.btn]:whitespace-normal [&_.btn]:py-2.5 [&_.btn]:text-center @max-[660px]:[&_.btn]:w-full">
            {approved ? (
              <button type="button" onClick={onContinueToModel} className="btn btn--primary">
                Continue to {NEXT_STAGE}
                <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              </button>
            ) : (
              <>
                <button type="button" onClick={onRequestChanges} className="btn btn--secondary">
                  <ChatBubbleLeftRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                  Request changes
                </button>
                <button
                  type="button"
                  disabled={blockers.length > 0}
                  title={blockers[0]}
                  onClick={() => sign(flowGate.signers[0].id)}
                  className={`btn btn--approve ${blockers.length > 0 ? "opacity-60" : ""}`}
                >
                  Approve
                </button>
              </>
            )}
          </div>
        </footer>
      </article>

      {activeStep && (
        <div className="fixed [&_.drawer-panel]:max-w-full top-0 right-0 bottom-0 z-[70] w-[520px] max-w-full">
          <StepDetail step={activeStep} total={flow.total} onClose={() => setActiveStep(null)} />
        </div>
      )}
    </div>
  );
}
