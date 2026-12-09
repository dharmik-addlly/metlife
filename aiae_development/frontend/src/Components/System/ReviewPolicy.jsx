import { useId } from "react";
import Dropdown from "../../util/Dropdown";

import { reviewGroups, reviewStages } from "./reviewPolicyStages";

const labelOf = (person) => person.name || person.email;

export default function ReviewPolicy({
  getStage, people, disabled = false, pendingGate, saving = false,
  error, onToggle, onReviewer, onUseReviewer, missingReviewers, requiredOnly = false,
}) {
  const id = useId();
  const required = reviewStages.filter(([gate]) => getStage(gate).required);
  const shortcutPeople = onUseReviewer && !disabled && required.length
    ? people.filter((person) => required.some(([gate]) => getStage(gate).eligible.some(({ id }) => id === person.id)))
    : [];
  return <div className="@container/review-policy min-w-0">
    {!requiredOnly && <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
      <div aria-live="polite" className="text-sm text-ink-2">
        <span className="font-semibold tabular-nums text-ink">{required.length} of {reviewStages.length}</span> require approval
      </div>
      {shortcutPeople.length > 0 && <div className="w-56 min-w-0 max-w-full">
        <Dropdown field full label="Use one reviewer" ariaLabel="Use one reviewer"
          ariaDescribedBy={`${id}-shortcut`} disabled={saving || Boolean(pendingGate)}
          items={shortcutPeople.map((person) => ({ id: person.id, label: labelOf(person),
            onSelect: () => onUseReviewer(person.id) }))} />
        <span id={`${id}-shortcut`} className="sr-only">
          Sets the reviewer for required stages this person is eligible to approve.
        </span>
      </div>}
      {error?.gate === "all" && <p className="w-full text-sm text-danger-700" role="alert">{error.message}</p>}
    </div>}
    {missingReviewers > 0 && <p className="px-4 pt-3 text-sm text-danger-700" role="status">Choose a reviewer for each required stage.</p>}
    <div className="divide-y divide-line px-4">
      {reviewGroups.map(([title, stages], index) => <section key={title} className="py-2.5"
        aria-labelledby={`${id}-group-${index}`}>
        <h4 id={`${id}-group-${index}`} className="mb-1 text-xs font-semibold text-ink-2">{title}</h4>
        <ul className="space-y-1">
          {stages.map(([gate, label]) => {
            const { required, reviewerId, legacyPool, eligible } = getStage(gate);
            const reviewer = eligible.find((person) => person.id === reviewerId);
            const unavailable = Boolean(reviewerId && !reviewer);
            const locked = disabled || saving || Boolean(pendingGate && pendingGate !== gate);
            const hintId = `${id}-reviewer-${gate}-hint`;
            return <li key={gate} className="min-w-0 py-1">
              <div className={`grid min-h-9 items-center gap-x-3 gap-y-1 ${requiredOnly
                ? "grid-cols-1 @min-[520px]/review-policy:grid-cols-[minmax(0,1fr)_minmax(0,220px)]"
                : "grid-cols-[minmax(0,1fr)_auto] @min-[520px]/review-policy:grid-cols-[minmax(0,1fr)_105px_minmax(0,220px)]"}`}>
                <span className="min-w-0 text-sm font-medium text-ink">{label}</span>
                {!requiredOnly && <button type="button" role="switch" aria-label={label} aria-checked={required} disabled={locked}
                  aria-describedby={pendingGate === gate ? hintId : undefined}
                  onClick={() => onToggle(gate, !required)}
                  className="group flex min-h-9 items-center justify-end gap-2 rounded-ctl text-xs text-ink-2 focus-visible:outline-2 focus-visible:outline-primary @min-[520px]/review-policy:justify-start">
                  <span aria-hidden="true" className="order-2 w-12 text-right @min-[520px]/review-policy:text-left">
                    {required ? "Required" : "Optional"}
                  </span>
                  <span aria-hidden="true" className="flex h-5 w-9 items-center rounded-full bg-n-500 p-0.5 group-aria-checked:bg-primary motion-safe:transition-colors">
                    <span className="size-4 rounded-full bg-white group-aria-checked:translate-x-4 motion-safe:transition-transform" />
                  </span>
                </button>}
                {required && (eligible.length > 0 ? <div
                  className={requiredOnly ? "min-w-0" : "col-span-2 min-w-0 @min-[520px]/review-policy:col-span-1"}>
                  <Dropdown field full ariaLabel={`Reviewer for ${label}`}
                    ariaDescribedBy={pendingGate === gate || unavailable || legacyPool ? hintId : undefined}
                    label={unavailable ? "Reviewer unavailable" : reviewer ? labelOf(reviewer)
                      : legacyPool ? "Choose one reviewer"
                        : pendingGate === gate || missingReviewers !== undefined ? "Choose a reviewer" : "Any eligible reviewer"}
                    selected={reviewerId ?? ""} disabled={locked}
                    items={eligible.map((person) => ({ id: person.id, label: labelOf(person),
                      onSelect: () => onReviewer(gate, person.id) }))} />
                </div> : <p className={`hint ${requiredOnly ? "" : "col-span-2 @min-[520px]/review-policy:col-span-1"}`}>No eligible reviewer</p>)}
              </div>
              {required && (pendingGate === gate || unavailable || legacyPool || !eligible.length) && <p id={hintId} className="hint mt-1">
                {!eligible.length ? "Add a project Reviewer under People and approvals first."
                  : legacyPool ? "This stage has multiple saved reviewers. Choose one for future versions."
                    : unavailable ? "Choose an active reviewer for future versions."
                      : "Choose a reviewer to save, or turn the switch off to cancel."}
              </p>}
              {error?.gate === gate && <p className="mt-1 text-sm text-danger-700" role="alert">{error.message}</p>}
            </li>;
          })}
        </ul>
      </section>)}
    </div>
  </div>;
}
