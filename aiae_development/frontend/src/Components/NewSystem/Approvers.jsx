import { useState } from "react";
import { ArrowPathIcon, InformationCircleIcon } from "@heroicons/react/24/outline";
import { stageApproverNote, systemApproverRoles, systemReviewStages } from "../../data/mockData";
import InfoButton from "../../util/InfoButton";
import PersonPicker from "../../util/PersonPicker";

const ICON = { strokeWidth: 1.75 };

// Retain legacy keys for consumers outside this onboarding section.
export const defaultApprovers = Object.fromEntries(
  [...systemApproverRoles, ...systemReviewStages].map((item) => [item.id, item.personId]),
);

export default function Approvers({ approvers, onApproversChange, footer }) {
  const selected = (stage) => approvers[stage.id] ?? approvers[stage.defaultRoleId] ?? stage.personId;
  const firstPerson = selected(systemReviewStages[0]);
  const [mode, setMode] = useState(() =>
    firstPerson && systemReviewStages.every((stage) => selected(stage) === firstPerson)
      ? "all" : "stage",
  );

  const assignAll = (personId) => {
    onApproversChange({
      ...approvers,
      ...Object.fromEntries(systemReviewStages.map((stage) => [stage.id, personId])),
    });
  };

  const changeMode = (nextMode) => {
    if (nextMode === mode) return;
    if (nextMode === "all") {
      assignAll(selected(systemReviewStages.find((stage) => stage.id === "requirements")));
    }
    setMode(nextMode);
  };

  const reset = () => {
    onApproversChange({ ...approvers, ...defaultApprovers });
    setMode("stage");
  };

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-[15px] leading-5 font-semibold text-ink">Who reviews the work?</h2>
          <p className="mt-1 text-[13px] leading-5 text-ink-2">
            Use a different person for each stage, reuse the same person, or assign one approver to every stage.
          </p>
        </div>
        <button type="button" className="btn btn--secondary btn--sm" onClick={reset}>
          <ArrowPathIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Reset defaults
        </button>
      </div>

      <div className="mt-6 inline-flex max-w-full flex-wrap gap-1 rounded-ctl bg-subtle p-1" role="group" aria-label="Approver assignment mode">
        {[["stage", "Assign by stage"], ["all", "One approver for all"]].map(([value, label]) => (
          <button key={value} type="button" aria-pressed={mode === value}
            onClick={() => changeMode(value)}
            className={`rounded-sm border px-3 py-1.5 text-[13px] leading-5 font-medium transition-colors ${mode === value ? "border-line bg-surface text-ink shadow-xs" : "border-transparent text-ink-2 hover:text-ink"}`}>
            {label}
          </button>
        ))}
      </div>

      {mode === "stage" ? (
        <ol className="mt-6 divide-y divide-line border-t border-line">
          {systemReviewStages.map((stage, index) => (
            <li key={stage.id} className="grid grid-cols-1 items-center gap-3 py-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,38%)] sm:gap-6">
              <div className="flex min-w-0 items-center gap-3">
                <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full border border-line text-[11px] text-ink-3" aria-hidden="true">{index + 1}</span>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="text-[13px] leading-5 font-semibold text-ink">{stage.title}</span>
                    <InfoButton
                      title={stage.title}
                      what={stage.hint}
                      action="Choose the person who should review this stage’s deliverable."
                      next="The selected person can review the deliverable when it is ready."
                    />
                  </div>
                  <p className="hint">{stage.hint}</p>
                </div>
              </div>
              <div className="min-w-0 pl-9 sm:pl-0">
                <PersonPicker personId={selected(stage)} labelledBy={stage.title}
                  onChange={(personId) => onApproversChange({ ...approvers, [stage.id]: personId })} />
              </div>
            </li>
          ))}
        </ol>
      ) : (
        <div className="mt-10 w-full sm:max-w-[52%]">
          <div className="flex items-center justify-between gap-2">
            <span className="label">Approver for all stages</span>
            <InfoButton
              title="Approver for all stages"
              what="One reviewer reused throughout the delivery lifecycle."
              action="Select the person who should review each stage."
              next="Each approval is still recorded separately for its own deliverable."
            />
          </div>
          <div className="mt-1.5">
            <PersonPicker personId={firstPerson} onChange={assignAll} labelledBy="Approver for all stages" />
          </div>
          <p className="hint mt-3">This person handles every required stage review. Each decision is recorded separately.</p>
        </div>
      )}

      <div className="rule mt-8 mb-5" />
      <p className="flex items-start gap-2 text-[13px] leading-5 text-ink-3">
        <InformationCircleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        {stageApproverNote}
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">{footer}</div>
    </>
  );
}