import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  BaseEdge,
  Background,
  BackgroundVariant,
  EdgeLabelRenderer,
  Handle,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useReactFlow,
  getBezierPath,
} from "@xyflow/react";
import {
  ArrowLeftIcon,
  ArrowsPointingOutIcon,
  CheckIcon,
  CircleStackIcon,
  EnvelopeIcon,
  ExclamationTriangleIcon,
  GlobeAltIcon,
  ListBulletIcon,
  MapIcon,
  ShieldCheckIcon,
  SignalIcon,
  SparklesIcon,
  SpeakerWaveIcon,
  SwatchIcon,
  UserIcon,
} from "@heroicons/react/24/outline";
import "@xyflow/react/dist/style.css";
import DiagramControls from "../../../util/DiagramControls";
import Loader from "../../../util/Loader";
import { currentUser, fieldMapping, mappingGate } from "../../../data/mockData";
import {
  mappingProgress,
  resolveSources,
  sourceNeeds,
  sourcesProgress,
} from "./dataProgress";
import SignoffGate from "../SignoffGate";
import MappingList from "./MappingList";

const ICON = { strokeWidth: 1.75 };

const NODE_ICON = {
  globe: GlobeAltIcon,
  shield: ShieldCheckIcon,
  mail: EnvelopeIcon,
  sms: ShieldCheckIcon,
  user: UserIcon,
  route: MapIcon,
  message: SpeakerWaveIcon,
  target: SignalIcon,
  megaphone: SpeakerWaveIcon,
};

const EDGE_STROKE = {
  confirmed: "#0f9d58",
  suggested: "#7c5cff",
  review: "#d97706",
  conflict: "#dc2626",
};

const mappedSystems = new Set();

const STATUS_LABEL = {
  confirmed: "Confirmed",
  suggested: "AI suggestion",
  conflict: "Conflict",
  review: "Needs review",
};

const TypeChip = ({ type }) => (
  <span className="rounded-xs bg-n-100 px-1.5 py-0.5 font-mono text-[10px] text-ink-3">
    {{ bool: "yes/no", int: "number" }[type] ?? type}
  </span>
);

const PiiMark = () => (
  <span
    className="text-ink-300"
    title="Personal data"
    aria-label="Personal data"
  >
    <svg
      viewBox="0 0 16 16"
      className="h-2.5 w-2.5"
      fill="currentColor"
      aria-hidden="true"
    >
      <path d="M8 1a3 3 0 0 0-3 3v2H4.5A1.5 1.5 0 0 0 3 7.5v6A1.5 1.5 0 0 0 4.5 15h7a1.5 1.5 0 0 0 1.5-1.5v-6A1.5 1.5 0 0 0 11.5 6H11V4a3 3 0 0 0-3-3Zm0 1.5A1.5 1.5 0 0 1 9.5 4v2h-3V4A1.5 1.5 0 0 1 8 2.5Z" />
    </svg>
  </span>
);

function SourceNode({ data }) {
  const Icon = NODE_ICON[data.icon] ?? CircleStackIcon;

  return (
    <div
      className={`w-[248px] overflow-hidden rounded-card border bg-surface shadow-xs transition-opacity duration-150 ${data.lit ? "border-blue-500" : "border-line"
        }`}
      style={{ opacity: data.dimmed ? 0.18 : 1 }}
    >
      <header className="flex items-center gap-2 border-b border-line px-3 py-2.5">
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-600">
          <Icon className="h-4 w-4" {...ICON} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
            {data.title}
          </span>
          <span className="block truncate text-[11px] leading-4 text-ink-3">
            {data.subtitle}
          </span>
        </span>
      </header>

      <ul className="m-0 flex list-none flex-col p-0">
        {data.fields.map((field) => (
          <li
            key={field.id}
            className={`relative flex h-7 items-center gap-2 border-b border-line px-3 text-[12px] ${data.litField === field.id ? "bg-blue-50" : ""
              }`}
          >
            <Handle
              type="source"
              position={Position.Right}
              id={field.id}
              className="!h-2 !w-2 !border-2 !border-surface"
              style={{ background: field.portTone }}
            />
            <span className="min-w-0 flex-1 truncate font-mono text-ink-2">
              {field.id}
            </span>
            {field.state === "unmapped" && (
              <span className="text-[10px] text-warning-700">Not mapped</span>
            )}
            <TypeChip type={field.type} />
            {field.pii && <PiiMark />}
          </li>
        ))}
      </ul>
    </div>
  );
}

function TargetNode({ data }) {
  const Icon = NODE_ICON[data.icon] ?? SwatchIcon;

  return (
    <div
      className={`w-[248px] overflow-hidden rounded-card border bg-surface shadow-xs transition-opacity duration-150 ${data.lit ? "border-blue-500" : "border-line"
        }`}
      style={{ opacity: data.dimmed ? 0.18 : 1 }}
    >
      <header className="flex items-center gap-2 border-b border-line px-3 py-2.5">
        <span className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-success-50 text-success-700">
          <Icon className="h-4 w-4" {...ICON} />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
            {data.title}
          </span>
          <span className="block truncate font-mono text-[11px] leading-4 text-ink-3">
            {data.tech}
          </span>
        </span>
      </header>

      <ul className="m-0 flex list-none flex-col p-0">
        {data.fields.map((field) => (
          <li
            key={field.id}
            className={`relative flex h-7 items-center gap-2 border-b border-line px-3 text-[12px] ${data.litField === field.id ? "bg-blue-50" : ""
              }`}
          >
            <Handle
              type="target"
              position={Position.Left}
              id={field.id}
              className="!h-2 !w-2 !border-2 !border-surface"
              style={{ background: field.portTone }}
            />
            <span className="min-w-0 flex-1 truncate text-ink">
              {field.label}
              {field.required && <span className="text-danger-600"> *</span>}
            </span>
            {field.state === "none" && (
              <span className="text-[10px] text-warning-700">No source</span>
            )}
            {field.state === "rule" && (
              <span className="text-[10px] text-ai-700">Rule</span>
            )}
            <TypeChip type={field.type} />
            {field.pii && <PiiMark />}
          </li>
        ))}
      </ul>
    </div>
  );
}

function TransformNode({ data }) {
  return (
    <div
      className={`flex h-[62px] w-[200px] items-center gap-2 rounded-ctl border border-dashed bg-surface px-2.5 transition-opacity duration-150 ${data.tone === "conflict"
          ? "border-danger-600"
          : data.tone === "confirmed"
            ? "border-success-600"
            : "border-line-strong"
        } ${data.lit ? "shadow-md ring-2 ring-blue-200" : ""}`}
      style={{ opacity: data.dimmed ? 0.18 : 1 }}
    >
      <Handle
        id="in"
        type="target"
        position={Position.Left}
        className="!h-2 !w-2 !border-2 !border-surface !bg-ink-3"
      />
      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-n-100 text-ink-2">
        <SwatchIcon className="h-3.5 w-3.5" {...ICON} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[12px] leading-4 font-semibold text-ink">
          {data.title}
        </span>
        <span className="block truncate text-[11px] leading-4 text-ink-3">
          {data.rule}
        </span>
      </span>
      <Handle
        id="out"
        type="source"
        position={Position.Right}
        className="!h-2 !w-2 !border-2 !border-surface !bg-ink-3"
      />
    </div>
  );
}

const PRO = { hideAttribution: true };

const nodeTypes = {
  source: SourceNode,
  target: TargetNode,
  transform: TransformNode,
};

/* Rounded orthogonal route for straight mappings: out of the source port,
   down a private lane in the empty channel beside the source column, across
   on the target row, into the target port. The lane keeps these lines clear
   of the rule cards in the middle column. */
const routedPath = (sx, sy, tx, ty, laneX, radius = 10) => {
  const corner = (x0, y0, x1, y1, x2, y2) => {
    const inLen = Math.max(Math.abs(x1 - x0) + Math.abs(y1 - y0), 1e-6);
    const outLen = Math.max(Math.abs(x2 - x1) + Math.abs(y2 - y1), 1e-6);
    const r = Math.min(radius, inLen / 2, outLen / 2);
    return [
      x1 - ((x1 - x0) / inLen) * r,
      y1 - ((y1 - y0) / inLen) * r,
      x1 + ((x2 - x1) / outLen) * r,
      y1 + ((y2 - y1) / outLen) * r,
    ];
  };

  const first = corner(sx, sy, laneX, sy, laneX, ty);
  const second = corner(laneX, sy, laneX, ty, tx, ty);

  return [
    `M ${sx},${sy}`,
    `L ${first[0]},${first[1]}`,
    `Q ${laneX},${sy} ${first[2]},${first[3]}`,
    `L ${second[0]},${second[1]}`,
    `Q ${laneX},${ty} ${second[2]},${second[3]}`,
    `L ${tx},${ty}`,
  ].join(" ");
};

function MappingEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  data,
}) {
  let path;
  let labelX;
  let labelY;

  if (data.lane) {
    path = routedPath(sourceX, sourceY, targetX, targetY, data.lane);
    labelX = data.lane;
    labelY = (sourceY + targetY) / 2;
  } else {
    [path, labelX, labelY] = getBezierPath({
      sourceX,
      sourceY,
      sourcePosition,
      targetX,
      targetY,
      targetPosition,
      curvature: data.curvature,
    });
  }

  const status = data.status;

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        style={{
          stroke: EDGE_STROKE[status] ?? EDGE_STROKE.confirmed,
          strokeWidth: data.lit ? 2.5 : 1.75,
          strokeDasharray: status === "suggested" ? "5 4" : undefined,
          opacity: data.dimmed ? 0.25 : 1,
        }}
      />

      {(data.badge || data.conflict) && (
        <EdgeLabelRenderer>
          <div
            style={{
              position: "absolute",
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
              pointerEvents: "all",
              opacity: data.dimmed ? 0.25 : 1,
              transition: "opacity 150ms",
            }}
            className="nodrag nopan"
          >
            {data.conflict ? (
              <span className="grid h-5 w-5 place-items-center rounded-full bg-danger-600 text-[11px] font-bold text-white">
                !
              </span>
            ) : (
              <span className="rounded-full border border-ai-200 bg-ai-50 px-2 py-0.5 text-[10px] font-semibold text-ai-700">
                {data.badge}
              </span>
            )}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}

const edgeTypes = { mapping: MappingEdge };


const ROW = 28;
const HEAD = 46;
const GAP = 36;

/* The three columns sit far enough apart that edge labels and AI badges have
   their own channel, and no line rides on top of another column's cards. */
const SRC_W = 248;
const TR_X = SRC_W + 240;
const TR_W = 200;
const TR_H = 62;
const CARD_PAD = 14;
const TG_X = TR_X + TR_W + 240;

const portTone = (status) =>
  ({
    confirmed: "#0f9d58",
    suggested: "#7c5cff",
    conflict: "#dc2626",
  })[status] ?? "#c8cdd6";


function repaint(nodes, edges, settled, focus) {
  const ports = new Set();
  fieldMapping.edges.forEach((edge) => {
    if (settled.has(edge.id)) (ports.add(edge.from), ports.add(edge.to));
  });

  const settlePorts = (node) => {
    if (!node.data?.fields) return node.data?.fields;

    const group = node.id.replace(/^(source|target)-/, "");

    return node.data.fields.map((field) =>
      ports.has(`${group}.${field.id}`)
        ? { ...field, portTone: portTone("confirmed") }
        : field,
    );
  };

  if (!focus) {
    return {
      nodes: nodes.map((node) => ({
        ...node,
        data: {
          ...node.data,
          lit: false,
          litField: null,
          dimmed: false,
          fields: settlePorts(node),
        },
      })),
      edges: edges.map((edge) => ({
        ...edge,
        data: {
          ...edge.data,
          status: settled.has(edge.data?.mappingId)
            ? "confirmed"
            : edge.data?.status,
          dimmed: false,
        },
      })),
    };
  }

  const open = fieldMapping.edges.find((entry) => entry.id === focus);
  const [fromGroup, fromField] = open.from.split(".");
  const [toGroup, toField] = open.to.split(".");
  const litMappings = new Set([open.id]);
  const litRules = new Set(open.via ?? []);
  fieldMapping.edges.forEach((entry) => {
    if ((entry.via ?? []).some((ruleId) => litRules.has(ruleId))) {
      litMappings.add(entry.id);
    }
  });

  const litNodes = new Set([`source-${fromGroup}`, `target-${toGroup}`]);
  (open.via ?? []).forEach((ruleId) => litNodes.add(`transform-${ruleId}`));

  return {
    nodes: nodes.map((node) => {
      const group = node.id.replace(/^(source|target)-/, "");
      const lit = litNodes.has(node.id);

      return {
        ...node,
        data: {
          ...node.data,
          lit,
          litField:
            lit && group === fromGroup
              ? fromField
              : lit && group === toGroup
                ? toField
                : null,
          dimmed: !lit,
          fields: settlePorts(node),
        },
      };
    }),
    edges: edges.map((edge) => {
      const lit = litMappings.has(edge.data?.mappingId);

      return {
        ...edge,
        data: {
          ...edge.data,
          status: settled.has(edge.data?.mappingId)
            ? "confirmed"
            : edge.data?.status,
          lit,
          dimmed: !lit,
        },
      };
    }),
  };
}

function buildGraph(edgesByRef) {
  const nodes = [];
  const edges = [];
  const transformTone = {};

  /* ---- Column order ----
     Fields that feed each other are pulled onto matching rows before
     anything is drawn. One barycentre sweep per side: targets order from the
     source order, then sources from the target order, then targets once
     more. This is what keeps lines running parallel between the columns
     instead of crossing the whole canvas. */
  const edgeEnds = fieldMapping.edges.map((edge) => ({
    from: edge.from.split(".")[0],
    to: edge.to.split(".")[0],
  }));

  const rankOf = (ids) =>
    Object.fromEntries(ids.map((id, index) => [id, index]));

  const barySort = (ids, otherRank, side) => {
    const acc = new Map(ids.map((id) => [id, { sum: 0, n: 0 }]));
    edgeEnds.forEach((end) => {
      const [key, other] =
        side === "source" ? [end.from, end.to] : [end.to, end.from];
      const bucket = acc.get(key);
      if (!bucket) return;
      const index = otherRank[other];
      if (index === undefined) return;
      bucket.sum += index;
      bucket.n += 1;
    });
    return [...ids].sort(
      (a, b) =>
        acc.get(a).sum / Math.max(acc.get(a).n, 1) -
        acc.get(b).sum / Math.max(acc.get(b).n, 1),
    );
  };

  const sourcesById = Object.fromEntries(
    fieldMapping.nodes.map((node) => [node.id, node]),
  );
  const targetsById = Object.fromEntries(
    fieldMapping.targets.map((target) => [target.id, target]),
  );

  let targetOrder = barySort(
    fieldMapping.targets.map((target) => target.id),
    rankOf(fieldMapping.nodes.map((node) => node.id)),
    "target",
  );
  const sourceOrder = barySort(
    fieldMapping.nodes.map((node) => node.id),
    rankOf(targetOrder),
    "source",
  );
  targetOrder = barySort(
    fieldMapping.targets.map((target) => target.id),
    rankOf(sourceOrder),
    "target",
  );

  const columnTops = (order, byId) => {
    const tops = {};
    let y = 0;
    order.forEach((id) => {
      tops[id] = y;
      y += HEAD + byId[id].fields.length * ROW + GAP;
    });
    return tops;
  };

  const sourceTops = columnTops(sourceOrder, sourcesById);
  const targetTops = columnTops(targetOrder, targetsById);
  const targetHeights = Object.fromEntries(
    targetOrder.map((id) => [id, HEAD + targetsById[id].fields.length * ROW]),
  );

  const portY = (ref) => {
    const [group, fieldId] = ref.split(".");

    /* A source and a target can share a group id (e.g. Adobe Campaign and
       the Campaign table), so the node is picked by which of the two lists
       actually holds the field. */
    const node = [sourcesById[group], targetsById[group]].find(
      (entry) =>
        entry && entry.fields.some((field) => field.id === fieldId),
    );
    if (!node) return 0;
    const index = node.fields.findIndex((field) => field.id === fieldId);
    if (index < 0) return 0;
    const tops = node === sourcesById[group] ? sourceTops : targetTops;
    return tops[group] + HEAD + index * ROW + ROW / 2;
  };

  const withTone = (group, fields) =>
    fields.map((field) => ({
      ...field,
      portTone: portTone(
        (edgesByRef[`${group}.${field.id}`] ?? [])[0]?.status,
      ),
    }));

  sourceOrder.forEach((id) => {
    const node = sourcesById[id];
    nodes.push({
      id: `source-${id}`,
      type: "source",
      position: { x: 0, y: sourceTops[id] },
      data: {
        title: node.title,
        subtitle: node.subtitle,
        icon: node.icon,
        fields: withTone(id, node.fields),
      },
    });
  });

  targetOrder.forEach((id) => {
    const target = targetsById[id];
    nodes.push({
      id: `target-${id}`,
      type: "target",
      position: { x: TG_X, y: targetTops[id] },
      data: {
        title: target.title,
        tech: target.tech,
        icon: target.icon,
        fields: withTone(id, target.fields),
      },
    });
  });

  /* ---- Line fan-out ----
     Two mappings leaving the same port, or arriving at the same port, get
     different curve strengths so they spread apart instead of riding on top
     of each other. */
  const fans = { from: {}, to: {} };
  fieldMapping.edges.forEach((edge) => {
    (fans.from[edge.from] ??= []).push(edge.id);
    (fans.to[edge.to] ??= []).push(edge.id);
  });

  const curveFor = (edge) => {
    const spread = (port) => {
      const list = fans[port] ?? [];
      const at = list.indexOf(edge.id);
      return at < 0 || list.length < 2
        ? 0
        : (at - (list.length - 1) / 2) * 0.08;
    };
    return Math.min(
      0.62,
      Math.max(0.24, 0.36 + spread(edge.from) + spread(edge.to)),
    );
  };

  /* ---- Rule cards ----
     Cards live alone on the middle column. They start at the midpoint of the
     ports they serve, scanned top to bottom, and each is nudged off the row
     a straight mapping runs along and off any card it would land on, so no
     line passes behind a card and no two cards touch. */
  const directEdges = fieldMapping.edges.filter(
    (edge) => !(edge.via ?? []).length,
  );

  /* Each straight mapping gets a private lane x, sorted by the row it lands
     on so the lanes nest without crossing each other. */
  const lanes = {};
  [...directEdges]
    .sort((a, b) => portY(a.to) - portY(b.to))
    .forEach((edge, index) => {
      lanes[edge.id] = SRC_W + 32 + index * 16;
    });

  const laneRows = directEdges.map((edge) => portY(edge.to));

  const stations = fieldMapping.transforms.map((rule) => {
    const touching = fieldMapping.edges.filter((edge) =>
      (edge.via ?? []).includes(rule.id),
    );
    const mean = touching.length
      ? touching.reduce(
        (total, edge) => total + portY(edge.from) + portY(edge.to),
        0,
      ) /
      touching.length /
      2
      : 120;

    transformTone[rule.id] = touching.length
      ? touching.reduce(
        (worstSoFar, edge) =>
          edge.status === "conflict" || edge.status === "confirmed"
            ? edge.status
            : worstSoFar,
        "idle",
      )
      : "idle";

    return { rule, mean };
  });

  const centres = {};
  const placedCentres = [];

  const collides = (centre) =>
    laneRows.some(
      (row) => Math.abs(row - centre) < TR_H / 2 + CARD_PAD,
    ) ||
    placedCentres.some((other) => Math.abs(other - centre) < TR_H + 24);

  stations
    .sort((a, b) => a.mean - b.mean)
    .forEach(({ rule, mean }) => {
      let centre = mean;
      if (collides(centre)) {
        for (let step = 6; step < 4000; step += 6) {
          if (!collides(mean + step)) {
            centre = mean + step;
            break;
          }
          if (!collides(mean - step)) {
            centre = mean - step;
            break;
          }
        }
      }
      placedCentres.push(centre);
      centres[rule.id] = centre;

      nodes.push({
        id: `transform-${rule.id}`,
        type: "transform",
        position: { x: TR_X, y: centre - TR_H / 2 },
        data: {
          title: rule.title,
          rule: rule.rule,
          tone: transformTone[rule.id],
        },
      });
    });

  fieldMapping.edges.forEach((edge) => {
    const [fromGroup, fromField] = edge.from.split(".");
    const [toGroup, toField] = edge.to.split(".");
    const via = (edge.via ?? []).filter((rule) => centres[rule] !== undefined);
    const curvature = curveFor(edge);

    if (via.length) {
      edges.push({
        id: `${edge.id}-in`,
        source: `source-${fromGroup}`,
        sourceHandle: fromField,
        target: `transform-${via[0]}`,
        targetHandle: "in",
        type: "mapping",
        data: {
          status: edge.status,
          mappingId: edge.id,
          curvature,
          badge:
            edge.status === "suggested" || edge.status === "review"
              ? `AI · ${edge.confidence ?? 0}%`
              : null,
          conflict: edge.status === "conflict",
        },
      });
      edges.push({
        id: `${edge.id}-out`,
        source: `transform-${via.at(-1)}`,
        sourceHandle: "out",
        target: `target-${toGroup}`,
        targetHandle: toField,
        type: "mapping",
        data: { status: edge.status, mappingId: edge.id, curvature },
      });
      return;
    }

    edges.push({
      id: edge.id,
      source: `source-${fromGroup}`,
      sourceHandle: fromField,
      target: `target-${toGroup}`,
      targetHandle: toField,
      type: "mapping",
      data: {
        status: edge.status,
        mappingId: edge.id,
        lane: lanes[edge.id],
        badge:
          edge.status === "suggested" || edge.status === "review"
            ? `AI · ${edge.confidence ?? 0}%`
            : null,
        conflict: edge.status === "conflict",
      },
    });
  });

  return { nodes, edges, targetHeights };
}

const groupByRef = (edges) => {
  const byRef = {};

  edges.forEach((edge) => {
    (byRef[edge.from] ??= []).push(edge);
    (byRef[edge.to] ??= []).push(edge);
  });

  return byRef;
};

function MappingInspector({ mapping, isResolved, resolution, onClose, onResolve }) {
  const details = fieldMapping.details[mapping.id] ?? {};
  const [choice, setChoice] = useState(null);
  const chosen =
    resolution && resolution.mappingId === mapping.id ? resolution : null;

  return (
    <aside
      aria-label="Mapping details"
      className="absolute inset-y-0 right-0 z-10 w-[360px] max-w-full overflow-y-auto border-l border-line bg-surface/95 shadow-lg backdrop-blur-sm"
    >
      <header className="flex items-start gap-2 border-b border-line px-4 py-3">
        <span
          className="tag shrink-0"
          data-tone={
            mapping.status === "conflict"
              ? "danger"
              : mapping.status === "suggested"
                ? "ai"
                : "success"
          }
        >
          {mapping.status === "conflict" && (
            <ExclamationTriangleIcon
              className="h-3 w-3 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          )}
          {mapping.status === "suggested" && (
            <SparklesIcon
              className="h-3 w-3 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
          )}
          {STATUS_LABEL[mapping.status]}
        </span>

        {details.usedIn?.map((use) => (
          <span key={use} className="tag shrink-0">
            Used in {use}
          </span>
        ))}

        <button
          type="button"
          onClick={onClose}
          className="link ml-auto shrink-0 text-[12px]"
        >
          Close
        </button>
      </header>

      <div className="flex flex-col gap-3 px-4 py-3 text-[13px]">
        <div>
          <p className="text-[11px] font-semibold text-ink-3 uppercase">From</p>
          <p className="mt-0.5 font-mono text-ink-2">{mapping.from}</p>
        </div>

        <div>
          <p className="text-[11px] font-semibold text-ink-3 uppercase">To</p>
          <p className="mt-0.5 text-ink-2">{mapping.to}</p>
        </div>

        {mapping.via?.length > 0 && (
          <div>
            <p className="text-[11px] font-semibold text-ink-3 uppercase">
              Conversion rule
            </p>
            <p className="mt-0.5 text-ink-2">
              {fieldMapping.transforms
                .filter((rule) => mapping.via.includes(rule.id))
                .map((rule) => `${rule.title}: ${rule.rule}`)
                .join(" · ")}
            </p>
          </div>
        )}

        {details.issue && (
          <div className="rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2.5">
            <p className="flex items-center gap-1.5 font-semibold text-danger-700">
              <ExclamationTriangleIcon
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Why this is a conflict
            </p>
            <p className="mt-1 leading-5 text-ink-2">{details.issue}</p>
          </div>
        )}

        {!details.issue && details.rationale && (
          <p className="flex items-start gap-1.5 leading-5 text-ink-2">
            <SparklesIcon
              className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ai-600"
              aria-hidden="true"
              {...ICON}
            />
            {details.rationale}
          </p>
        )}

        {isResolved && (
          <p className="flex items-center gap-1.5 rounded-ctl border border-success-200 bg-success-50 px-3 py-2 text-[12px] leading-5 font-medium text-success-700">
            <CheckIcon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
            Resolved{chosen ? ` — ${chosen.label}` : ""}.
          </p>
        )}

        {details.codes && (
          <ValueTable
            title="How the values line up"
            rows={details.codes}
            first="Source value"
            second="Result"
          />
        )}
        {details.samples && (
          <ValueTable
            title="Example records"
            rows={details.samples}
            first="Source"
            second="Lands as"
          />
        )}

        {details.precedence && (
          <fieldset className="mt-1">
            <legend className="text-[11px] font-semibold text-ink-3 uppercase">
              Which source wins?
            </legend>
            <div className="mt-2 flex flex-col gap-1.5">
              {details.precedence.map((option) => (
                <label
                  key={option.value}
                  className={`flex cursor-pointer items-start gap-2 rounded-ctl border px-3 py-2 transition-colors duration-150 ${choice === option.value
                      ? "border-primary bg-blue-25"
                      : "border-line hover:border-line-strong"
                    }`}
                >
                  <input
                    type="radio"
                    name="precedence"
                    checked={choice === option.value}
                    onChange={() => setChoice(option.value)}
                    className="mt-1 h-3.5 w-3.5 accent-[var(--color-primary)]"
                  />
                  <span>
                    <span className="block font-medium text-ink">
                      {option.label}
                    </span>
                    <span className="block text-[12px] text-ink-3">
                      {option.help}
                    </span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {details.rule && (
          <p className="text-[12px] text-ink-3">Rule: {details.rule}</p>
        )}
      </div>

      <footer className="border-t border-line px-4 py-3">
        {details.precedence ? (
          <button
            type="button"
            disabled={!choice || isResolved}
            onClick={() => onResolve(mapping.id, choice)}
            className="btn btn--primary w-full"
          >
            <CheckIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {isResolved ? "Conflict resolved" : "Resolve conflict"}
          </button>
        ) : (
          <button
            type="button"
            onClick={() => onResolve(mapping.id, "confirmed")}
            className="btn btn--primary w-full"
          >
            <CheckIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Looks right
          </button>
        )}
      </footer>
    </aside>
  );
}

function ValueTable({ title, rows, first, second }) {
  return (
    <div>
      <p className="text-[11px] font-semibold text-ink-3 uppercase">{title}</p>
      <table className="mt-1.5 w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-line">
            <th
              scope="col"
              className="py-1 pr-2 text-[11px] font-medium text-ink-3"
            >
              {first}
            </th>
            <th scope="col" className="py-1 text-[11px] font-medium text-ink-3">
              {second}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([left, right]) => (
            <tr
              key={`${left}-${right}`}
              className="border-b border-line last:border-b-0"
            >
              <td className="py-1 pr-2 font-mono text-[11px] text-ink-2">
                {left}
              </td>
              <td className="py-1 text-[12px] text-ink-2">{right}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const countsOf = (edges) => {
  const byRef = groupByRef(edges);
  const suggestions = edges.filter(
    (edge) => edge.status === "suggested",
  ).length;
  const conflicts = edges.filter((edge) => edge.status === "conflict").length;
  const sourceFields = fieldMapping.nodes.reduce(
    (total, node) => total + node.fields.length,
    0,
  );

  return { byRef, suggestions, conflicts, sourceFields };
};

function MatchingFields({ step }) {
  return (
    <Loader
      title="Matching fields to the lead data model"
      subtitle="Comparing discovered source fields with canonical lead entities and proposing transformation rules."
      lines={fieldMapping.prepareSteps}
      current={step}
      agent={{
        title: "Data Mapping agent",
        icon: SparklesIcon,
        desc: "Analyzes schemas, compares values, and generates conversion rules",
      }}
    />
  );
}

function MapLook({ nodes, edges }) {
  const { setNodes, setEdges } = useReactFlow();
  const first = useRef(true);

  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }

    setNodes(nodes);
    setEdges(edges);
  }, [nodes, edges, setNodes, setEdges]);

  return null;
}

/**
 * The mapping graph, drawn once and reused.
 *
 * The page gives it a fixed height it fits inside; the fullscreen dialog gives
 * it the height of the dialog instead, so both show the same graph rather than
 * the modal being a second, separately kept copy of it.
 */
function MappingCanvas({
  startNodes,
  startEdges,
  nodeTypes,
  graph,
  onEdgeClick,
  onNodeClick,
  onPaneClick,
  onNodesChange,
  /** Full screen supplies its own provider, so the footer can hold the controls. */
  provider = true,
  /** Full screen moves the controls into the footer instead of over the canvas. */
  controls = true,
  className,
}) {
  /* `relative` anchors the zoom control to the canvas rather than to whatever
     happens to be positioned further up — the page wrapper on the stage screen,
     the dialog panel in fullscreen. */
  const canvas = (
    <div className={`relative ${className}`}>
      <ReactFlow
        defaultNodes={startNodes}
        defaultEdges={startEdges}
        nodeTypes={nodeTypes}
        edgeTypes={edgeTypes}
        fitView
        fitViewOptions={{ padding: 0.08, minZoom: 0.35 }}
        onEdgeClick={onEdgeClick}
        onNodeClick={onNodeClick}
        onPaneClick={onPaneClick}
        onNodesChange={onNodesChange}
        minZoom={0.4}
        maxZoom={1.6}
        proOptions={PRO}
        className="bg-transparent"
      >
        <Background
          variant={BackgroundVariant.Dots}
          gap={18}
          size={1.5}
          color="var(--border)"
        />
        <MapLook nodes={graph.nodes} edges={graph.edges} />
      </ReactFlow>

      {controls && (
        <div className="absolute right-4 bottom-4">
          <DiagramControls />
        </div>
      )}
    </div>
  );

  return provider ? <ReactFlowProvider>{canvas}</ReactFlowProvider> : canvas;
}

export default function FieldMapping({
  system,
  onRequestChanges,
  onApprove,
  onContinueToModel,
}) {
  const location = useLocation();

  const { byRef } = useMemo(
    () => countsOf(fieldMapping.edges),
    [],
  );

  const { nodes: startNodes, edges: startEdges } = useMemo(
    () => buildGraph(byRef),
    [byRef],
  );

  const mappingState = mappingProgress.use(system.id);
  const resolved = useMemo(
    () => mappingState.resolved ?? [],
    [mappingState.resolved],
  );
  const approved = mappingState.approved;
  const [selected, setSelected] = useState(null);
  const [fullScreen, setFullScreen] = useState(false);
  const [tab, setTab] = useState("diagram");

  const graph = useMemo(
    () => repaint(startNodes, startEdges, new Set(resolved), selected?.id),
    [startNodes, startEdges, resolved, selected],
  );

  const onNodesChange = useCallback(() => { }, []);
  const [preparing, setPreparing] = useState(
    () =>
      location.state?.startMapping === true && !mappedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);

  useEffect(() => {
    if (!preparing) return undefined;

    const steps = fieldMapping.prepareSteps.length;
    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, steps)),
      620,
    );
    const done = setTimeout(
      () => {
        mappedSystems.add(system.id);
        setPreparing(false);
      },
      620 * (steps + 1),
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [preparing, system.id]);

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

  const stamped = () => ({ by: currentUser.name, at: Date.now() });

  /** Settling a conflict records the choice and who made it. It never approves the mapping. */
  const settle = useCallback(
    (mappingId, choice) => {
      const label =
        choice != null
          ? fieldMapping.details[mappingId]?.precedence?.find(
              (option) => option.value === choice,
            )?.label ?? String(choice)
          : null;

      mappingProgress.write(system.id, (current) => ({
        ...current,
        resolved: [...new Set([...(current.resolved ?? []), mappingId])],
        log: { ...(current.log ?? {}), [mappingId]: stamped() },
        resolution:
          choice != null
            ? { mappingId, choice, label, at: Date.now() }
            : current.resolution ?? null,
      }));
    },
    [system.id],
  );

  const accept = useCallback(
    (edge) => settle(edge.id, null),
    [settle],
  );

  const acceptAll = useCallback(() => {
    const highConfidence = fieldMapping.edges
      .filter(
        (edge) => edge.status === "suggested" && (edge.confidence ?? 0) >= 90,
      )
      .map((edge) => edge.id);

    mappingProgress.write(system.id, (current) => ({
      ...current,
      resolved: [...new Set([...(current.resolved ?? []), ...highConfidence])],
      log: {
        ...(current.log ?? {}),
        ...Object.fromEntries(highConfidence.map((id) => [id, stamped()])),
      },
    }));
  }, [system.id]);

  /** A field with no mapping: send it somewhere, or record why it is left out. */
  const decide = useCallback(
    (ref, next) =>
      mappingProgress.write(system.id, (current) => ({
        ...current,
        decisions: { ...(current.decisions ?? {}), [ref]: { ...next, ...stamped() } },
      })),
    [system.id],
  );

  const undoDecision = useCallback(
    (ref) =>
      mappingProgress.write(system.id, (current) => {
        const { [ref]: removed, ...rest } = current.decisions ?? {};
        void removed;
        return { ...current, decisions: rest };
      }),
    [system.id],
  );

  /** One owner approves. When every owner has, the mapping is approved and locked. */
  const sign = useCallback(
    (roleId) =>
      mappingProgress.write(system.id, (current) => {
        if (current.signoffs?.[roleId]) return current;

        const signoffs = {
          ...(current.signoffs ?? {}),
          [roleId]: { at: new Date().toISOString() },
        };

        return {
          ...current,
          signoffs,
          approved: mappingGate.signers.every((signer) => signoffs[signer.id]),
        };
      }),
    [system.id],
  );

  const openMapping = useCallback((mappingId) => {
    const mapping = fieldMapping.edges.find((entry) => entry.id === mappingId);
    if (mapping) setSelected(mapping);
  }, []);

  const onEdgeClick = useCallback(
    (_, edge) => openMapping(edge.data?.mappingId),
    [openMapping],
  );

  const onNodeClick = useCallback(
    (_, node) => {
      const first = fieldMapping.edges.find((entry) =>
        node.id === `source-${entry.from.split(".")[0]}`
          ? true
          : node.id === `target-${entry.to.split(".")[0]}`
            ? true
            : (entry.via ?? []).includes(node.id.replace("transform-", "")),
      );

      openMapping(first?.id);
    },
    [openMapping],
  );

  const activeMapping = selected
    ? {
      ...selected,
      status: resolved.includes(selected.id) ? "confirmed" : selected.status,
    }
    : null;

  const decisions = mappingState.decisions ?? {};
  const log = mappingState.log ?? {};
  const signoffs = mappingState.signoffs ?? {};

  /* The edges as they stand: an accepted suggestion or a settled conflict is confirmed. */
  const edges = fieldMapping.edges.map((edge) => ({
    ...edge,
    status: resolved.includes(edge.id) ? "confirmed" : edge.status,
  }));

  /* The source fields come from the Sources tab, so what is added or changed there shows up here. */
  const sourcesState = sourcesProgress.use(system.id);
  const resolvedSources = useMemo(() => resolveSources(sourcesState), [sourcesState]);
  const groups = useMemo(() => {
    const asField = (field) => ({
      id: field.id,
      label: field.label ?? field.id,
      type: field.type ?? "text",
      pii: field.pii,
    });

    const known = fieldMapping.nodes.map((node) => {
      const found = resolvedSources.find((entry) => entry.id === node.source);
      const have = new Set(node.fields.map((field) => field.id));
      const extra = (found?.fields ?? [])
        .filter((field) => !have.has(field.id))
        .map(asField);

      return {
        id: node.id,
        title: node.title,
        fields: [...node.fields.map(asField), ...extra],
      };
    });
    const knownSources = new Set(fieldMapping.nodes.map((node) => node.source));
    const added = resolvedSources
      .filter((entry) => !knownSources.has(entry.id) && entry.direction !== "out")
      .map((entry) => ({
        id: entry.id,
        title: entry.name,
        added: true,
        fields: (entry.fields ?? []).map(asField),
      }));

    return [...known, ...added];
  }, [resolvedSources]);

  const total = groups.reduce((sum, group) => sum + group.fields.length, 0);
  const openUnmapped = groups.reduce(
    (sum, group) =>
      sum +
      group.fields.filter((field) => {
        const ref = `${group.id}.${field.id}`;
        return !edges.some((edge) => edge.from === ref) && !decisions[ref];
      }).length,
    0,
  );
  const requiredTargets = fieldMapping.tray.required;
  const openRequired = requiredTargets.filter((item) => !decisions[item.ref]).length;
  const outstanding = openUnmapped + openRequired;
  const mapped = total - openUnmapped;
  const remainingConflicts = edges.filter((edge) => edge.status === "conflict").length;
  const openSuggestions = edges.filter((edge) => edge.status === "suggested").length;
  const highConfidence = edges.filter(
    (edge) => edge.status === "suggested" && (edge.confidence ?? 0) >= 90,
  ).length;
  const directCount = fieldMapping.edges.filter(
    (edge) => !(edge.via ?? []).length && edge.status !== "conflict",
  ).length;
  const ruleCount = fieldMapping.edges.filter(
    (edge) => (edge.via ?? []).length && edge.status !== "conflict",
  ).length;
  const sourcesReady = resolvedSources.every((source) => sourceNeeds(source).length === 0);

  const targetOptions = fieldMapping.targets.map((entity) => ({
    label: entity.title,
    items: entity.fields.map((field) => ({
      ref: `${entity.id}.${field.id}`,
      label: field.label,
    })),
  }));
  const sourceOptions = groups.map((group) => ({
    label: group.title,
    items: group.fields.map((field) => ({
      ref: `${group.id}.${field.id}`,
      label: field.label,
    })),
  }));


  if (preparing) {
    return <MatchingFields step={step} />;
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
              Field Mapping &amp; Transformation
            </h2>
            <p className="mt-1.5 max-w-[560px] text-[13px] leading-5 text-ink-2">
              Map discovered source fields to canonical lead entities with AI
              confidence matching and conversion rules.
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              { label: "Mapped", value: `${mapped}/${total}` },
              { label: "To accept", value: openSuggestions },
              { label: "Conflicts", value: remainingConflicts },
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

        <section
          aria-label="Can the data be built?"
          className="grid gap-px border-b border-line bg-line sm:grid-cols-3"
        >
          {[
            {
              label: "Maps directly",
              value: directCount,
              note: "Same meaning on both sides",
              tone: "text-ink",
            },
            {
              label: "Needs a conversion rule",
              value: ruleCount,
              note: "Converted on the way in",
              tone: "text-ink",
            },
            {
              label: "Cannot be built yet",
              value: remainingConflicts + openRequired,
              note:
                remainingConflicts + openRequired === 0
                  ? "No conflicts, no required field without a source"
                  : "A conflict, or a required field with no source",
              tone:
                remainingConflicts + openRequired === 0
                  ? "text-success-700"
                  : "text-danger-600",
            },
          ].map((cell) => (
            <div key={cell.label} className="bg-surface px-5 py-3 sm:px-6">
              <p className="eyebrow">{cell.label}</p>
              <p className="mt-0.5 flex items-baseline gap-2">
                <span className={`text-[20px] leading-7 font-semibold tabular-nums ${cell.tone}`}>
                  {cell.value}
                </span>
                <span className="text-[12px] leading-4 text-ink-3">{cell.note}</span>
              </p>
            </div>
          ))}
        </section>

        <div className="flex flex-wrap items-center gap-2 border-b border-line px-5 py-3 sm:px-6">
          <div
            role="tablist"
            aria-label="Mapping view"
            className="inline-flex gap-1 rounded-ctl border border-line-strong bg-n-25 p-1"
          >
            {[
              ["diagram", "Diagram", MapIcon, 0],
              ["list", "List by system", ListBulletIcon, outstanding + openSuggestions + remainingConflicts],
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

          <span className="flex-1" />

          {remainingConflicts > 0 && (
            <button
              type="button"
              onClick={() =>
                setSelected(edges.find((edge) => edge.status === "conflict"))
              }
              className="btn btn--secondary btn--sm"
            >
              <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Resolve conflict
            </button>
          )}
          {!approved && (
            <button
              type="button"
              onClick={acceptAll}
              disabled={highConfidence === 0}
              className="btn btn--secondary btn--sm"
            >
              <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Accept all ≥90% ({highConfidence})
            </button>
          )}
          {tab === "diagram" && (
            <button
              type="button"
              onClick={() => setFullScreen(true)}
              className="btn btn--secondary btn--sm"
              aria-haspopup="dialog"
            >
              <ArrowsPointingOutIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Full screen
            </button>
          )}
        </div>

        {tab === "diagram" ? (
          <>
        <div className="flex">
          <div className="min-w-0 flex-1">
            <div className="relative">
              <MappingCanvas
                startNodes={startNodes}
                startEdges={startEdges}
                nodeTypes={nodeTypes}
                graph={graph}
                onEdgeClick={onEdgeClick}
                onNodeClick={onNodeClick}
                onPaneClick={() => setSelected(null)}
                onNodesChange={onNodesChange}
                className="h-[560px] bg-n-25 md:h-[760px]"
              />

              {activeMapping && (
                <MappingInspector
                  mapping={activeMapping}
                  isResolved={resolved.includes(activeMapping.id)}
                  resolution={mappingState.resolution}
                  onClose={() => setSelected(null)}
                  onResolve={settle}
                />
              )}
            </div>
            <ul className="m-0 flex list-none flex-wrap items-center gap-4 border-t border-line px-5 py-3 sm:px-6">
              {[
                ["suggested", "AI suggestion"],
                ["confirmed", "Confirmed"],
                ["conflict", "Conflict"],
              ].map(([status, label]) => (
                <li key={status} className="flex items-center gap-1.5">
                  <svg width="28" height="10" aria-hidden="true">
                    <path
                      d="M1 5 H27"
                      fill="none"
                      stroke={EDGE_STROKE[status]}
                      strokeWidth="1.75"
                      strokeDasharray={
                        status === "suggested" ? "5 4" : undefined
                      }
                    />
                  </svg>
                  <span className="text-[12px] text-ink-2">{label}</span>
                </li>
              ))}
              <li className="flex items-center gap-1.5 text-[12px] text-ink-2">
                <PiiMark />
                Personal data
              </li>
            </ul>
          </div>
        </div>


            {outstanding > 0 && (
              <p className="flex flex-wrap items-center gap-2 border-t border-line bg-warning-50 px-5 py-3 text-[13px] leading-5 text-warning-700 sm:px-6">
                <ExclamationTriangleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                <span>
                  <strong className="font-semibold">{outstanding}</strong>{" "}
                  {outstanding === 1 ? "field has" : "fields have"} no mapping yet.
                  The diagram shows AIAE&rsquo;s matches; decide the rest in the list.
                </span>
                <button
                  type="button"
                  onClick={() => setTab("list")}
                  className="rounded-ctl font-medium underline underline-offset-2 hover:text-warning-700"
                >
                  Open the list
                </button>
              </p>
            )}
          </>
        ) : (
          <>
            <MappingList
              groups={groups}
              edges={edges}
              decisions={decisions}
              log={log}
              requiredTargets={requiredTargets}
              targetOptions={targetOptions}
              sourceOptions={sourceOptions}
              locked={Boolean(approved)}
              onAccept={accept}
              onOpen={(edge) => setSelected(fieldMapping.edges.find((entry) => entry.id === edge.id))}
              onDecide={decide}
              onUndo={undoDecision}
            />
            {activeMapping && (
              <div className="fixed top-0 right-0 bottom-0 z-[70] w-[380px] max-w-full">
                <MappingInspector
                  mapping={activeMapping}
                  isResolved={resolved.includes(activeMapping.id)}
                  resolution={mappingState.resolution}
                  onClose={() => setSelected(null)}
                  onResolve={settle}
                />
              </div>
            )}
          </>
        )}

        <div className="border-t border-line bg-n-25 p-4 sm:p-6">
          <SignoffGate
            id="mapping-signoff"
            code={mappingGate.code}
            title="Approve sources and mapping"
            approvedTitle="Sources and mapping approved"
            intro={`The Data Owner and the Business Owner approve the source systems and the field mapping together. Approving locks both and opens ${mappingGate.unlocks}.`}
            approvedIntro={`The source systems and the mapping are locked. ${mappingGate.unlocks} is next.`}
            covers={[
              `${resolvedSources.length} source systems, each with an owner and confirmed access`,
              `${total} source fields, each with a target or a recorded reason`,
              `${fieldMapping.transforms.length} conversion rules between source and target`,
            ]}
            checks={[
              {
                met: sourcesReady,
                label: sourcesReady
                  ? `All ${resolvedSources.length} source systems ready`
                  : "Some source systems still need input on the Sources tab",
              },
              {
                met: openSuggestions === 0,
                label:
                  openSuggestions === 0
                    ? "Every AI match accepted"
                    : `${openSuggestions} AI ${openSuggestions === 1 ? "match" : "matches"} still to accept`,
              },
              {
                met: remainingConflicts === 0,
                label:
                  remainingConflicts === 0
                    ? "No open conflicts"
                    : `${remainingConflicts} ${remainingConflicts === 1 ? "conflict" : "conflicts"} to settle`,
              },
              {
                met: outstanding === 0,
                label:
                  outstanding === 0
                    ? "Every field mapped or left out with a reason"
                    : `${outstanding} ${outstanding === 1 ? "field needs" : "fields need"} a decision`,
              },
            ]}
            signers={mappingGate.signers}
            signoffs={signoffs}
            approved={Boolean(approved)}
            onSign={sign}
            onRequestChanges={onRequestChanges}
            requestHint="Not right yet? Ask for changes. AIAE revises the mapping and both owners approve it again."
            onContinue={() => (onContinueToModel ?? onApprove)?.()}
            continueLabel={`Continue to ${mappingGate.unlocks}`}
            confirmDescription="You are agreeing that the source systems and the field mapping are right. After both owners approve, any change needs a new version."
            confirmNote={`Approving locks the sources and the mapping and opens ${mappingGate.unlocks}.`}
          />
        </div>
      </article>

      {fullScreen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Field mapping"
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
                Field mapping
              </p>
              <p className="truncate text-[12px] leading-4 text-ink-3">
                Source fields mapped to the technical schema, with AI suggestions
                and conflicts.
              </p>
            </div>
            <span className="tag hidden md:inline-flex" data-tone="success">
              <CheckIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
              {mapped} of {total} mapped
            </span>
            {remainingConflicts > 0 && (
              <span className="tag hidden md:inline-flex" data-tone="danger">
                <ExclamationTriangleIcon className="h-3 w-3 shrink-0" aria-hidden="true" {...ICON} />
                {remainingConflicts} conflict
              </span>
            )}
          </header>

          <div className="relative min-h-0 flex-1">
            <MappingCanvas
              startNodes={graph.nodes}
              startEdges={graph.edges}
              nodeTypes={nodeTypes}
              graph={graph}
              onEdgeClick={onEdgeClick}
              onNodeClick={onNodeClick}
              onPaneClick={() => setSelected(null)}
              onNodesChange={onNodesChange}
              className="h-full bg-n-25"
            />
            {activeMapping && (
              <MappingInspector
                mapping={activeMapping}
                isResolved={resolved.includes(activeMapping.id)}
                resolution={mappingState.resolution}
                onClose={() => setSelected(null)}
                onResolve={settle}
              />
            )}
          </div>

          <footer className="border-t border-line bg-surface px-4 py-2.5 sm:px-5">
            <ul className="m-0 flex list-none flex-wrap items-center gap-4 p-0">
              {[
                ["suggested", "AI suggestion"],
                ["confirmed", "Confirmed"],
                ["conflict", "Conflict"],
              ].map(([status, label]) => (
                <li key={status} className="flex items-center gap-1.5">
                  <svg width="28" height="10" aria-hidden="true">
                    <path
                      d="M1 5 H27"
                      fill="none"
                      stroke={EDGE_STROKE[status]}
                      strokeWidth="1.75"
                      strokeDasharray={status === "suggested" ? "5 4" : undefined}
                    />
                  </svg>
                  <span className="text-[12px] text-ink-2">{label}</span>
                </li>
              ))}
              <li className="flex items-center gap-1.5 text-[12px] text-ink-2">
                <PiiMark />
                Personal data
              </li>
            </ul>
          </footer>
        </div>
      )}
    </div>
  );
}
