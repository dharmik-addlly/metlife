import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowsPointingOutIcon, CheckCircleIcon, ExclamationCircleIcon, FlagIcon, PlayIcon } from "@heroicons/react/24/outline";
import { Background, BaseEdge, ControlButton, Controls, getViewportForBounds, Handle, MarkerType, Position, ReactFlow, useReactFlow, useStore } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { FLOW_NODE_WIDTH, conditionDetailForDisplay, flowCardLabel, flowDecisionLabel, isFlowDecision, layoutFlow, positionFlow, workflowCatalog, workflowSteps } from "./flowPresentation";
import "./dataFlowReview.css";
import Dropdown from "../../../util/Dropdown";
import DiagramWorkspace from "../../../util/DiagramWorkspace";
import LifecycleActions from "./LifecycleActions";
import { needsRecheck } from "./stages";

function outcomeStyle(label) {
  if (/\b(successful|succeeded)\b[.!]?$/i.test(label) || /^grant\s+(?:application\s+)?access\b/i.test(label)) {
    return { Icon: CheckCircleIcon, tone: "flow-success" };
  }
  if (/\b(failed|blocked|denied|rejected|not saved)\b[.!]?$/i.test(label) || /^(reject|deny)\b|^(show|display|report)\b.*\berror\b/i.test(label)) {
    return { Icon: ExclamationCircleIcon, tone: "flow-failure" };
  }
  return { Icon: FlagIcon, tone: "flow-outcome" };
}

function FlowCard({ step, label, actor, start, decision, boundary, incoming, onDetails, reverse }) {
  const { Icon, tone } = !step.transitions.length && !step.continues ? outcomeStyle(step.name) : { Icon: start ? PlayIcon : null };
  return <div className={`flow-node ${tone ?? ""}`} data-decision={decision || undefined}>
    {incoming.length > 2 ? <p className="text-xs font-medium text-ink-2">{incoming.length} arrival conditions</p> :
      incoming.length > 0 && <ul className="flow-conditions" aria-label="Arrival conditions">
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
      {!decision && Icon && <Icon className={Icon === PlayIcon && reverse ? "flow-node-icon rotate-180" : "flow-node-icon"} aria-hidden="true" />}
      <span>{label}</span>
    </div>
    {boundary && <p className="text-xs font-normal text-ink-2">Choose the next workflow</p>}
    {step.continues && <p className="text-xs font-normal text-ink-2">Continues in Complete flow</p>}
    {(incoming.length > 2 || step.description || step.rules?.length > 0 || step.failure_handling?.length > 0) &&
      <button type="button" className="flow-details-trigger nodrag nopan" aria-haspopup="dialog"
        aria-label={`View details for ${label}`} onClick={() => onDetails({ step, incoming })}>View details</button>}
  </div>;
}

function StepDetails({ step, incoming, onClose }) {
  const dialog = useRef(null);
  useLayoutEffect(() => {
    if (!dialog.current.open) dialog.current.showModal();
  }, []);
  return <dialog ref={dialog} className="flow-details" aria-labelledby="flow-detail-title"
    onClose={onClose} onKeyDown={(event) => event.stopPropagation()}>
    <header className="flex items-start justify-between gap-4">
      <div>
        {step.actor && <p className="mb-1 text-xs text-ink-2">{step.actor}</p>}
        <h2 id="flow-detail-title" className="type-section-title">{step.name}</h2>
      </div>
      <button type="button" className="btn btn--secondary btn--sm" onClick={() => dialog.current.close()}>Close</button>
    </header>
    {incoming.length > 2 && <section className="mt-4">
      <h3 className="font-semibold">Arrival conditions</h3>
      <ul className="mt-1 list-disc space-y-1 pl-5">{incoming.map(({ id, from, label, detail }) =>
        <li key={id}>{from && <strong>{from} — </strong>}{label}{detail && " · " + detail}</li>)}</ul>
    </section>}
    {step.description && <p className="mt-4">{step.description}</p>}
    {[["Business rules", step.rules], ["If something goes wrong", step.failure_handling]].map(([title, items]) =>
      items?.length > 0 && <section key={title} className="mt-4">
        <h3 className="font-semibold">{title}</h3>
        <ul className="mt-1 list-disc space-y-1 pl-5">{items.map((item, i) => <li key={i}>{item}</li>)}</ul>
      </section>)}
    {step.requirement_ids?.length > 0 && <p className="mt-4 text-xs text-ink-2">Requirements · {step.requirement_ids.join(", ")}</p>}
  </dialog>;
}

function FlowNode({ data }) {
  const { horizontal, reverse } = data;
  return <>
    <Handle type="target" position={reverse ? Position.Right : horizontal ? Position.Left : Position.Top} isConnectable={false} />
    <FlowCard {...data} />
    <Handle type="source" position={reverse ? Position.Left : horizontal ? Position.Right : Position.Bottom} isConnectable={false} />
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

function FlowControls({ bounds, horizontal, reverse, entry }) {
  const width = useStore((state) => state.width);
  const height = useStore((state) => state.height);
  const { setViewport, viewportInitialized } = useReactFlow();
  const { x, y, zoom } = getViewportForBounds(bounds, width, height, minFlowZoom, 1, {
    left: "64px", right: "24px", top: "24px", bottom: "24px",
  });
  // Reserve Fit view for the overview. Large diagrams open at their first step.
  const startZoom = Math.min(1, (width - 32) / FLOW_NODE_WIDTH);
  const focusEntry = entry && zoom < startZoom;
  const margin = reverse ? width - FLOW_NODE_WIDTH * startZoom - 16 : 16;
  const startX = focusEntry
    ? (horizontal ? margin : (width - FLOW_NODE_WIDTH * startZoom) / 2) - entry.position.x * startZoom : x;
  const startY = focusEntry
    ? (horizontal ? Math.max(16, (height - entry.height * startZoom) / 2) : 24) - entry.position.y * startZoom : y;
  useLayoutEffect(() => {
    if (viewportInitialized && width > 0 && height > 0) void setViewport({ x: startX, y: startY, zoom: startZoom });
  }, [startX, startY, startZoom, height, setViewport, viewportInitialized, width]);

  return <Controls showFitView={false} showInteractive={false}>
    {focusEntry && <ControlButton aria-label="Go to start" title="Go to start"
      onClick={() => void setViewport({ x: startX, y: startY, zoom: startZoom })}>
      <PlayIcon className={reverse ? "rotate-180" : horizontal ? "" : "rotate-90"} aria-hidden="true" />
    </ControlButton>}
    <ControlButton className="react-flow__controls-fitview" aria-label="Fit view" title="Fit view"
      onClick={() => void setViewport({ x, y, zoom })}>
      <ArrowsPointingOutIcon aria-hidden="true" />
    </ControlButton>
  </Controls>;
}

function FlowCanvas({ graph, firstId, workflows, horizontal, reverse }) {
  const measure = useRef(null);
  const [detail, setDetail] = useState(null);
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
  const routes = new Map();
  const routerIds = new Set();
  for (const { routeFrom, to_step_id, condition, label } of workflows) {
    if (!routeFrom) continue;
    routerIds.add(routeFrom);
    routes.set(`${routeFrom}/${to_step_id}/${condition.trim()}`, label);
  }
  const incoming = new Map(graph.nodes.map(({ step }) => [step.step_id, []]));
  for (const link of graph.links) incoming.get(link.target).push(link);
  const cards = new Map(graph.nodes.map(({ step, boundary }) => {
    const arrivals = incoming.get(step.step_id);
    const router = routerIds.has(step.step_id);
    const signIn = arrivals.some(({ source }) => flowDecisionLabel(steps.get(source).name) === "Are the sign-in details valid?");
    const showActor = !router && step.actor && (step.step_id === firstId
      || !arrivals.length || arrivals.some(({ source }) => steps.get(source).actor !== step.actor));
    return [step.step_id, {
      step, boundary, horizontal, reverse, start: step.step_id === firstId, onDetails: setDetail,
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
  const placed = positionFlow(graph, heights, horizontal, reverse);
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
  return <div className="flow-canvas bg-canvas" role="region" aria-label="Interactive data flow diagram">
    <div ref={measure} className="flow-measure" style={{ width: FLOW_NODE_WIDTH }} aria-hidden="true">
      {[...cards].map(([id, data]) => <div key={id} data-step={id}><FlowCard {...data} /></div>)}
    </div>
    {heights.size === nodes.length && <FlowGraph nodes={nodes} edges={edges} firstId={firstId}
      bounds={placed.bounds} horizontal={horizontal} reverse={reverse} />}
    {detail && <StepDetails {...detail} onClose={() => setDetail(null)} />}
  </div>;
}

// Keep hover changes local so the graph is not measured or laid out again.
function FlowGraph({ nodes, edges, firstId, bounds, horizontal, reverse }) {
  const [active, setActive] = useState(null);
  const highlighted = !active ? edges : edges.map((edge) => {
    const connected = edge.source === active || edge.target === active;
    return {
      ...edge, zIndex: connected ? 1 : 0,
      className: [edge.className, connected ? "flow-trace" : "flow-muted"].filter(Boolean).join(" "),
    };
  });
  return <ReactFlow nodes={nodes} edges={highlighted} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
      onNodeMouseEnter={(_, node) => setActive(node.id)}
      onNodeMouseLeave={() => setActive(null)}
      onFocus={(event) => setActive(event.target.closest(".react-flow__node")?.dataset.id ?? null)}
      onBlur={() => setActive(null)}
      proOptions={{ hideAttribution: true }}
      minZoom={minFlowZoom} maxZoom={2}
      nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} elementsSelectable={false}
      zoomOnScroll={false} zoomOnDoubleClick={false} preventScrolling={false} panOnDrag>
      <Background gap={18} color="var(--border)" />
      <FlowControls bounds={bounds} horizontal={horizontal} reverse={reverse} entry={nodes.find((n) => n.id === firstId)} />
    </ReactFlow>;
}

function FlowFindings({ artifact, stepsById }) {
  const findings = artifact.review_findings ?? [];
  return <details open className="shrink-0 border-b border-warning-200 bg-warning-50 text-sm">
    <summary tabIndex={0} className="cursor-pointer px-4 py-2.5 font-semibold text-warning-700">
      Saved draft · {artifact.review_incomplete ? "Review interrupted" :
        <>Resolve {findings.length} {findings.length === 1 ? "issue" : "issues"}<span className="hidden sm:inline"> before approval</span></>}
    </summary>
    <ol aria-label="Unresolved data flow issues" className="max-h-28 list-decimal space-y-3 overflow-y-auto overscroll-contain pr-4 pb-3 pl-9 leading-5 text-ink [overflow-wrap:anywhere] sm:max-h-[min(12rem,22dvh)]">
      {findings.map(({ item_key, issue, correction }, index) => <li key={index}>
        {item_key && <p className="font-medium">{[item_key, stepsById.get(item_key)?.name].filter(Boolean).join(" · ")}</p>}
        <p>{issue}</p>
        {correction && <p className="mt-1 text-ink-2"><strong>Suggested fix</strong> · {correction}</p>}
      </li>)}
    </ol>
  </details>;
}

export default function DataFlowReview({ value, artifact }) {
  const [direction, setDirection] = useState("vertical");
  const onHold = needsRecheck(artifact);
  const stepsById = new Map(value.steps.map((step) => [step.step_id, step]));
  const start = stepsById.get(value.start_step_id) ?? value.steps[0];
  const { entries: workflows, boundaries } = workflowCatalog(
    start, stepsById, value.workflows, value.scenario_paths, value.required_views,
  );
  const hasSavedWorkflows = Boolean(value.workflows?.length);
  const [workflow, setWorkflow] = useState(() => hasSavedWorkflows && workflows.length ? "0" : "complete");
  const selected = workflows[workflow];
  const complete = !selected;
  const horizontal = direction !== "vertical";
  const reverse = direction === "reverse";
  const firstId = selected?.to_step_id ?? start?.step_id;
  const visibleSteps = selected?.branches ? workflowSteps(stepsById, selected.branches) : stepsById;
  const graph = layoutFlow(visibleSteps, firstId, { complete, boundaries });
  const choices = [
    { id: "complete", label: "Complete flow" },
    ...workflows.map(({ label }, index) => ({ id: String(index), label })),
  ];

  return <section className="flex min-h-0 w-full flex-1 flex-col gap-3" aria-label="Application data flow">
    {!graph.nodes.length ? <p className="card p-5 text-sm text-ink-2">This version has no data flow steps.</p> :
      <DiagramWorkspace title="Workflow diagram"
        toolbarActions={() => <LifecycleActions />}
        canvasClassName={onHold ? "flex flex-col overflow-y-auto [&_.flow-canvas]:min-h-[180px]" : "flex overflow-hidden"}
        controls={<>
          {workflows.length > 0 && <div className="flex min-w-0 flex-1 basis-[250px] items-center gap-2 sm:max-w-[390px]">
            <span className="shrink-0 text-xs font-medium text-ink-2">Workflow</span>
            <div className="min-w-0 flex-1"><Dropdown field full ariaLabel="Workflow" selected={workflow}
              label={selected?.label ?? "Complete flow"} searchable={hasSavedWorkflows} width={420}
              searchPlaceholder="Find a workflow"
              items={choices.map((item) => ({ ...item, wrapLabel: true, onSelect: () => setWorkflow(item.id) }))} /></div>
          </div>}
          <div className="flex w-full min-w-0 items-center gap-2 sm:w-52">
            <span className="shrink-0 text-[12px] font-medium text-ink-2">Layout</span>
            <div className="min-w-0 flex-1"><Dropdown field full ariaLabel="Layout" selected={direction} label={reverse ? "Right to left" : horizontal ? "Left to right" : "Top to bottom"}
              items={[{ id: "vertical", label: "Top to bottom", onSelect: () => setDirection("vertical") },
                { id: "horizontal", label: "Left to right", onSelect: () => setDirection("horizontal") },
                { id: "reverse", label: "Right to left", onSelect: () => setDirection("reverse") }]} /></div>
          </div>

        </>}>
        {onHold && <FlowFindings artifact={artifact} stepsById={stepsById} />}
        <FlowCanvas key={`${workflow}:${direction}`} graph={graph} firstId={firstId} workflows={workflows} horizontal={horizontal} reverse={reverse} />
      </DiagramWorkspace>}
    {graph.missingCount > 0 && <p className="hint">Some connections have no saved destination in this version.</p>}
  </section>;
}
