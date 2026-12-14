import { useState } from "react";
import { ClockIcon } from "@heroicons/react/24/outline";
import EmptyState from "../../util/EmptyState";

const phaseOrder = ["Requirements", "Design", "Validation", "Build", "Handover", "Conversation", "Other activity"];
const stepLabels = {
  context: "Context review", requirements: "Business requirements",
  data_design: "Data design", solution_design: "Architecture",
  test_cases: "Test cases", interactive_prototype: "Interactive prototype", synthetic_data: "Synthetic test data",
  planning: "Implementation plan", build: "Code build", test: "Application testing",
};
const stepOrder = Object.keys(stepLabels);
const compactCount = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });
const exactCount = new Intl.NumberFormat("en-US");
const percent = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 2 });
const measures = { total: "Total", input_tokens: "Input", cached_input_tokens: "Cached input", output_tokens: "Output" };

function recordedTotal(usage) {
  if (usage.input_tokens == null && usage.output_tokens == null) return null;
  return (usage.input_tokens ?? 0) + (usage.output_tokens ?? 0);
}

function TokenCount({ usage, field, missing = "—" }) {
  const { input_tokens: input, requests } = usage;
  const isTotal = field === "total";
  const count = isTotal ? recordedTotal(usage) : usage[field];
  if (count == null) return <span className="text-sm font-normal text-ink-2">{missing}</span>;

  const partial = isTotal
    ? usage.input_tokens_reports < requests || usage.output_tokens_reports < requests
    : usage[`${field}_reports`] < requests;
  const showShare = field === "cached_input_tokens" && !partial && input > 0 && usage.input_tokens_reports === requests;
  return <span className="tabular-nums" title={exactCount.format(count)}>
    <span aria-hidden="true">{compactCount.format(count)}{partial && <sup>*</sup>}</span>
    <span className="sr-only">{exactCount.format(count)} tokens{partial && ", partial count"}</span>
    {showShare && <small className="ml-1 whitespace-nowrap font-normal text-ink-2">({percent.format(count / input)}<span className="sr-only"> of input</span>)</small>}
  </span>;
}

function StageCounts({ usage, fields, projectTotal }) {
  if (!usage?.requests) return <td colSpan={fields.length} className="px-3 py-2 text-right text-xs text-ink-2">No recorded usage</td>;
  const stageTotal = recordedTotal(usage);
  const share = projectTotal > 0 && stageTotal != null ? stageTotal / projectTotal : null;
  return fields.map((field) => <td key={field}
    className={`whitespace-nowrap px-3 py-2 text-right ${field === "total" ? "font-semibold text-ink" : ""}`}>
    <TokenCount usage={usage} field={field} />
    {field === "total" && share != null && <div
      className="ml-auto mt-1 h-1 w-14 overflow-hidden rounded-full bg-n-100"
      title={`${percent.format(share)} of recorded project tokens`}>
      <div aria-hidden="true" className="h-full rounded-full bg-primary" style={{ width: percent.format(share) }} />
      <span className="sr-only">{percent.format(share)} of recorded project tokens</span>
    </div>}
  </td>);
}

function StageRows({ phase, usage, fields, projectTotal }) {
  const [open, setOpen] = useState(false);
  const steps = Object.keys(usage?.steps ?? {}).sort((a, b) => stepOrder.indexOf(a) - stepOrder.indexOf(b));
  const hasSteps = phase !== "Conversation" && steps.length > 0;
  return <>
    <tr>
      <th scope="row" className="px-3 py-3 text-left font-medium text-ink">{phase}</th>
      <StageCounts usage={usage} fields={fields} projectTotal={projectTotal} />
      <td className="w-px whitespace-nowrap px-3 py-2 text-right">
        {hasSteps && <button type="button" className="btn btn--secondary btn--sm"
          aria-expanded={open} onClick={() => setOpen(value => !value)}>
          {open ? "Hide details" : "View details"}<span className="sr-only"> for {phase}</span>
        </button>}
      </td>
    </tr>
    {open && hasSteps && steps.map(step => <tr key={step} className="bg-n-25 text-ink-2">
      <th scope="row" className="py-2 pl-10 pr-2 text-left font-normal">{stepLabels[step] ?? step.replaceAll("_", " ")}</th>
      <StageCounts usage={usage.steps[step]} fields={fields} />
      <td />
    </tr>)}
  </>;
}

export default function ProjectTokenUsage({ usageQuery }) {
  const { currentData: data, isError, isFetching, refetch } = usageQuery;
  const totals = data?.totals;
  const hasCacheCount = totals?.cached_input_tokens != null;
  const fields = ["input_tokens", ...(hasCacheCount ? ["cached_input_tokens"] : []), "output_tokens", "total"];
  const hasPartialCounts = ["input_tokens", "output_tokens", "cached_input_tokens"].some(
    field => totals?.[field] != null && totals[`${field}_reports`] < totals.requests
  );
  if (data?.totals.requests === 0 && !isError) return (
    <div className="flex min-h-0 flex-1 items-center justify-center py-6">
      <EmptyState icon={ClockIcon} size="sm" className="w-full max-w-xl"
        title="No token usage recorded yet"
        description="Token usage will appear here after the first recorded AI request finishes." />
    </div>
  );
  return (
    <div>
      {isError && <p role="alert" className="mb-3 text-sm text-danger-700">
        {data ? "Couldn’t refresh usage. Showing the last result." : "Couldn’t load token usage."}{" "}
        <button type="button" className="font-semibold underline" disabled={isFetching} onClick={refetch}>Retry</button>
      </p>}
      {!data && !isError && <p role="status" className="hint">Loading token usage…</p>}
      {data && data.totals.requests > 0 && <>
        <dl aria-label="Project token totals" className="grid grid-cols-2 gap-px overflow-hidden rounded-ctl border border-line bg-line @min-[590px]/settings-shell:grid-cols-4">
          {Object.entries(measures).map(([field, label]) => <div key={field} className="bg-panel px-4 py-3">
            <dt className="type-caption">{field === "total" ? "Project total" : label}</dt>
            <dd className={`mt-1 text-xl font-semibold leading-7 tracking-tight ${field === "total" ? "text-primary-ink" : "text-ink"}`}>
              <TokenCount usage={totals} field={field} missing="Not reported" />
            </dd>
          </div>)}
        </dl>
        <h3 className="mt-6 mb-2.5 text-sm font-semibold text-ink">Usage by stage</h3>
        <div className="relative overflow-x-auto rounded-ctl border border-line">
          <table aria-label="Project and stage token usage" className="w-full text-sm">
            <thead className="border-b border-line bg-n-25 text-ink-2">
              <tr><th scope="col" className="eyebrow py-2.5 pl-3 text-left">Stage</th>
                {fields.map((field) => <th key={field} scope="col" className="eyebrow whitespace-nowrap px-3 py-2.5 text-right">{measures[field]}</th>)}
                <th scope="col"><span className="sr-only">Stage details</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {phaseOrder.filter(phase => data.stages[phase] || !["Conversation", "Other activity"].includes(phase)).map(phase => (
                <StageRows key={phase} phase={phase} usage={data.stages[phase]} fields={fields} projectTotal={recordedTotal(totals)} />
              ))}
            </tbody>
          </table>
        </div>
        <p className="hint mt-3">
          Bars show each stage’s share of recorded tokens.{hasCacheCount && " Input includes cached tokens."}
          {hasPartialCounts && " * Partial count."}
        </p>
      </>}
    </div>
  );
}
