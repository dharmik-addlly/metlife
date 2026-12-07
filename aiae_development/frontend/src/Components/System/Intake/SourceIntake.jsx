import { useState } from "react";
import Drawer from "../../../util/Drawer";
import Dropdown from "../../../util/Dropdown";
import PersonPicker from "../../../util/PersonPicker";
import {
  INTAKE_STATUS,
  PERMISSIONS,
  PROVENANCE,
  REGIONS,
  intakeReasons,
  intakeRecord,
  reasonOf,
  statusOf,
} from "../../../util/intake";

/**
 * The intake guardrails, shared everywhere a file enters the app.
 *
 * `screenFile` runs when a file is picked (see util/intake.js); the drawer
 * below shows what the guardrails decided and the intake details — owner,
 * region, version, date, provenance and permission — exactly as the new
 * system wizard does. A source is usable only when `statusOf` says so.
 */

export function IntakeStatus({ source }) {
  const status = statusOf(source);
  const { label, tone } = INTAKE_STATUS[status];

  return (
    <span className="tag shrink-0" data-tone={tone}>
      {label}
    </span>
  );
}

/** The Intake Record: what is usable, and what is held back and why. */
export function IntakeRecord({ sources, attachments = false }) {
  const { total, usable, byStatus } = intakeRecord(sources);
  const reasons = intakeReasons(sources);
  const held = total - usable;

  const counts = [
    ["Accepted", byStatus.accepted, "bg-success-600"],
    ...(!attachments ? [["Needs permission", byStatus["needs-permission"], "bg-warning-500"]] : []),
    ["Rejected", byStatus.rejected, "bg-danger-600"],
    ["Unreadable", byStatus.unreadable, "bg-danger-600"],
    ...(!attachments ? [["Returned", byStatus.returned, "bg-n-400"]] : []),
  ];

  return (
    <div className="@container mt-4 overflow-hidden rounded-ctl border border-line">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 border-b border-line bg-n-25 px-4 py-2">
        <p className="eyebrow">Intake record</p>
        <p className="text-[11px] leading-4 text-ink-3 tabular-nums">
          {total} {total === 1 ? "source" : "sources"}
          {held > 0 ? ` · ${held} held back` : ""}
        </p>
      </div>

      <dl className={`grid gap-px bg-line ${attachments ? "grid-cols-1 @sm:grid-cols-3" : "grid-cols-2 @sm:grid-cols-5"}`}>
        {counts.map(([label, count, dot], index) => (
          <div
            key={label}
            className={`bg-surface px-3.5 py-3 ${
              !attachments && index === counts.length - 1 ? "col-span-2 @sm:col-span-1" : ""
            }`}
          >
            <dt className="flex items-center gap-1.5 text-[10px] leading-4 font-semibold uppercase tracking-[0.07em] text-ink-3">
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 shrink-0 rounded-full ${dot}`}
              />
              {label}
            </dt>
            <dd className="mt-1 text-[20px] leading-6 font-semibold text-ink tabular-nums">
              {count}
            </dd>
          </div>
        ))}
      </dl>

      <div className="border-t border-line px-4 py-2.5">
        <p className="text-[12px] leading-4 text-ink-3">
          {attachments ? "Only accepted documents will be added to the project" : "No approval happens at intake. AIAE reads accepted sources only"}
          {held > 0
            ? ` — ${held} ${held === 1 ? "source is" : "sources are"} held back.`
            : "."}
        </p>

        {reasons.length > 0 && (
          <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
            {reasons.map((item) => (
              <li
                key={`${item.status}:${item.reason}`}
                className="flex items-start gap-1.5 text-[12px] leading-4 text-ink-2"
              >
                <span className="shrink-0 font-semibold text-ink-3 tabular-nums">
                  {INTAKE_STATUS[item.status].label}
                  {item.count > 1 ? ` ×${item.count}` : ""}
                </span>
                <span>{item.reason}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

/**
 * The "Source details" drawer shown at project creation, reused anywhere a
 * file is added: what the guardrails said, the reason when held back, and the
 * intake fields that decide whether AIAE may read the file.
 */
export function SourceIntakeDrawer({ file, onChange, onClose }) {
  const set = (key) => (e) => onChange(file.id, { [key]: e.target.value });
  const reason = reasonOf(file);

  const select = (id, label, key, options) => {
    const choices = options.map((option) => ({
      id: option.id ?? option,
      label: option.label ?? option,
    }));
    const current = choices.find((option) => option.id === file[key]);

    return (
      <div>
        <label htmlFor={id} className="label">
          {label}
        </label>
        <div className="mt-1.5">
          <Dropdown
            id={id}
            field
            full
            ariaLabel={label}
            selected={file[key]}
            label={current?.label ?? "Choose"}
            items={choices.map((choice) => ({
              ...choice,
              onSelect: () => onChange(file.id, { [key]: choice.id }),
            }))}
          />
        </div>
      </div>
    );
  };

  return (
    <Drawer
      title="Source details"
      description={file.name}
      onClose={onClose}
      header={
        <div className="flex flex-wrap items-center gap-2">
          <IntakeStatus source={file} />
          {reason && <p className="text-[13px] text-ink-2">{reason}</p>}
        </div>
      }
      footer={
        <button type="button" className="btn btn--primary" onClick={onClose}>
          Done
        </button>
      }
    >
      <div className="space-y-5">
        <div>
          <span className="label">Source owner</span>
          <div className="mt-1.5">
            <PersonPicker
              personId={file.ownerId}
              onChange={(id) => onChange(file.id, { ownerId: id })}
              placeholder="Choose the source owner"
              labelledBy="Source owner"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
          {select("source-region", "Region", "region", REGIONS)}
          <div>
            <label htmlFor="source-version" className="label">
              Version
            </label>
            <input
              id="source-version"
              className="field mt-1.5"
              value={file.version}
              onChange={set("version")}
            />
          </div>
        </div>

        <div>
          <label htmlFor="source-date" className="label">
            Document date
          </label>
          <input
            id="source-date"
            type="date"
            className="field mt-1.5"
            value={file.date}
            onChange={set("date")}
          />
        </div>

        {select("source-provenance", "Where it came from", "provenance", PROVENANCE)}
        {select(
          "source-permission",
          "Permission to process",
          "permission",
          PERMISSIONS,
        )}
        <p className="hint">
          A source needs a confirmed permission before AIAE reads it. This is a
          record, not an approval.
        </p>
      </div>
    </Drawer>
  );
}

export function ReturnDrawer({ file, onConfirm, onClose }) {
  const [reason, setReason] = useState(
    file.returnReason || (file.guardrail !== "passed" ? reasonOf(file) : ""),
  );

  return (
    <Drawer
      title="Return to submitter"
      description={file.name}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={!reason.trim()}
            onClick={() => onConfirm(reason.trim())}
          >
            Return file
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-[13px] leading-5 text-ink-2">
          The submitter gets the file back with this reason. The source stays
          held back from context until a corrected file is added.
        </p>
        <div>
          <label htmlFor="return-reason" className="label">
            Reason for the submitter
          </label>
          <textarea
            id="return-reason"
            className="field mt-1.5"
            rows={4}
            autoFocus
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            placeholder="Explain what needs fixing before this can be used."
          />
        </div>
      </div>
    </Drawer>
  );
}
