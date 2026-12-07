import PersonPicker from "../../util/PersonPicker";
import { roleLabel } from "../../features/systems/systemMappers";

const REVIEW_ROLES = [
  ["data_owner", "Reviews source usage and data design."],
  ["technical_owner", "Reviews architecture and implementation."],
  ["qa_lead", "Reviews test cases and application evidence."],
  ["reviewer", "Provides additional project review."],
];

export default function Approvers({ approvers, onApproversChange, approvalMode, onApprovalModeChange,
  singleApprover, onSingleApproverChange, owner, people, footer }) {
  const businessOwner = people.find((person) => person.id === owner);
  const single = approvalMode === "single";

  return (
    <>
      <h2 className="text-[15px] leading-5 font-semibold text-ink">Project approval roles</h2>
      <p className="hint mt-1">
        Assign each role separately or choose one person for all four roles.
      </p>

      <div role="group" aria-label="Approver assignment" className="mt-5 inline-flex max-w-full flex-wrap gap-1 rounded-ctl bg-n-100 p-1">
        {[["roles", "Assign by role"], ["single", "One approver for all"]].map(([id, label]) => (
          <button key={id} type="button" aria-pressed={approvalMode === id} onClick={() => onApprovalModeChange(id)}
            className={`min-h-9 rounded-ctl border px-3 py-2 text-[13px] font-medium transition-colors ${approvalMode === id
              ? "border-line bg-surface text-ink shadow-xs"
              : "border-transparent text-ink-2 hover:bg-surface hover:text-ink"}`}>{label}</button>
        ))}
      </div>

      <p className="mt-5 text-[13px] font-semibold text-ink">
        Business Owner · {businessOwner?.name}
      </p>
      <p className="hint mt-1">The project owner remains Business Owner. The person creating the project also has Technical Owner access.</p>

      {single ? <div className="mt-4 grid items-start gap-4 border-t border-line py-5 sm:grid-cols-2">
        <div>
          <h3 className="text-[13px] font-semibold text-ink">Approver for all four roles</h3>
          <p className="hint mt-1 max-w-[440px]">Assigns Data Owner, Technical Owner, QA Lead, and Reviewer to one person. Each required stage review is still recorded separately.</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="min-w-0 flex-1"><PersonPicker people={people} personId={singleApprover}
            labelledBy="Approver for all four roles" placeholder="Choose an approver" onChange={onSingleApproverChange} /></div>
          {singleApprover && <button type="button" className="btn btn--secondary btn--sm" onClick={() => onSingleApproverChange("")}>Clear</button>}
        </div>
      </div> : <ul className="mt-4 divide-y divide-line border-t border-line">
        {REVIEW_ROLES.map(([role, description]) => (
          <li key={role} className="grid items-center gap-2 py-4 sm:grid-cols-2">
            <div>
              <p className="text-[13px] font-semibold text-ink">{roleLabel(role)}</p>
              <p className="hint">{description}</p>
            </div>
            <div className="flex items-center gap-2">
              <div className="min-w-0 flex-1">
                <PersonPicker
                  people={people}
                  personId={approvers[role]}
                  labelledBy={roleLabel(role)}
                  placeholder="Choose a member"
                  onChange={(personId) => onApproversChange({ ...approvers, [role]: personId })}
                />
              </div>
              {approvers[role] && (
                <button type="button" className="btn btn--secondary btn--sm" onClick={() => onApproversChange({ ...approvers, [role]: "" })}>
                  Clear
                </button>
              )}
            </div>
          </li>
        ))}
      </ul>}
      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">{footer}</div>
    </>
  );
}
