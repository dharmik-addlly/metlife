import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { ArrowsPointingOutIcon, CheckCircleIcon, ExclamationCircleIcon, FlagIcon, PlayIcon } from "@heroicons/react/24/outline";
import { Background, BaseEdge, ControlButton, Controls, getViewportForBounds, Handle, MarkerType, Position, ReactFlow, useReactFlow, useStore } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { FLOW_NODE_WIDTH, conditionDetailForDisplay, flowCardLabel, flowDecisionLabel, isFlowDecision, layoutFlow, positionFlow, workflowCatalog } from "./flowPresentation";
import "./dataFlowReview.css";

function DetailsList({ label, items }) {
  if (!items?.length) return null;
  return <div>
    <dt className="font-medium text-ink">{label}</dt>
    <dd><ul className="list-disc space-y-1 pl-5">{items.map((item, index) => <li key={index}>{item}</li>)}</ul></dd>
  </div>;
}

function outcomeStyle(label) {
  if (/\b(successful|succeeded)\b[.!]?$/i.test(label) || /^grant\s+(?:application\s+)?access\b/i.test(label)) {
    return { Icon: CheckCircleIcon, tone: "flow-success" };
  }
  if (/\b(failed|blocked|denied|rejected|not saved)\b[.!]?$/i.test(label) || /^(reject|deny)\b|^(show|display|report)\b.*\berror\b/i.test(label)) {
    return { Icon: ExclamationCircleIcon, tone: "flow-failure" };
  }
  return { Icon: FlagIcon, tone: "flow-outcome" };
}

function FlowCard({ step, label, actor, start, decision, boundary, incoming }) {
  const { Icon, tone } = !step.transitions.length ? outcomeStyle(step.name) : { Icon: start ? PlayIcon : null };
  return <div className={`flow-node ${tone ?? ""}`} data-decision={decision || undefined}>
    {incoming.length > 0 && <ul className="flow-conditions" aria-label="Arrival conditions">
      {incoming.map(({ id, label: condition, detail, from }) => <li key={id}>
        {from && <span className="flow-condition-source">From {from}</span>}
        {condition}{detail && ` · ${detail}`}
      </li>)}
    </ul>}
    {actor && <p className="text-xs font-medium text-ink-2">{actor}</p>}
    <div className="flow-node-heading">
      {decision && <svg aria-hidden="true" viewBox="0 0 20 20" className="flow-node-icon flow-diamond">
        <path d="M10 1.5 18.5 10 10 18.5 1.5 10Z" />
      </svg>}
      {!decision && Icon && <Icon className="flow-node-icon" aria-hidden="true" />}
      <span>{label}</span>
    </div>
    {boundary && <p className="text-xs font-normal text-ink-2">Choose the next workflow</p>}
  </div>;
}

function FlowNode({ data }) {
  const { horizontal } = data;
  return <>
    <Handle type="target" position={horizontal ? Position.Left : Position.Top} isConnectable={false} />
    <FlowCard {...data} />
    <Handle type="source" position={horizontal ? Position.Right : Position.Bottom} isConnectable={false} />
  </>;
}

function FlowRoute({ id, sourceX, sourceY, targetX, targetY, data, markerEnd, interactionWidth }) {
  const { horizontal, exit, entry, bypass } = data;
  const lane = bypass ?? (horizontal ? targetY : targetX);
  const path = horizontal
    ? `M ${sourceX} ${sourceY} H ${exit} V ${lane} H ${entry} V ${targetY} H ${targetX}`
    : `M ${sourceX} ${sourceY} V ${exit} H ${lane} V ${entry} H ${targetX} V ${targetY}`;
  return <BaseEdge id={id} path={path} markerEnd={markerEnd} interactionWidth={interactionWidth} />;
}

const nodeTypes = { flowStep: FlowNode };
const edgeTypes = { flowRoute: FlowRoute };
const minFlowZoom = 0.04;

function FlowControls({ bounds, horizontal }) {
  const width = useStore((state) => state.width);
  const height = useStore((state) => state.height);
  const { setViewport, viewportInitialized } = useReactFlow();
  const { x, y, zoom } = getViewportForBounds(bounds, width, height, minFlowZoom, 1, {
    left: "64px", right: "24px", top: "24px", bottom: "24px",
  });
  const alignedX = horizontal ? 64 - bounds.x * zoom : x;
  const alignedY = horizontal ? y : 24 - bounds.y * zoom;
  useLayoutEffect(() => {
    if (viewportInitialized && width > 0 && height > 0) void setViewport({ x: alignedX, y: alignedY, zoom });
  }, [alignedX, alignedY, height, setViewport, viewportInitialized, width, zoom]);

  return <Controls showFitView={false} showInteractive={false}>
    <ControlButton className="react-flow__controls-fitview" aria-label="Fit view" title="Fit view"
      onClick={() => void setViewport({ x: alignedX, y: alignedY, zoom })}>
      <ArrowsPointingOutIcon aria-hidden="true" />
    </ControlButton>
  </Controls>;
}

function FlowCanvas({ graph, firstId, workflows, horizontal }) {
  const measure = useRef(null);
  const [heights, setHeights] = useState(new Map());
  useEffect(() => {
    // Size cards with the real font and wrapping before placing the arrows.
    const observer = new ResizeObserver((entries) => {
      const measured = entries.map(({ target }) => [
        target.dataset.step, Math.ceil(target.getBoundingClientRect().height),
      ]);
      setHeights((previous) => {
        if (measured.every(([id, height]) => previous.get(id) === height)) return previous;
        return new Map([...previous, ...measured]);
      });
    });
    for (const card of measure.current.children) observer.observe(card);
    return () => observer.disconnect();
  }, []);

  const steps = new Map(graph.nodes.map(({ step }) => [step.step_id, step]));
  const routes = new Map(workflows.filter(({ routeFrom }) => routeFrom)
    .map(({ routeFrom, to_step_id, condition, label }) => [`${routeFrom}/${to_step_id}/${condition.trim()}`, label]));
  const routerIds = new Set(workflows.map(({ routeFrom }) => routeFrom).filter(Boolean));
  const incoming = new Map(graph.nodes.map(({ step }) => [step.step_id, []]));
  for (const link of graph.links) incoming.get(link.target).push(link);
  const cards = new Map(graph.nodes.map(({ step, boundary }) => {
    const arrivals = incoming.get(step.step_id);
    const router = routerIds.has(step.step_id);
    const signIn = arrivals.some(({ source }) => flowDecisionLabel(steps.get(source).name) === "Are the sign-in details valid?");
    const showActor = !router && step.actor && (step.step_id === firstId
      || !arrivals.length || arrivals.some(({ source }) => steps.get(source).actor !== step.actor));
    return [step.step_id, {
      step, boundary, horizontal, start: step.step_id === firstId,
      label: flowCardLabel(step, { router, signIn }),
      actor: showActor ? step.actor : null,
      decision: !boundary && !router && isFlowDecision(step),
      incoming: arrivals.filter(({ label }) => label).map((link) => ({
        ...link,
        label: routes.get(`${link.source}/${link.target}/${link.label}`) ?? link.label,
        detail: conditionDetailForDisplay(link, steps.get(link.source)),
        from: arrivals.length > 1 ? flowCardLabel(steps.get(link.source), { router: routerIds.has(link.source) }) : undefined,
      })),
    }];
  }));
  const placed = positionFlow(graph, heights, horizontal);
  const nodes = placed.nodes.map(({ step, position, height }) => ({
    id: step.step_id,
    type: "flowStep",
    position,
    width: FLOW_NODE_WIDTH,
    height,
    ariaLabel: cards.get(step.step_id).label,
    data: cards.get(step.step_id),
  }));
  const edges = placed.links.map(({ returns, label, detail, route, ...link }) => ({
    ...link,
    type: "flowRoute",
    data: route,
    ariaLabel: [label, detail].filter(Boolean).join(" · ") || "Next step",
    className: returns ? "flow-return" : undefined,
    markerEnd: { type: MarkerType.ArrowClosed, color: "var(--blue-600)" },
  }));
  return <div className="flow-canvas rounded-card border border-line bg-n-25" role="region" aria-label="Interactive data flow diagram">
    <div ref={measure} className="flow-measure" style={{ width: FLOW_NODE_WIDTH }} aria-hidden="true">
      {[...cards].map(([id, data]) => <div key={id} data-step={id}><FlowCard {...data} /></div>)}
    </div>
    {heights.size === nodes.length && <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
      proOptions={{ hideAttribution: true }}
      minZoom={minFlowZoom} maxZoom={2}
      nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} elementsSelectable={false}
      zoomOnScroll={false} zoomOnDoubleClick={false} preventScrolling={false} panOnDrag>
      <Background gap={18} color="var(--border)" />
      <FlowControls bounds={placed.bounds} horizontal={horizontal} />
    </ReactFlow>}
  </div>;
}

export default function DataFlowReview({ value }) {
  const controlsId = useId();
  const [workflow, setWorkflow] = useState("complete");
  const [direction, setDirection] = useState("vertical");
  const stepsById = new Map(value.steps.map((step) => [step.step_id, step]));
  const start = stepsById.get(value.start_step_id) ?? value.steps[0];
  const { entries: workflows, boundaries } = workflowCatalog(start, stepsById);
  const complete = workflow === "complete";
  const horizontal = direction === "horizontal";
  const firstId = (complete ? start?.step_id : workflows[workflow]?.to_step_id) ?? start?.step_id;
  const graph = layoutFlow(stepsById, firstId, { complete, boundaries });

  return <section className="flex min-h-0 w-full flex-1 flex-col gap-3" aria-label="Application data flow">
    {graph.nodes.length > 0 && <div className="flex shrink-0 flex-wrap items-end gap-3">
      <div className="w-full max-w-sm sm:w-80">
        <label htmlFor={`${controlsId}-workflow`} className="block text-sm font-medium text-ink">Workflow</label>
        <select id={`${controlsId}-workflow`} className="field mt-1 w-full" value={workflow}
          onChange={(event) => setWorkflow(event.target.value)}>
          <option value="complete">Complete flow</option>
          {workflows.length > 1 && workflows.map((item, index) => <option key={index} value={String(index)}>{item.label}</option>)}
        </select>
      </div>
      <div className="w-full max-w-sm sm:w-44">
        <label htmlFor={`${controlsId}-layout`} className="block text-sm font-medium text-ink">Layout</label>
        <select id={`${controlsId}-layout`} className="field mt-1 w-full" value={direction}
          onChange={(event) => setDirection(event.target.value)}>
          <option value="vertical">Top to bottom</option>
          <option value="horizontal">Left to right</option>
        </select>
      </div>
      {complete && <p className="hint sm:pb-2">Drag to explore, or use Fit view to see the whole diagram.</p>}
    </div>}
    {!graph.nodes.length ? <p className="card p-5 text-sm text-ink-2">This version has no data flow steps.</p> :
      <FlowCanvas key={`${workflow}:${direction}`} graph={graph} firstId={firstId} workflows={workflows}
        horizontal={horizontal} />}
    {graph.missingCount > 0 && <p className="hint">Some connections have no saved destination in this version.</p>}
    {(value.unresolved_questions?.length > 0 || value.non_data_requirements?.length > 0) && <details className="card shrink-0 p-4 text-sm text-ink-2">
      <summary className="w-fit cursor-pointer font-medium text-ink">Open questions and scope</summary>
      <dl className="mt-2 space-y-2">
        <DetailsList label="Open questions" items={value.unresolved_questions} />
        <DetailsList label="Not part of this data flow" items={value.non_data_requirements?.map(({ requirement_id, reason }) => `${requirement_id} · ${reason}`)} />
      </dl>
    </details>}
  </section>;
}
