import { fieldMapping } from "../../../data/mockData";

/** "Phone (E.164)": a field's name for people, from either side of the mapping. */
export const refName = (ref) => {
  const [group, field] = ref.split(".");
  const node = fieldMapping.nodes.find((entry) => entry.id === group);
  const target = fieldMapping.targets.find((entry) => entry.id === group);
  const found =
    node?.fields.find((item) => item.id === field) ??
    target?.fields.find((item) => item.id === field);

  return found?.label ?? field ?? ref;
};

/**
 * Where a stage's inputs and outputs stand on Field mapping.
 *
 * The flow is only as sound as the mapping under it, so each stage is checked
 * against what was decided there:
 *  - "held":      a field was left out, or a required field has no source, and
 *                 the owner recorded why. The stage runs, but that part is held.
 *  - "undecided": the mapping has not decided the field yet.
 *  - "conflict":  the field has a mapping conflict that is still open.
 */
export function stageIssues(stage, decisions, resolved) {
  const issues = [];

  const check = (ref, side) => {
    const edges = fieldMapping.edges.filter((edge) =>
      side === "read" ? edge.from === ref : edge.to === ref,
    );

    if (edges.length > 0) {
      if (edges.some((edge) => edge.status === "conflict" && !resolved.includes(edge.id))) {
        issues.push({
          ref,
          kind: "conflict",
          text: `${refName(ref)} has a mapping conflict that is still open.`,
        });
      }
      return;
    }

    const unmappedSource =
      side === "read" && fieldMapping.tray.unmapped.some((item) => item.ref === ref);
    const requiredTarget =
      side === "write" && fieldMapping.tray.required.some((item) => item.ref === ref);
    if (!unmappedSource && !requiredTarget) return;

    const decision = decisions[ref];

    if (!decision) {
      issues.push({
        ref,
        kind: "undecided",
        text:
          side === "read"
            ? `${refName(ref)} has no target on Field mapping yet.`
            : `${refName(ref)} has no source on Field mapping yet.`,
      });
    } else if (decision.kind === "leave-out") {
      issues.push({
        ref,
        kind: "held",
        text:
          side === "read"
            ? `${refName(ref)} is not used. Left out on Field mapping: ${decision.reason}`
            : `${refName(ref)} is held. ${decision.reason}`,
      });
    }
  };

  stage.reads.forEach((ref) => check(ref, "read"));
  stage.writes.forEach((ref) => check(ref, "write"));

  return issues;
}

/** One word for where a stage stands: "attention", "held" or "ready". */
export const stageState = (issues) =>
  issues.some((issue) => issue.kind !== "held")
    ? "attention"
    : issues.length > 0
      ? "held"
      : "ready";

/** The issue, if any, with one field the mapping holds, leaves out or has not decided. */
export function refIssue(ref, decisions, resolved) {
  const target = fieldMapping.tray.required.some((item) => item.ref === ref);
  const stage = target
    ? { reads: [], writes: [ref] }
    : { reads: [ref], writes: [] };

  return { side: target ? "write" : "read", issue: stageIssues(stage, decisions, resolved)[0] ?? null };
}

/**
 * Where a test case stands against the mapping.
 *  - "blocked":  it needs a field that has no source, or that is still undecided.
 *  - "adjusted": it runs, but without a field the mapping left out.
 */
export function caseIssue(testCase, decisions, resolved) {
  for (const ref of testCase.dependsOn ?? []) {
    const { side, issue } = refIssue(ref, decisions, resolved);
    if (!issue) continue;

    if (issue.kind === "held") {
      return side === "write"
        ? { kind: "blocked", text: `Blocked until it has a source. ${issue.text}` }
        : { kind: "adjusted", text: `Runs without that field. ${issue.text}` };
    }

    return { kind: "blocked", text: `Waits on Field mapping. ${issue.text}` };
  }

  return null;
}
