export const requirementPriorities = {
  must: { label: "Critical", tone: "danger" },
  should: { label: "High", tone: "warning" },
  could: { label: "Medium", tone: "blue" },
  wont: { label: "Low" },
  decision_required: { label: "Unranked" },
};


/** Format the story's ranking without changing unresolved scenario decisions. */
export function requirementDetails(body) {
  return body.replace(/^(- \*\*Priority:\*\* )(\w+)$/m,
    (line, label, rank) => Object.hasOwn(requirementPriorities, rank)
      ? label + requirementPriorities[rank].label : line);
}
