import { useId } from "react";
import Dropdown from "../../../util/Dropdown.jsx";

import { reviewGroups } from "./reviewPolicyStages.js";

const labelOf = (person) => [person.name || person.email, person.title || person.role].filter(Boolean).join(" · ");

export default function ReviewPolicy({
  getStage, disabled = false, pendingGate, saving = false,
  error, onToggle, onReviewer, missingReviewers, showReviewers = true, requiredOnly = false, compact = false,
}) {
  const id = useId();
  if (compact && !showReviewers) return <section aria-labelledby={`${id}-coverage`} className="py-3">
    <h3 id={`${id}-coverage`} className="mb-2 text-ui font-semibold text-ink">Stages covered</h3>
    <dl className="divide-y divide-line">
      {reviewGroups.map(([title, stages]) => <div key={title} className="grid gap-x-4 gap-y-1 py-2.5 sm:grid-cols-[120px_minmax(0,1fr)]">
        <dt className="text-ui font-medium text-ink">{title}</dt>
        <dd className="text-ui text-ink-2">{stages.map(([, label]) => label).join(" · ")}</dd>
      </div>)}
    </dl>
  </section>;
  return <div className="@container/review-policy min-w-0">
    {!compact && missingReviewers > 0 && <p className="px-4 pt-3 text-sm text-danger-700" role="status">Choose a reviewer for each stage that needs approval.</p>}
    <div className={compact ? "grid gap-x-6 @min-[700px]/review-policy:grid-cols-2" : ""}>
      {(compact ? [reviewGroups.slice(0, 2), reviewGroups.slice(2)] : [reviewGroups]).map((groups, column) => <div key={column} className={compact ? "min-w-0 divide-y divide-line" : "divide-y divide-line px-4"}>
      {groups.map(([title, stages], index) => <section key={title} className={compact ? "py-1.5" : "py-2.5"}
        aria-labelledby={`${id}-group-${index}`}>
        <h4 id={`${id}-group-${index}`} className="mb-1 text-xs font-semibold text-ink-2">{title}</h4>
        <ul className={compact ? "space-y-0" : "space-y-1"}>
          {stages.map(([gate, label]) => {
            const { required, reviewerId, legacyPool, eligible } = getStage(gate);
            const reviewer = eligible.find((person) => person.id === reviewerId);
            const unavailable = Boolean(reviewerId && !reviewer);
            const locked = disabled || saving || Boolean(pendingGate && pendingGate !== gate);
            const hintId = `${id}-reviewer-${gate}-hint`;
            return <li key={gate} className={`min-w-0 ${compact ? "py-0.5" : "py-1"}`}>
              <div className={`grid min-h-9 grid-cols-1 items-center gap-x-3 gap-y-1 @min-[290px]/review-policy:grid-cols-[minmax(0,1fr)_auto] ${showReviewers
                ? requiredOnly ? compact ? "@min-[520px]/review-policy:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]" : "@min-[520px]/review-policy:grid-cols-[minmax(0,1fr)_minmax(220px,45%)]"
                  : "@min-[520px]/review-policy:grid-cols-[minmax(0,1fr)_11rem_minmax(0,30%)]" : ""}`}>
                <span className="min-w-0 break-words text-sm font-medium text-ink">{label}</span>
                {!requiredOnly && <button type="button" role="switch" aria-label={`${label} manual approval`} aria-checked={required} disabled={locked}
                  aria-describedby={pendingGate === gate ? hintId : undefined}
                  onClick={() => onToggle(gate, !required)}
                  className="group flex min-h-9 w-fit items-center gap-2 rounded-ctl text-xs text-ink-2 focus-visible:outline-2 focus-visible:outline-primary">
                  <span aria-hidden="true" className="flex h-5 w-9 shrink-0 items-center rounded-full bg-n-500 p-0.5 group-aria-checked:bg-primary motion-safe:transition-colors">
                    <span className="size-4 rounded-full bg-white group-aria-checked:translate-x-4 motion-safe:transition-transform" />
                  </span>
                  <span aria-hidden="true" className="w-28 text-left leading-tight @min-[520px]/review-policy:w-32">
                    {required ? "Wait for approval" : "No manual approval"}
                  </span>
                </button>}
                {showReviewers && required && (eligible.length > 0 ? <div
                  className="min-w-0 @min-[290px]/review-policy:col-span-2 @min-[520px]/review-policy:col-span-1">
                  <Dropdown field full searchable searchPlaceholder="Search name, email or role"
                    emptySearchText="No matching people. Try another name, email or role." ariaLabel={`Reviewer for ${label}`}
                    ariaDescribedBy={pendingGate === gate || unavailable || legacyPool ? hintId : undefined}
                    label={unavailable ? "Reviewer unavailable" : reviewer ? labelOf(reviewer)
                      : legacyPool ? "Choose one reviewer"
                        : pendingGate === gate || missingReviewers !== undefined ? "Choose a reviewer" : "Any eligible reviewer"}
                    selected={reviewerId ?? ""} disabled={locked}
                    items={eligible.map((person) => ({ id: person.id, label: labelOf(person), detail: person.email,
                      searchText: [person.name, person.email, person.title, person.role].filter(Boolean).join(" "),
                      onSelect: () => onReviewer(gate, person.id) }))} />
                </div> : <p className="hint @min-[290px]/review-policy:col-span-2 @min-[520px]/review-policy:col-span-1">No eligible reviewer</p>)}
              </div>
              {showReviewers && required && (pendingGate === gate || unavailable || legacyPool || !eligible.length) && <p id={hintId} className="hint mt-1">
                {!eligible.length ? requiredOnly ? "No active workspace members are available." : "Choose an active workspace member first."
                  : legacyPool ? "This stage has multiple saved reviewers. Choose one for future versions."
                    : unavailable ? "Choose an active reviewer for future versions."
                      : "Choose a reviewer to save, or turn the switch off to cancel."}
              </p>}
              {error?.gate === gate && <p className="mt-1 text-sm text-danger-700" role="alert">{error.message}</p>}
            </li>;
          })}
        </ul>
      </section>)}
      </div>)}
    </div>
  </div>;
}
