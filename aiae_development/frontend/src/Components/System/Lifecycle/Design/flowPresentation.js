const actions = {
  validation: "Check",
  verification: "Check",
  processing: "Handle",
  persistence: "Save",
  check: "Check",
};

function flowStepLabel(name) {
  return name.replace(/\s+Outcome$/i, "").replace(
    /^(.+) (Validation|Verification|Processing|Persistence|Check)$/i,
    (_, subject, action) => `${actions[action.toLowerCase()]} ${subject.replace(/\b[A-Z][a-z]+\b/g, (word) => word.toLowerCase())}`,
  );
}

export function flowDecisionLabel(name) {
  return /^authenticate (?:user )?credentials$/i.test(name.trim())
    ? "Are the sign-in details valid?"
    : flowStepLabel(name);
}

export function flowCardLabel(step, { router = false, signIn = false } = {}) {
  if (router) return "Workflows";
  if (isFlowDecision(step)) return flowDecisionLabel(step.name);
  if (!step.transitions.length) {
    if (/^reject invalid login$/i.test(step.name.trim())) return "Couldn’t sign in";
    if (signIn && /^grant application access$/i.test(step.name.trim())) return "Signed in";
  }
  return flowStepLabel(step.name);
}

export function isFlowDecision(step) {
  return step.kind ? step.kind === "decision" : step.transitions.length > 1;
}

export function conditionDetailForDisplay(link, source) {
  if (!link.detail) return link.detail;
  const question = flowDecisionLabel(source.name);
  const normalize = (text) => text.replace(/\bthe\s+/gi, "").replace(/\.$/, "").trim().toLowerCase();
  const detail = normalize(link.detail);
  // Preserve the legacy failure causes, but drop the tautological success caption.
  if (question === "Are the sign-in details valid?") {
    if (link.label === "Yes" && detail === "credentials valid and user authenticated") return undefined;
    if (link.label === "No" && detail === "credentials invalid or account missing") {
      return "The email or password is incorrect, or there’s no account for that email";
    }
  }
  const match = /^(is|are)\s+(.+?)\s+(present|valid|active|allowed|authorized|available)\?$/i.exec(question);
  if (link.label === "Yes" && match && detail === normalize(`${match[2]} ${match[1]} ${match[3]}`)) return undefined;
  return link.detail;
}

const isUnconditional = (condition) => /^(always|then|continue|next)\.?$/i.test(condition.trim());

export function flowCondition(condition) {
  const text = condition.trim();
  const answer = /^(yes|no)(?:\s*[:—–,-]\s*(.+)|[.!]?)$/i.exec(text);
  if (!answer) return { detail: text };
  return { answer: answer[1].toLowerCase() === "yes" ? "Yes" : "No", detail: answer[2] ?? "" };
}

const negative = { present: "missing", valid: "invalid", active: "inactive", allowed: "denied", authorized: "unauthorized", available: "unavailable" };

export function flowBranchConditions(step) {
  const labels = step.transitions.map((edge) => flowCondition(edge.condition));
  const question = flowDecisionLabel(step.name);
  if (labels.length !== 2 || labels.some((label) => label.answer) || !/^(is|are)\b.*\?$/i.test(question)) return labels;
  const terms = question.toLowerCase().match(/\b(present|valid|active|allowed|authorized|available)\b/g) ?? [];
  if (!terms.length) return labels;
  const answers = labels.map(({ detail }) => {
    if (terms.some((term) => new RegExp(`\\b(?:${negative[term]}|not\\s+${term})\\b`, "i").test(detail))) return "No";
    if (terms.every((term) => new RegExp(`\\b${term}\\b`, "i").test(detail))) return "Yes";
    return null;
  });
  return answers.includes("Yes") && answers.includes("No")
    ? labels.map((label, index) => ({ ...label, answer: answers[index] }))
    : labels;
}

export function workflowOptions(start, stepsById) {
  if (!start || start.transitions.length < 2
    || (start.kind ? start.kind !== "router" : !/^(route|dispatch)\b|\b(router|entry point)\b/i.test(start.name))
    || [start.input_ids, start.output_ids].some((items) => items?.length)
    || start.transitions.some(({ to_step_id }) => to_step_id === start.step_id || !stepsById.has(to_step_id))) {
    return [];
  }
  // A dispatch step can still document routing rules or malformed-request handling.
  const incoming = start.transitions.every((edge) => /^incoming\s/i.test(edge.condition.trim()));
  if (!start.kind && !incoming && [start.rules, start.failure_handling].some((items) => items?.length)
    && !/\bneutral (?:intake )?router\b/i.test(start.description ?? "")) {
    return [];
  }
  return start.transitions.map((edge) => {
    const raw = isUnconditional(edge.condition)
      ? flowStepLabel(stepsById.get(edge.to_step_id).name)
      : edge.condition.trim().replace(/\.$/, "");
    const entry = raw.replace(/^incoming\s+/i, "").replace(/\s+request$/i, "");
    const creation = /^(.+) creation$/i.exec(entry);
    const label = /^(?:user )?authentication$/i.test(entry) ? "Sign in"
      : creation ? `Create ${creation[1].toLowerCase()}`
      : entry.charAt(0).toUpperCase() + entry.slice(1);
    return { ...edge, label, routeFrom: start.step_id };
  });
}

function userEntry(condition) {
  const match = /^(?:the )?(?:user|staff(?: member)?|employee|administrator|manager|customer|operator) (selects|chooses|submits|opens|requests|starts|initiates|uploads)\s+(.+)$/i.exec(condition.trim().replace(/\.$/, ""));
  if (!match) return null;
  const [, action, item] = match;
  const label = /^uploads$/i.test(action) ? `Upload ${item}` : item.replace(/\s+request$/i, "");
  return label.charAt(0).toUpperCase() + label.slice(1);
}

// Older views sometimes stop at a prerequisite. Only follow a saved sequence
// of direct, unambiguous transitions. Never infer a shortcut between landmarks.
function handoffContinuation(steps, view, path) {
  const chain = [path.trigger_step_id, ...(path.required_step_ids ?? [])];
  const stop = chain.findIndex((id) => view.handoff_step_ids.includes(id));
  if (stop < 1 || new Set(chain).size !== chain.length || !path.result_step_ids?.length) return [];
  const extra = [];
  for (const [index, from] of chain.entries()) {
    const destinations = index + 1 < chain.length ? [chain[index + 1]] : path.result_step_ids;
    for (const to of destinations) {
      const matches = steps.get(from)?.transitions.filter((edge) => edge.to_step_id === to);
      if (matches?.length !== 1 || !steps.has(to)) return [];
      const { condition } = matches[0];
      if (index < stop) {
        if (!view.branches.some((b) => b.from_step_id === from && b.condition === condition)) return [];
      } else {
        extra.push({ from_step_id: from, condition });
      }
    }
  }
  return extra;
}

const branchKey = ({ from_step_id, condition }) => JSON.stringify([from_step_id, condition]);

function namedWorkflows(steps, workflows, paths, targets) {
  const journeys = targets.filter((target) => target.kind === "journey");
  const runs = paths.flatMap((item) => [item, ...(item.additional_runs ?? [])]);
  const authentication = new Set(targets.filter((t) => t.kind === "authentication").map((t) => t.label));
  const covered = new Set();
  const entries = workflows.filter((view) => !view.scenario_ids?.length).map((view) => {
    const entry = { ...view, to_step_id: view.entry_step_id };
    if (!journeys.some((t) => t.label === view.label)) return entry;
    const branches = new Map(view.branches.map((b) => [branchKey(b), b]));
    if (view.handoff_step_ids?.length) {
      for (const path of runs) {
        const owners = journeys.filter((t) => t.required_step_ids.includes(path.trigger_step_id));
        if (owners.length !== 1 || owners[0].label !== view.label || steps.get(path.trigger_step_id)?.kind === "router") continue;
        for (const branch of handoffContinuation(steps, view, path)) branches.set(branchKey(branch), branch);
      }
    }
    for (const key of branches.keys()) covered.add(key);
    return { ...entry, branches: [...branches.values()] };
  });
  // Keep the combined view if it contains even one additional route.
  return entries.filter((v) => !authentication.has(v.label) || !v.branches?.length
    || v.branches.some((b) => !covered.has(branchKey(b))));
}

/** Offer independent starts and named user actions from existing navigation points. */
export function workflowCatalog(start, stepsById, workflows, paths = [], targets = []) {
  if (workflows?.length) {
    return {
      entries: namedWorkflows(stepsById, workflows, paths, targets),
      boundaries: new Set(),
    };
  }
  if (!start) return { entries: [], boundaries: new Set() };
  const boundaries = new Set();
  const roots = workflowOptions(start, stepsById);
  const primary = /^submit\s+(?:sign[- ]in|log[- ]?in)\s+credentials$/i.test(start.name) ? "Sign in" : flowStepLabel(start.name);
  const entries = roots.length ? [...roots] : [{ to_step_id: start.step_id, label: primary }];
  const destinations = new Set(entries.map(({ to_step_id }) => to_step_id));
  for (const step of stepsById.values()) {
    const routed = workflowOptions(step, stepsById);
    const alternatives = routed.length ? routed : step.transitions.map((edge) => ({
      ...edge, label: userEntry(edge.condition),
    })).filter((edge) => edge.label && stepsById.has(edge.to_step_id) && edge.to_step_id !== step.step_id);
    if (alternatives.length < 2) continue;
    boundaries.add(step.step_id);
    for (const entry of alternatives) {
      if (destinations.has(entry.to_step_id)) continue;
      destinations.add(entry.to_step_id);
      entries.push(entry);
    }
  }
  return { entries, boundaries };
}

/** Select the model's branches without changing the canonical graph. */
export function workflowSteps(stepsById, branches) {
  const conditions = new Map();
  for (const branch of branches) {
    if (!conditions.has(branch.from_step_id)) conditions.set(branch.from_step_id, new Set());
    conditions.get(branch.from_step_id).add(branch.condition);
  }
  return new Map([...stepsById].map(([id, step]) => {
    const transitions = step.transitions.filter((edge) => conditions.get(id)?.has(edge.condition));
    return [id, {
      ...step, transitions, continues: !transitions.length && step.transitions.length > 0,
    }];
  }));
}

export const FLOW_NODE_WIDTH = 224;
export const FLOW_NODE_HEIGHT = 76;

/** Lay out each saved step once, following every branch without looping on retries. */
export function layoutFlow(stepsById, firstId, { complete = false, boundaries = new Set() } = {}) {
  const roots = [];
  const seen = new Map();
  const links = [];
  let missingCount = 0;
  const add = (id, depth) => {
    const node = { step: stepsById.get(id), depth, children: [], boundary: !complete && boundaries.has(id) };
    seen.set(id, node);
    return node;
  };
  for (const id of complete ? [firstId, ...stepsById.keys()] : [firstId]) {
    if (!stepsById.has(id) || seen.has(id)) continue;
    const root = add(id, 0);
    roots.push(root);
    const queue = [root];
    for (const node of queue) {
      if (node.boundary) continue;
      const labels = flowBranchConditions(node.step);
      // Place an evidenced Yes branch before No in either orientation.
      const order = labels.length === 2 && labels[0].answer === "No" && labels[1].answer === "Yes" ? [1, 0] : labels.map((_, i) => i);
      for (const i of order) {
        const edge = node.step.transitions[i];
        const targetId = edge.to_step_id;
        if (!stepsById.has(targetId)) {
          missingCount += 1;
          continue;
        }
        if (!seen.has(targetId)) {
          const child = add(targetId, node.depth + 1);
          node.children.push(child);
          queue.push(child);
        }
        links.push({
          id: `${node.step.step_id}-${i}`,
          source: node.step.step_id,
          target: targetId,
          label: isUnconditional(edge.condition) ? "" : labels[i].answer ?? labels[i].detail,
          ...(labels[i].answer && labels[i].detail && { detail: labels[i].detail }),
        });
      }
    }
  }
  return {
    roots: roots.map(({ step }) => step.step_id),
    nodes: [...seen.values()].map(({ step, boundary, depth, children }) => ({
      step, boundary, depth, children: children.map(({ step: child }) => child.step_id),
    })),
    links: links.map((link) => ({ ...link, returns: seen.get(link.target).depth <= seen.get(link.source).depth })),
    missingCount,
  };
}

// At wide forks a full subtree can leave its parent many screens away.
// Pack each column in branch order, retaining every card's measured height.
function packColumns(columns, ranks, gap) {
  const sizes = ranks.map((_, depth) => columns.get(depth).reduce((sum, node) => sum + node.height + gap, -gap));
  const height = Math.max(...sizes);
  for (const [depth, column] of columns) {
    let y = (height - sizes[depth]) / 2;
    for (const node of column) {
      node.position = { x: ranks[depth].start, y };
      y += node.height + gap;
    }
  }
  return height;
}

function placeBranches(roots, nodesById, ranks, horizontal, branchGap) {
  // Center a step over its own branch band, so one tall note doesn't space out every workflow.
  const measure = (id) => {
    const node = nodesById.get(id);
    node.size = horizontal ? node.height : FLOW_NODE_WIDTH;
    node.childrenSize = node.children.reduce((total, child) => total + measure(child) + branchGap, 0);
    node.childrenSize = Math.max(0, node.childrenSize - branchGap);
    node.band = Math.max(node.size, node.childrenSize);
    return node.band;
  };
  const place = (id, beginning) => {
    const node = nodesById.get(id);
    const offset = beginning + (node.band - node.size) / 2;
    const { start } = ranks[node.depth];
    node.position = horizontal ? { x: start, y: offset } : { x: offset, y: start };
    let childStart = beginning + (node.band - node.childrenSize) / 2;
    for (const child of node.children) {
      place(child, childStart);
      childStart += nodesById.get(child).band + branchGap;
    }
  };
  let nextBand = 0;
  for (const root of roots) {
    const band = measure(root);
    place(root, nextBand);
    nextBand += band + branchGap;
  }
  return Math.max(0, nextBand - branchGap);
}

/** Reserve each rank's full measured height and route non-adjacent edges outside the cards. */
export function positionFlow(graph, heights, horizontal = false, reverse = false) {
  const spans = [];
  const gap = horizontal ? 104 : 48;
  const branchGap = 24;
  const nodesById = new Map(graph.nodes.map((node) => [node.step.step_id, {
    ...node, height: heights.get(node.step.step_id) ?? FLOW_NODE_HEIGHT,
  }]));
  for (const { depth, height } of nodesById.values()) {
    const size = horizontal ? FLOW_NODE_WIDTH : height;
    spans[depth] = Math.max(spans[depth] ?? 0, size);
  }
  let distance = 0;
  const ranks = spans.map((size) => {
    const start = distance;
    distance += size + gap;
    return { start, end: start + size };
  });
  const nodes = [...nodesById.values()];
  const columns = horizontal && Map.groupBy(nodes, (node) => node.depth);
  const compact = columns && [...columns.values()].some((column) => column.length > 8);
  let outerLane = compact
    ? packColumns(columns, ranks, branchGap)
    : placeBranches(graph.roots, nodesById, ranks, horizontal, branchGap);
  // Within a column gap, separate the trunks of independent branches.
  const lanes = new Map();
  let firstRank = 0;
  let lastRank = ranks.at(-1)?.end ?? 0;
  const links = graph.links.map((link) => {
    const source = nodesById.get(link.source).depth;
    const target = nodesById.get(link.target).depth;
    const bypass = target !== source + 1;
    let offset = bypass ? Math.round(gap * 0.8) : gap / 2;
    if (horizontal && !bypass) {
      if (!lanes.has(link.source)) lanes.set(link.source, lanes.size % 7);
      offset += (lanes.get(link.source) - 3) * 8;
    }
    const exit = ranks[source].end + offset;
    const entry = bypass ? ranks[target].start - offset : exit;
    firstRank = Math.min(firstRank, entry);
    lastRank = Math.max(lastRank, exit);
    return { ...link, route: {
      horizontal,
      exit,
      entry,
      ...(bypass && { bypass: (outerLane += 16) }),
    } };
  });
  const length = lastRank - firstRank;
  const bounds = horizontal
    ? { x: firstRank, y: 0, width: length, height: outerLane }
    : { x: 0, y: firstRank, width: outerLane, height: length };
  if (horizontal && reverse) {
    // Mirror geometry only. Keep transition identity, business order and arrow targets.
    const mirror = firstRank + lastRank;
    for (const { position } of nodes) position.x = mirror - position.x - FLOW_NODE_WIDTH;
    for (const { route } of links) {
      route.exit = mirror - route.exit;
      route.entry = mirror - route.entry;
    }
  }
  return { nodes, links, bounds };
}
