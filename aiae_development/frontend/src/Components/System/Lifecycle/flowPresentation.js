const actions = {
  validation: "Check",
  verification: "Check",
  processing: "Handle",
  persistence: "Save",
  check: "Check",
};

export function flowStepLabel(name) {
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

export const isUnconditional = (condition) => /^(always|then|continue|next)\.?$/i.test(condition.trim());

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

/** Offer independent starts and named user actions from existing navigation points. */
export function workflowCatalog(start, stepsById) {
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

/** Reserve each rank's full measured height and route non-adjacent edges outside the cards. */
export function positionFlow(graph, heights, horizontal = false) {
  const spans = [];
  const gap = horizontal ? 80 : 48;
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
  for (const root of graph.roots) {
    const band = measure(root);
    place(root, nextBand);
    nextBand += band + branchGap;
  }
  const nodes = [...nodesById.values()];
  let outerLane = Math.max(0, nextBand - branchGap);
  let firstRank = 0;
  let lastRank = ranks.at(-1)?.end ?? 0;
  const links = graph.links.map((link) => {
    const source = nodesById.get(link.source).depth;
    const target = nodesById.get(link.target).depth;
    const bypass = target !== source + 1;
    const offset = gap * (bypass ? 0.72 : 0.5);
    const exit = ranks[source].end + offset;
    const entry = ranks[target].start - offset;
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
  return { nodes, links, bounds };
}
