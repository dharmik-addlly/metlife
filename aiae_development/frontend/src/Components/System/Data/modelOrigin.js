import { fieldMapping } from "../../../data/mockData";

/** "Web / campaign lead forms · Phone (E.164)": a source field, named for people. */
const sourceName = (ref) => {
  const [group, field] = ref.split(".");
  const node = fieldMapping.nodes.find((entry) => entry.id === group);
  const found = node?.fields.find((item) => item.id === field);

  return node && found ? `${node.title} · ${found.label}` : ref;
};

const ruleTitle = (id) =>
  fieldMapping.transforms.find((rule) => rule.id === id)?.title ?? id;

/**
 * Where a column's value comes from, read from what Field mapping decided.
 *
 *  - "mapped":    fed from one or more source fields.
 *  - "held":      required, but no source, and the owner recorded why.
 *  - "none":      required, no source, and Field mapping has not decided it.
 *  - "system" / "rule" / "reference" / "link": set without a source field.
 */
export function fieldOrigin(entityId, field, decisions = {}) {
  const ref = `${entityId}.${field.id}`;
  const edges = fieldMapping.edges.filter((edge) => edge.to === ref);

  if (edges.length > 0) {
    return {
      kind: "mapped",
      text: edges
        .map((edge) => {
          const rules = (edge.via ?? []).map(ruleTitle);
          return rules.length
            ? `${sourceName(edge.from)}, through "${rules.join('", "')}"`
            : sourceName(edge.from);
        })
        .join("; and "),
    };
  }

  const required = fieldMapping.tray.required.find((item) => item.ref === ref);

  if (required) {
    const decision = decisions[ref];

    if (!decision) {
      return { kind: "none", text: "No source yet. Field mapping has not decided this field." };
    }
    if (decision.kind === "map") {
      return {
        kind: "mapped",
        text: `${sourceName(decision.to)}, chosen on Field mapping.`,
      };
    }
    return { kind: "held", text: `Held. ${decision.reason}` };
  }

  if (field.from === "system") {
    return { kind: "system", text: "Set by the system when the record is created." };
  }
  if (field.rule) return { kind: "rule", text: `Set by a rule: ${field.rule}.` };
  if (field.reference) {
    return { kind: "reference", text: "A reference list. It is not read from a source." };
  }
  if (field.fk) return { kind: "link", text: `Links to ${field.fk}.` };

  return { kind: "system", text: "Part of the lead record." };
}
