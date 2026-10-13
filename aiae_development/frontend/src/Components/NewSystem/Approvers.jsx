import { ArrowPathIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
import { approverNote, systemApproverRoles } from "../../data/mockData";
import PersonPicker from "../../util/PersonPicker";

const ICON = { strokeWidth: 1.75 };

export const defaultApprovers = Object.fromEntries(
  systemApproverRoles.map((r) => [r.id, r.personId]),
);

function ApproverField({ role, personId, onChange }) {
  return (
    <div>
      <span className="label">{role.role}</span>
      <div className="mt-1.5">
        <PersonPicker
          personId={personId}
          onChange={onChange}
          labelledBy={role.role}
        />
      </div>
      <p className="hint mt-1.5">{role.hint}</p>
    </div>
  );
}

export default function Approvers({ approvers, onApproversChange, footer }) {
  const set = (roleId, personId) =>
    onApproversChange({ ...approvers, [roleId]: personId });

  const main = systemApproverRoles.filter((r) => !r.advanced);
  const advanced = systemApproverRoles.filter((r) => r.advanced);

  const field = (role) => (
    <ApproverField
      key={role.id}
      role={role}
      personId={approvers[role.id]}
      onChange={(id) => set(role.id, id)}
    />
  );

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-[15px] leading-5 font-semibold text-ink">
            Approvers
          </h2>
          <p className="mt-1 max-w-[560px] text-[13px] leading-5 text-ink-2">
            Workspace defaults are already selected. Change only the people who
            are different for this system.
          </p>
        </div>

        <button
          type="button"
          className="btn btn--secondary btn--sm"
          onClick={() => onApproversChange(defaultApprovers)}
        >
          <ArrowPathIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Reset defaults
        </button>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-x-6 gap-y-5 lg:grid-cols-2">
        {main.map(field)}
      </div>

      <div className="rule my-6" />

      <div className="flex items-center gap-2">
        <h3 className="text-[13px] font-semibold text-ink">Advanced roles</h3>
        <span className="grid h-5 min-w-5 place-items-center rounded-full bg-n-200 px-1.5 text-[11px] leading-none font-bold text-ink-2">
          {advanced.length}
        </span>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-x-6 gap-y-5 lg:grid-cols-2">
        {advanced.map(field)}
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-start gap-2 text-[13px] leading-5 text-ink-3">
          <ShieldCheckIcon
            className="mt-0.5 h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          {approverNote}
        </p>

        {footer}
      </div>
    </>
  );
}
