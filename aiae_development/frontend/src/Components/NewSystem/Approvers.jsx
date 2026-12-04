import PersonPicker from "../../util/PersonPicker";
import { roleLabel } from "../../features/systems/systemMappers";

const REVIEW_ROLES = [
  ["data_owner", "Reviews source usage and data design."],
  ["technical_owner", "Reviews architecture and implementation."],
  ["qa_lead", "Reviews test cases and application evidence."],
  ["reviewer", "Provides additional project review."],
];

export default function Approvers({ approvers, onApproversChange, owner, people, footer }) {
  const businessOwner = people.find((person) => person.id === owner);

  return (
    <>
      <h2 className="text-[15px] leading-5 font-semibold text-ink">Project approval roles</h2>
      <p className="hint mt-1">
        The project owner is assigned as Business Owner. The person creating the project also has Technical Owner access.
      </p>

      <p className="mt-5 text-[13px] font-semibold text-ink">
        Business Owner · {businessOwner?.name}
      </p>

      <ul className="mt-4 divide-y divide-line border-t border-line">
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
      </ul>
      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">{footer}</div>
    </>
  );
}
