import { useId, useState } from "react";
import { ChevronDownIcon } from "@heroicons/react/24/outline";
import PersonPicker from "../../util/PersonPicker";
import { reviewStages } from "../System/reviewPolicyStages";

export function SetupChoice({ name, value, selected, onChange, label, description, disabled }) {
  return <label className={`flex min-w-0 cursor-pointer items-start gap-2.5 rounded-ctl border px-3 py-3 has-[:disabled]:cursor-default ${selected
    ? "border-primary bg-blue-25" : "border-line hover:border-ink-3"}`}>
    <input type="radio" name={name} value={value} checked={selected} disabled={disabled}
      onChange={() => onChange(value)} className="mt-0.5 size-4 shrink-0 accent-primary" />
    <span className="min-w-0">
      <span className="block text-sm font-medium text-ink">{label}</span>
      <span className="type-caption mt-0.5 block">{description}</span>
    </span>
  </label>;
}

export function ReviewerModeChoices({ mode, onChange, disabled }) {
  const id = useId();
  return <fieldset className="grid gap-2 @min-[480px]/approval-options:grid-cols-2">
    <legend className="sr-only">Reviewer assignment</legend>
    <SetupChoice name={id} value="same" selected={mode === "same"} onChange={onChange} disabled={disabled}
      label="Use one reviewer" description="Choose one person for all stages that need approval." />
    <SetupChoice name={id} value="individual" selected={mode === "individual"} onChange={onChange} disabled={disabled}
      label="Assign by stage" description="Choose who reviews each stage." />
  </fieldset>;
}

export function DefaultReviewer({ reviewerId, people, onChange, disabled, children }) {
  return <div className="max-w-[340px]">
    <div className="label mb-1.5">Default reviewer</div>
    <PersonPicker personId={reviewerId} onChange={onChange} people={people} disabled={disabled}
      placeholder="Choose a reviewer" labelledBy="Default reviewer" />
    {children}
  </div>;
}

export function ManualApprovals({ count, byStage, children }) {
  const id = useId();
  const [expanded, setExpanded] = useState(false);
  return <div className="rounded-ctl border border-line">
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2">
      <span className="text-sm font-semibold text-ink">Manual approvals</span>
      <p className="type-caption" aria-live="polite">{count} of {reviewStages.length} stages need approval</p>
      {!byStage && <button type="button" aria-expanded={expanded} aria-controls={id}
        onClick={() => setExpanded((open) => !open)}
        className="btn btn--ghost -mr-2 min-h-9 gap-1 px-2 text-primary-ink">
        Edit approvals <ChevronDownIcon aria-hidden="true" strokeWidth={1.75} className={`size-3.5 ${expanded ? "rotate-180" : ""}`} />
      </button>}
    </div>
    <div id={id} hidden={!byStage && !expanded} className="border-t border-line">
      <p className="type-caption px-4 pt-3">Stages still run without manual approval. Required answers and automated checks still apply.</p>
      {children}
    </div>
  </div>;
}
