import { useContext, useId, useLayoutEffect, useMemo, useRef, useState } from "react";
import { DiagramNodeDetails } from "../../../../util/dockedPanels.js";
import { BaseEdge, Background, Controls, Handle, MarkerType, Position, ReactFlow } from "@xyflow/react";
import { CloudIcon } from "@heroicons/react/24/outline";

// Older drafts can include entire route inventories and implementation notes.
function nodeDescription(text) {
  const purpose = text.trim().replace(/\s*\(\/[^()]*,\s*\/[^()]*\)/g, "");
  if (purpose.length <= 180) return purpose;
  const [first] = purpose.split(/;\s|(?<!\bvs\.)(?<=[.!?])\s+(?=[A-Z])|(?<=[。！？])/iu, 1);
  return first && first.length < purpose.length && !/[.!?。！？]$/.test(first) ? `${first}.` : first || purpose;
}

function positionDescription(event) {
  const trigger = event.currentTarget;
  const panel = trigger.popoverTargetElement;
  const box = trigger.getBoundingClientRect();
  panel.dataset.anchorTop = String(box.top);
  const below = window.innerHeight - box.bottom;
  const above = box.top > below;
  const width = Math.min(336, window.innerWidth - 24);
  Object.assign(panel.style, {
    width: `${width}px`,
    left: `${Math.max(12, Math.min(box.left + (box.width - width) / 2, window.innerWidth - width - 12))}px`,
    top: above ? "auto" : `${box.bottom + 8}px`,
    bottom: above ? `${window.innerHeight - box.top + 8}px` : "auto",
    maxHeight: `${Math.min(240, Math.max(box.top, below) - 20)}px`,
  });
}

export function ArchitectureCard({ data, sourcePosition, targetPosition, isConnectable }) {
  const descriptionId = useId();
  const onNodeDetails = useContext(DiagramNodeDetails);
  return <>
    {data.application && <>
      <Handle type="target" position={targetPosition} isConnectable={isConnectable} />
      <Handle type="source" position={sourcePosition} isConnectable={isConnectable} />
    </>}
    {data.deploymentPort && <Handle className="!bg-warning-700" id="deployment" type={data.application ? "source" : "target"}
      position={data.deploymentPort} isConnectable={false} />}
    <button type="button" data-architecture-node={data.id} className={data.buttonClass}
      aria-label={data.name} aria-haspopup={onNodeDetails ? "dialog" : undefined}
      aria-describedby={onNodeDetails ? undefined : descriptionId} popoverTarget={onNodeDetails ? undefined : descriptionId}
      onClick={onNodeDetails ? (event) => onNodeDetails(data.id, event.currentTarget) : positionDescription}>{data.label}</button>
    {!onNodeDetails && <p id={descriptionId} popover="auto" role="tooltip"
      className="nodrag nopan nowheel fixed inset-auto m-0 overflow-y-auto break-words rounded-ctl border border-line bg-surface px-4 py-3 text-left text-sm leading-5 text-ink">
      {nodeDescription(data.description)}
    </p>}
  </>;
}

const cardWidth = 240;
const cardHeight = 92;
const pitchX = cardWidth + 94;
const pitchY = cardHeight + 58;

// Use the author's order to break cycles for placement only. Keep every saved link.
function forwardPath(cards, links) {
  const next = new Map();
  const length = new Map();
  const outgoing = Map.groupBy(links, (edge) => edge.source);
  let start;
  for (const { id } of cards.toReversed()) {
    const options = outgoing.get(id) ?? [];
    const candidates = options.filter(({ target }) => length.has(target));
    const best = candidates.sort((a, b) => length.get(b.target) - length.get(a.target))[0];
    const target = best?.target;
    next.set(id, target);
    length.set(id, (length.get(target) ?? 0) + 1);
    if (length.get(id) >= (length.get(start) ?? 0)) start = id;
  }
  const path = [];
  for (let id = start; id; id = next.get(id)) path.push(id);
  return path;
}

function placeBranches(cards, edges, layout) {
  const { places, used, primary, put, columns, hasParallel } = layout;
  const incoming = Map.groupBy(edges, (edge) => edge.target);
  const outgoing = Map.groupBy(edges, (edge) => edge.source);
  const middle = Math.floor(columns / 2);
  // Keep a branch near its own input. Compare empty slots on both sides
  // before extending the diagram. Never turn a return edge into a forward one.
  while (places.size < cards.length) {
    const remaining = cards.filter(({ id }) => !places.has(id));
    const branches = remaining.map(({ id }) => {
      const inputs = (incoming.get(id) ?? []).filter((edge) => places.has(edge.source));
      const outputs = (outgoing.get(id) ?? []).filter((edge) => places.has(edge.target));
      return { id, inputs, outputs };
    });
    const { id, inputs, outputs } = branches.find((b) => b.outputs.length && !incoming.has(b.id)) ??
      branches.find((b) => b.inputs.length && outgoing.has(b.id)) ?? branches.find((b) => b.inputs.length) ??
      branches.find((b) => b.outputs.length) ?? branches[0];
    const options = [];
    for (const edge of inputs.length ? inputs : outputs) {
      const anchor = places.get(inputs.length ? edge.source : edge.target);
      for (let column = 0; column < columns; column++) {
        if (columns > 1 && column === middle) continue;
        let row = Math.max(0, anchor.row + (inputs.length ? 1 : -1));
        if (!inputs.length) {
          while (row >= 0 && used.has(row * columns + column)) row--;
          if (row < 0) row = anchor.row;
        }
        while (used.has(row * columns + column)) row++;
        const distance = Math.abs(column - anchor.column);
        const cross = hasParallel && !inputs.length && column < middle && anchor.column === middle;
        const score = Math.abs(row - anchor.row) + distance + (distance > 1 ? 6 : 0) + (cross ? 2 : 0);
        options.push({ edge, row, column, score });
      }
    }
    const best = options.sort((a, b) => a.score - b.score)[0];
    if (best) primary.add(best.edge);
    put(id, best?.column ?? middle, best?.row ?? 0);
  }
}

function flowLayout(cards, edges, columns, requestPath) {
  const byId = new Map(cards.map((card) => [card.id, card]));
  const places = new Map();
  const used = new Set();
  const primary = new Set();
  const middle = Math.floor(columns / 2);
  function put(id, column, row) {
    while (used.has(row * columns + column)) row++;
    used.add(row * columns + column);
    places.set(id, { row, column });
  }

  const path = requestPath.length ? requestPath : forwardPath(cards, edges);
  path.forEach((id, i) => put(id, middle, i));
  const parallel = requestPath.length ? [] : forwardPath(cards.filter(({ id }) => !places.has(id)), edges);
  if (columns > 1 && parallel.length >= 3) {
    const entry = edges.find(({ source, target }) => target === parallel[0] && places.has(source));
    const start = entry ? places.get(entry.source).row + 1 : 0;
    parallel.forEach((id, i) => put(id, 0, start + i));
    if (entry) primary.add(entry);
  }
  if (requestPath.length) {
    for (const edge of edges) {
      const index = path.indexOf(edge.source);
      if (index >= 0 && path[index + 1] === edge.target) primary.add(edge);
    }
  }
  placeBranches(cards, edges, { places, used, primary, put, columns, hasParallel: parallel.length >= 3 });
  const items = [...places].map(([id, { row, column }]) => ({
    id, card: byId.get(id), position: { x: column * pitchX, y: row * pitchY },
    main: requestPath.length ? path.includes(id) : column === middle,
  })).sort((a, b) => a.position.y - b.position.y || a.position.x - b.position.x);
  const result = { items, primary, rows: Math.max(...[...places.values()].map(({ row }) => row)) + 1 };
  if (requestPath.length) return result;
  for (const edge of edges) {
    const from = places.get(edge.source);
    const to = places.get(edge.target);
    if (!from || !to) continue;
    const adjacent = Math.abs(to.column - from.column) <= 1 && to.row === from.row + 1;
    const across = from.row === to.row && Math.abs(to.column - from.column) === 1;
    const shortcut = from.column === to.column && to.row - from.row === 2;
    if (!adjacent && !across && !shortcut) continue;
    const crosses = adjacent && [...primary].some(({ source, target }) => {
      const a = places.get(source);
      const b = places.get(target);
      return from.row === a.row && to.row === b.row && (from.column - a.column) * (to.column - b.column) < 0;
    });
    if (!crosses) primary.add(edge);
  }
  return result;
}

function FlowConnection({ id, sourceX: x, targetX: tx, data, style, markerEnd }) {
  // Terminate at the card boundaries, independent of the invisible handle size.
  const { y, ty } = data;
  const dx = tx - x;
  const gap = 15 + data.lane * 6;
  const mid = (y + ty) / 2;
  const side = Math.sign(dx || data.side);
  const gutter = x + side * (cardWidth / 2 + gap);
  let path;
  if (!dx && ty - y > pitchY) {
    const port = x + side * cardWidth / 2;
    path = `M${port} ${y - cardHeight / 2} H${gutter} V${ty + cardHeight / 2} H${port}`;
  } else if (Math.abs(dx) === pitchX && ty - y > pitchY) {
    path = `M${x + side * cardWidth / 2} ${y - cardHeight / 2 - 3} H${gutter} V${ty + cardHeight / 2 + 3} H${tx - side * cardWidth / 2}`;
  } else if (Math.abs(dx) === pitchX && ty === y - cardHeight) {
    path = `M${x + side * cardWidth / 2} ${mid} H${tx - side * cardWidth / 2}`;
  } else if (ty > y && ty - y < pitchY) {
    const port = tx - Math.sign(dx) * 20;
    path = `M${x} ${y} C${x} ${mid} ${port} ${mid} ${port} ${ty}`;
  } else {
    path = `M${x} ${y} V${y + gap} H${gutter} V${ty - gap} H${tx} V${ty}`;
  }
  return <BaseEdge id={id} path={path} markerEnd={markerEnd} style={style} interactionWidth={0}
    data-source={data.muted ? undefined : data.source} data-target={data.target} />;
}

const nodeTypes = { architecture: ArchitectureCard };
const edgeTypes = { routed: FlowConnection };

function diagramNode({ id, position, card, main }) {
  const { label, status, description, icon: Icon, kind, tone } = card;
  return {
    id, position, type: "architecture", targetPosition: Position.Top, sourcePosition: Position.Bottom,
    width: cardWidth, height: cardHeight,
    data: {
      id, application: true, description: description || label,
      name: status ? `${label}, ${status}` : label,
      buttonClass: `nodrag nopan pointer-events-auto flex h-full w-full items-center gap-2 rounded-ctl border px-3 text-left ${main ? "border-ai-200 bg-ai-25" : "border-line bg-surface"} hover:border-ai-600 hover:bg-ai-50 focus-visible:border-ai-600`,
      label: <>
        <span className={`grid h-8 w-8 shrink-0 place-items-center rounded-ctl ${tone}`}><Icon className="h-4 w-4" aria-hidden="true" /></span>
        <span className="min-w-0 text-[15px] font-semibold leading-5 text-ink [overflow-wrap:anywhere]">
          <span className="line-clamp-3">{label}</span>
          <span className="block text-xs font-medium leading-4 text-ink-2">
            {kind}{status && status !== "approved" && <span className="text-warning-700">{kind && " · "}{status}</span>}
          </span>
        </span>
      </>,
    },
  };
}

function prepareMap(cards, edges, groups, columns, requestPath) {
  const links = [...edges];
  const components = [...cards];
  for (const { services } of groups) {
    for (const { service, componentIds } of services) {
      const id = `deployment:${components.length}`;
      components.push({ id, label: service.name, status: "proposed", icon: CloudIcon,
        tone: "bg-warning-50 text-warning-700", description: service.purpose });
      for (const source of componentIds) links.push({ source, target: id, deployment: true });
    }
  }
  const { items, primary, rows } = flowLayout(components, links, columns, requestPath);
  const positions = new Map(items.map(({ id, position }) => [id, position]));
  const routes = links.filter((edge) => positions.has(edge.source) && positions.has(edge.target)).map((edge, index) => {
    const start = positions.get(edge.source);
    const end = positions.get(edge.target);
    const side = start.x === (columns - 1) * pitchX ? 1 : -1;
    return { ...edge, index, primary: primary.has(edge), side, y: start.y + cardHeight, ty: end.y };
  });
  return { nodes: items.map(diagramNode), routes, rows };
}

export default function ArchitectureMap({ cards, edges, groups, name, width, requestPath }) {
  const [active, setActive] = useState(null);
  const figureRef = useRef(null);
  const [availableHeight, setAvailableHeight] = useState(null);

  useLayoutEffect(() => {
    const figure = figureRef.current;
    if (!figure) return;

    // Keep the map within the surrounding scroll panel, including in full screen.
    let scrollPanel = figure.parentElement;
    while (scrollPanel && scrollPanel !== document.body && scrollPanel !== document.documentElement) {
      if (/^(auto|scroll|overlay)$/.test(window.getComputedStyle(scrollPanel).overflowY)) break;
      scrollPanel = scrollPanel.parentElement;
    }
    if (scrollPanel === document.body || scrollPanel === document.documentElement) scrollPanel = null;

    function updateHeight() {
      const top = figure.getBoundingClientRect().top;
      let height = window.innerHeight - Math.max(0, top) - 12;
      if (scrollPanel) {
        const panelTop = scrollPanel.getBoundingClientRect().top + scrollPanel.clientTop;
        const offset = top - panelTop + scrollPanel.scrollTop;
        const paddingBottom = parseFloat(window.getComputedStyle(scrollPanel).paddingBottom) || 0;
        height = scrollPanel.clientHeight - Math.max(0, offset) - paddingBottom;
      }
      setAvailableHeight(Math.max(120, Math.floor(height)));
    }

    updateHeight();
    const observer = new ResizeObserver(updateHeight);
    if (scrollPanel) observer.observe(scrollPanel);
    window.addEventListener("resize", updateHeight);
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", updateHeight);
    };
  }, [width, name]);

  const columns = width < 700 ? 1 : 3;
  const { nodes, routes, rows } = useMemo(() => prepareMap(cards, edges, groups, columns, requestPath),
    [cards, edges, groups, columns, requestPath]);
  const touching = (edge) => edge.source === active || edge.target === active;
  const visible = routes.filter((edge) => edge.primary || touching(edge));
  const diagramWidth = (columns - 1) * pitchX + cardWidth;
  const diagramHeight = (rows - 1) * pitchY + cardHeight;
  const lanes = new Map();
  const connections = visible.map((edge) => {
    const { source, target, label, deployment, index, side, y, ty } = edge;
    const start = requestPath.indexOf(source);
    const supporting = requestPath.length && (start < 0 || requestPath[start + 1] !== target);
    const muted = Boolean(active && !touching(edge));
    const color = deployment ? "var(--warning-600)" : active === target ? "var(--success-700)" : supporting && !active ? "var(--text-2)" : "var(--ai-600)";
    if (!lanes.has(source)) lanes.set(source, lanes.size % 5);
    const lane = lanes.get(source);
    return {
      source, target, id: String(index), type: "routed", ariaLabel: label,
      data: { source, target, lane, muted, side, y, ty },
      style: { stroke: color, opacity: muted ? 0.2 : 1, strokeWidth: supporting ? 1.4 : 1.9, strokeDasharray: deployment || (supporting && !active) ? "5 4" : undefined },
      markerEnd: deployment ? undefined : { type: MarkerType.ArrowClosed, color, width: 13, height: 13 },
    };
  });
  const zoom = Math.min(1, Math.max(0.4, (width - 12) / (diagramWidth + 96)));
  const naturalHeight = Math.ceil(diagramHeight * zoom) + 110;
  return <figure ref={figureRef} className="m-0 flex min-h-0 shrink-0 flex-col overflow-hidden rounded-ctl border border-line bg-surface"
    style={{ height: availableHeight ?? `min(${Math.max(120, naturalHeight + 36)}px, 65dvh)` }}
    aria-label={name + " diagram"}>
    <figcaption className="shrink-0 border-b border-line bg-surface px-5 py-2 text-xs text-ink-2">
      <span>{requestPath.length ? "Solid arrows show the request path." : "Follow the arrows down."} Hover or focus a box to trace its connections. Click for a short description.</span>
    </figcaption>
    <div className="architecture-map relative min-h-0 min-w-0 flex-1 overflow-hidden [&_.react-flow__handle]:opacity-0"
      onFocus={(event) => setActive(event.target.dataset.architectureNode ?? null)}
      onBlur={() => setActive(null)}>
      <ReactFlow key={width} nodes={nodes} edges={connections} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
        defaultViewport={{ x: (width - diagramWidth * zoom) / 2, y: 44, zoom }}
        minZoom={0.15} nodesDraggable={false} nodesConnectable={false} nodesFocusable={false}
        autoPanOnNodeFocus={false} edgesFocusable={false} elementsSelectable={false} proOptions={{ hideAttribution: true }}
        onNodeMouseEnter={(_, node) => setActive(node.id)} onNodeMouseLeave={() => setActive(null)}
        onMoveStart={(event) => event?.target?.closest?.(".architecture-map")?.querySelector(":popover-open")?.hidePopover()}
        zoomOnScroll={false} panOnScroll preventScrolling panOnDrag zoomOnPinch>
        <Background gap={22} />
        <Controls position="bottom-left" showInteractive={false} fitViewOptions={{ padding: 0.1, maxZoom: 1 }} />
      </ReactFlow>
    </div>
  </figure>;
}