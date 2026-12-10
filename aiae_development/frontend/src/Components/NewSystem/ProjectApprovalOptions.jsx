import { useId } from "react";
import PersonPicker from "../../util/PersonPicker";
import { reviewStages } from "../System/reviewPolicyStages";

export function SetupChoice({ name, value, selected, onChange, label, description, disabled }) {
  return <label className={`flex min-w-0 cursor-pointer items-start gap-2.5 rounded-ctl border px-3 py-3 has-[:disabled]:cursor-default ${selected
    ? "border-primary bg-blue-25" : "border-line hover:border-ink-3"}`}>
    <input type="radio" name={name} value={value} checked={selected} disabled={disabled}
      onChange={() => onChange(value)} className="mt-0.5 size-4 shrink-0 accent-primary" />
    <span className="min-w-0">
      <span className="block text-ui font-medium text-ink">{label}</span>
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
    <PersonPicker personId={reviewerId} onChange={onChange} people={people} disabled={disabled} showRole
      placeholder="Choose a reviewer" labelledBy="Default reviewer" />
    {children}
  </div>;
}

export function RequiredApprovals({ children }) {
  return <section className="rounded-ctl border border-line">
    <div className="border-b border-line px-4 py-2.5">
      <h3 className="text-ui font-semibold text-ink">Required approvals</h3>
      <p className="type-caption mt-1">All {reviewStages.length} stages wait for reviewer approval before continuing.</p>
    </div>
    <div className="px-4">{children}</div>
  </section>;
}
