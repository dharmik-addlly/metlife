import { needsRecheck } from "./stages.js";

/** Show the review status alongside the exact revision that was checked. */
export default function ReviewFindings({ artifact, label, renderKey }) {
  if (!needsRecheck(artifact)) return null;
  const findings = artifact.review_findings ?? [];
  return <details open className="shrink-0 border-b border-warning-200 bg-warning-50 text-sm">
    <summary tabIndex={0} className="cursor-pointer px-4 py-2.5 font-semibold text-warning-700">
      Saved draft · {artifact.review_incomplete ? "Review interrupted" :
        <>Resolve {findings.length} {findings.length === 1 ? "issue" : "issues"}<span className="hidden sm:inline"> before approval</span></>}
    </summary>
    {findings.length ? <ol aria-label={label} className="max-h-28 list-decimal space-y-3 overflow-y-auto overscroll-contain pr-4 pb-3 pl-9 leading-5 text-ink [overflow-wrap:anywhere] sm:max-h-[min(12rem,22dvh)]">
      {findings.map(({ item_key, scenario_id, location, issue, correction, severity }, index) => <li key={index}>
        {(item_key || scenario_id) && <p className="font-medium" title={location}>{renderKey(item_key || scenario_id, scenario_id)}</p>}
        <p>{severity === "blocker" && <strong>Blocking issue · </strong>}{issue}</p>
        {correction && <p className="mt-1 text-ink-2"><strong>Suggested fix</strong> · {correction}</p>}
      </li>)}
    </ol> : <p className="px-4 pb-3">The saved draft is available to read. Complete the review before approval.</p>}
  </details>;
}
