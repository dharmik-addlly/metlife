export const boxWidth = 316;
const gap = 124;
const rowGap = 72;
export const portY = 20;
const header = 42;
const row = 30;

function tableRows(entity, expanded, foreignKeys, preview) {
  const keys = entity.fields.filter((field) => field.primary_key || foreignKeys.has(field.name));
  const rows = expanded || entity.fields.length <= preview ? entity.fields :
    [...keys, ...entity.fields.filter((field) => !keys.includes(field))].slice(0, preview);
  const more = entity.fields.length > preview;
  const height = header + row * (rows.length + Number(more)) + 2;
  return { rows, more, height, expanded, foreignKeys };
}

// Prefer neighboring columns. Every intervening column needs an extra pair
// of bends. Swap slots only when the combined cost of incident links falls.
function shortenLinks(placed, adjacent) {
  const ids = [...placed.keys()];
  if (ids.length < 5 || ids.length > 80) return;
  function cost(id, slot, skip) {
    let total = 0;
    for (const other of adjacent.get(id)) {
      if (other === skip || other === id) continue;
      const peer = placed.get(other);
      const dx = Math.abs(slot.x - peer.x);
      total += Math.abs(slot.y - peer.y) + (dx === 0 ? 1 : (dx - 1) * 4);
    }
    return total;
  }
  for (let pass = 0; pass < 3; pass++) {
    let changed = false;
    for (const [i, a] of ids.entries()) {
      for (let j = i + 1; j < ids.length; j++) {
        const b = ids[j];
        const left = placed.get(a);
        const right = placed.get(b);
        if (cost(a, right, b) + cost(b, left, a) >= cost(a, left, b) + cost(b, right, a)) continue;
        placed.set(a, right);
        placed.set(b, left);
        changed = true;
      }
    }
    if (!changed) break;
  }
}

export function entityKind(entity) {
  if (entity.entity_kind) return entity.entity_kind;
  // Older artifacts describe stateless contracts only in their purpose.
  if (/\btransient\b.*\brequest contract\b/i.test(entity.purpose)) return "request";
  if (/\boutbound\b.*\bexport contract\b/i.test(entity.purpose)) return "export";
  return "record";
}

// Place the most connected record centrally, then its nearest neighbors.
// Independent records occupy the remaining cells.
export function entityGraph(model, expanded = new Set()) {
  const entities = [...model.entities];
  const adjacent = new Map(entities.map((e) => [e.entity_id, new Set()]));
  const links = model.relationships.filter((edge) =>
    adjacent.has(edge.from_entity_id) && adjacent.has(edge.to_entity_id));
  const foreignKeys = new Map(entities.map((e) => [e.entity_id, new Set()]));
  for (const edge of links) {
    adjacent.get(edge.from_entity_id).add(edge.to_entity_id);
    adjacent.get(edge.to_entity_id).add(edge.from_entity_id);
    if (edge.status === "supported") foreignKeys.get(edge.to_entity_id).add(edge.to_field);
  }
  const columns = Math.min(5, Math.ceil(Math.sqrt(entities.length)));
  const slots = entities.map((_, i) => ({ x: i % columns, y: Math.floor(i / columns) }));
  const center = { x: (columns - 1) / 2, y: (Math.ceil(entities.length / columns) - 1) / 2 };
  const placed = new Map();
  const rank = (id) => adjacent.get(id).size;
  entities.sort((a, b) => rank(b.entity_id) - rank(a.entity_id));
  for (const entity of entities) {
    const id = entity.entity_id;
    const peers = [...adjacent.get(id)].map((key) => placed.get(key)).filter(Boolean);
    const targets = peers.length ? peers : [center];
    const distance = (slot) => targets.reduce((total, p) =>
      total + Math.abs(slot.x - p.x) + Math.abs(slot.y - p.y), 0);
    const index = slots.reduce((best, slot, i) => distance(slot) < distance(slots[best]) ? i : best, 0);
    const [slot] = slots.splice(index, 1);
    placed.set(id, slot);
  }
  shortenLinks(placed, adjacent);
  const preview = entities.length > 12 ? 2 : 4;
  const nodes = entities.map((entity) => {
    const id = entity.entity_id;
    const slot = placed.get(id);
    const table = tableRows(entity, expanded.has(id), foreignKeys.get(id), preview);
    placed.set(id, { ...slot, ...table });
    return { id, type: "record", position: { x: slot.x * (boxWidth + gap), y: 0 },
      measured: { width: boxWidth, height: table.height },
      data: { entity, kind: entityKind(entity), large: entities.length > 4, connected: adjacent.get(id).size > 0, ...table } };
  });
  // Only move tables below the expanded one in its own column.
  const grid = Array.from({ length: columns }, () => []);
  for (const table of placed.values()) grid[table.x][table.y] = table;
  for (const column of grid) {
    let nextY = 0;
    for (const table of column) {
      table.top = nextY;
      nextY += table.height + rowGap;
      table.gutter = nextY - rowGap / 2;
    }
  }
  for (const node of nodes) node.position.y = placed.get(node.id).top;
  const edges = routeEdges(links, placed, grid);
  spreadEndpoints(edges, placed);
  orderTracks(edges, placed);
  return { nodes, edges };
}

function distribute(groups, span, pitch) {
  for (const group of groups.values()) {
    const step = Math.min(pitch, span / group.length);
    group.forEach((assign, i) => assign((i - (group.length - 1) / 2) * step));
  }
}

function reserve(groups, key, assign) {
  if (!groups.has(key)) groups.set(key, []);
  groups.get(key).push(assign);
}

// Allocate tracks by physical gap, including lines arriving from either side.
// Long connections cross each intervening column in the space below a table.
function routeEdges(links, placed, grid) {
  const vertical = new Map();
  const horizontal = new Map();
  const edges = links.map((edge) => {
    const source = edge.from_entity_id;
    const target = edge.to_entity_id;
    const a = placed.get(source);
    const b = placed.get(target);
    const direction = Math.sign(b.x - a.x);
    const leftCount = vertical.get(a.x - 1)?.length ?? 0;
    const rightCount = vertical.get(a.x)?.length ?? 0;
    const right = direction ? direction > 0 :
      a.x === 0 || (a.x < grid.length - 1 && rightCount < leftCount);
    const first = right ? a.x : a.x - 1;
    const tracks = [];
    for (let i = 0; i < Math.max(1, Math.abs(b.x - a.x)); i++) {
      const lane = first + i * direction;
      const track = { x: lane * (boxWidth + gap) + boxWidth + gap / 2 };
      reserve(vertical, lane, (offset) => { track.x += offset; });
      if (i > 0) {
        const crossing = grid[a.x + i * direction][Math.min(a.y, b.y)];
        const previous = tracks[i - 1];
        reserve(horizontal, crossing, (offset) => { previous.y = crossing.gutter + offset; });
      }
      tracks.push(track);
    }
    return { id: edge.relationship_id, type: "relation", source, target,
      sourceHandle: right ? "right" : "left",
      targetHandle: direction > 0 || (!direction && !right) ? "left" : "right",
      data: { edge, tracks } };
  });
  distribute(vertical, gap - 54, 14);
  distribute(horizontal, rowGap - 28, 14);
  return edges;
}

// Opposing fields can share the same height. Separate their endpoints too.
function spreadEndpoints(edges, placed) {
  const ports = new Map();
  function attach(id, side, data, key, other, field) {
    const table = placed.get(id);
    const fieldRow = table.rows.findIndex((item) => item.name === field);
    // Hidden fields connect to the footer. In expanded tables the control moves above the rows.
    const index = fieldRow < 0 ? table.rows.length : fieldRow + Number(table.expanded);
    data[key] = header + row * (index + 0.5) + 1 - portY;
    const lane = side === "right" ? table.x : table.x - 1;
    const group = lane + ":" + (table.top + data[key]);
    if (!ports.has(group)) ports.set(group, []);
    ports.get(group).push({ data, key, y: placed.get(other).y });
  }
  for (const { source, target, sourceHandle, targetHandle, data } of edges) {
    attach(source, sourceHandle, data, "startOffset", target, data.edge.from_field);
    attach(target, targetHandle, data, "endOffset", source, data.edge.to_field);
  }
  for (const group of ports.values()) {
    const pitch = Math.min(12, 24 / group.length);
    group.sort((a, b) => a.y - b.y).forEach(({ data, key }, i) => {
      data[key] += (i - (group.length - 1) / 2) * pitch;
    });
  }
}

// Within a gutter, reorder vertical tracks to minimize
// crossings with their horizontal approaches. Port and row positions stay fixed.
function orderTracks(edges, placed) {
  const lanes = new Map();
  for (const { source, target, data, sourceHandle, targetHandle } of edges) {
    const start = placed.get(source);
    const end = placed.get(target);
    const direction = Math.sign(end.x - start.x);
    const first = sourceHandle === "right" ? start.x : start.x - 1;
    let y = start.top + portY + data.startOffset;
    for (const [i, track] of data.tracks.entries()) {
      const next = track.y ?? end.top + portY + data.endOffset;
      reserve(lanes, first + i * direction, {
        track, y, next, top: Math.min(y, next), bottom: Math.max(y, next),
        fromLeft: sourceHandle === "right", toLeft: targetHandle === "right",
      });
      y = next;
    }
  }
  function crosses(a, b, left) {
    return Number(a.fromLeft === left && a.y > b.top && a.y < b.bottom) +
      Number(a.toLeft === left && a.next > b.top && a.next < b.bottom);
  }
  const cost = (a, b) => crosses(a, b, false) + crosses(b, a, true);
  for (const lane of lanes.values()) {
    const positions = lane.map(({ track }) => track.x);
    const ordered = [];
    for (const incoming of lane) {
      let best = ordered.length, delta = 0, lowest = 0;
      for (let j = ordered.length - 1; j >= 0; j--) {
        delta += cost(incoming, ordered[j]) - cost(ordered[j], incoming);
        if (delta < lowest) {
          lowest = delta;
          best = j;
        }
      }
      ordered.splice(best, 0, incoming);
    }
    ordered.forEach(({ track }, i) => { track.x = positions[i]; });
  }
}

export function relationshipPath(x, y, endX, endY, { tracks }) {
  let path = "M " + x + " " + y;
  for (const track of tracks) {
    path += " H " + track.x;
    if (track.y != null) path += " V " + track.y;
  }
  return path + " V " + endY + " H " + endX;
}
