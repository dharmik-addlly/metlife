import { useState } from "react";
import { PencilSquareIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
import Dialog from "../../util/Dialog";
import EmptyState from "../../util/EmptyState";
import { FormField, SettingsPanel } from "./SettingsPanel";

const ICON = { strokeWidth: 1.75 };

function DetailRow({ label, children }) {
  return (
    <div className="flex gap-4 py-1.5">
      <dt className="w-[124px] shrink-0 text-[13px] leading-5 text-ink-3">
        {label}
      </dt>
      <dd className="min-w-0 flex-1 text-[13px] leading-5 text-ink-2">
        {children}
      </dd>
    </div>
  );
}

function NothingYet({ children }) {
  return (
    <p className="px-5 py-6 text-center text-[13px] leading-5 text-ink-3">
      {children}
    </p>
  );
}

export default function AboutRegion({
  details,
  onDetailsChange,
  residency,
  dates,
  excluded,
}) {
  const [editing, setEditing] = useState(false);

  if (!details) {
    return (
      <EmptyState
        icon={ShieldCheckIcon}
        title="No region details"
        description="Once this workspace is set up, its region, phase and key dates are listed here so you can see what is fixed and what can still change."
      />
    );
  }

  return (
    <>
      <div className="grid gap-5 xl:grid-cols-2">
        <SettingsPanel
          title={details.instanceName}
          description={details.lockNote}
          actions={
            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => setEditing(true)}
            >
              <PencilSquareIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Edit details
            </button>
          }
          footer={details.summary}
        >
          <dl className="px-5 py-4">
            <DetailRow label="Region">{details.region}</DetailRow>

            <DetailRow label="Phase">
              <span className="font-medium text-ink">{details.phase}</span>
              {details.phaseNote && (
                <span className="text-ink-3"> · {details.phaseNote}</span>
              )}
            </DetailRow>

            <DetailRow label="Department">{details.department}</DetailRow>
            <DetailRow label="Time zone">{details.timeZone}</DetailRow>
            <DetailRow label="Channels">
              {(details.channels ?? []).join(" · ") || "—"}
            </DetailRow>
          </dl>
        </SettingsPanel>

        {residency && (
          <SettingsPanel title="Data stays in the region">
            <div className="px-5 py-4">
              <p className="text-[13px] leading-5 text-ink-2">
                {residency.blurb}
              </p>

              {(residency.references ?? []).length > 0 && (
                <ul className="mt-4 space-y-3">
                  {residency.references.map((ref) => (
                    <li key={ref.id} className="flex gap-2.5">
                      <ShieldCheckIcon
                        className="mt-0.5 h-4 w-4 shrink-0 text-ink-3"
                        aria-hidden="true"
                        {...ICON}
                      />
                      <span className="min-w-0">
                        <span className="block text-[13px] leading-5 text-ink">
                          {ref.title}
                        </span>
                        {ref.note && (
                          <span className="block text-xs leading-4 text-blue-600">
                            {ref.note}
                          </span>
                        )}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </SettingsPanel>
        )}

        <SettingsPanel title="Key dates">
          {(dates ?? []).length === 0 ? (
            <NothingYet>No dates are set for this region yet.</NothingYet>
          ) : (
            <dl className="px-5 py-4">
              {dates.map((date) => (
                <DetailRow key={date.id} label={date.label}>
                  {date.value}
                </DetailRow>
              ))}
            </dl>
          )}
        </SettingsPanel>

        <SettingsPanel title="Out of scope for this phase">
          {(excluded ?? []).length === 0 ? (
            <NothingYet>
              Everything in the brief is in scope for this phase.
            </NothingYet>
          ) : (
            <ul className="space-y-2 px-5 py-4">
              {excluded.map((item) => (
                <li
                  key={item}
                  className="flex gap-2.5 text-[13px] leading-5 text-ink-2"
                >
                  <span
                    aria-hidden="true"
                    className="mt-2 h-1 w-1 shrink-0 rounded-full bg-n-400"
                  />
                  <span className="min-w-0">{item}</span>
                </li>
              ))}
            </ul>
          )}
        </SettingsPanel>
      </div>

      {editing && (
        <DetailsDialog
          details={details}
          onClose={() => setEditing(false)}
          onSave={(patch) => {
            onDetailsChange({ ...details, ...patch });
            setEditing(false);
          }}
        />
      )}
    </>
  );
}

function DetailsDialog({ details, onClose, onSave }) {
  const [form, setForm] = useState({
    department: details.department ?? "",
    timeZone: details.timeZone ?? "",
    channels: (details.channels ?? []).join(", "),
    phase: details.phase ?? "",
  });

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }));

  const channels = form.channels
    .split(",")
    .map((c) => c.trim())
    .filter(Boolean);

  const invalid =
    !form.department.trim() || !form.timeZone.trim() || channels.length === 0;

  return (
    <Dialog
      title="Edit workspace details"
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={invalid}
            onClick={() => onSave({ ...form, channels })}
          >
            Save changes
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <FormField
          id="details-region"
          label="Region"
          hint="The region cannot be changed after the workspace is created."
        >
          <input
            id="details-region"
            className="field"
            value={details.region ?? ""}
            disabled
          />
        </FormField>

        <FormField id="details-department" label="Department">
          <input
            id="details-department"
            className="field"
            value={form.department}
            onChange={(e) => set("department", e.target.value)}
            autoFocus
          />
        </FormField>

        <FormField id="details-phase" label="Phase">
          <input
            id="details-phase"
            className="field"
            value={form.phase}
            onChange={(e) => set("phase", e.target.value)}
          />
        </FormField>

        <FormField id="details-timezone" label="Time zone">
          <input
            id="details-timezone"
            className="field"
            value={form.timeZone}
            onChange={(e) => set("timeZone", e.target.value)}
          />
        </FormField>

        <FormField
          id="details-channels"
          label="Channels"
          hint="Separate each channel with a comma."
        >
          <input
            id="details-channels"
            className="field"
            value={form.channels}
            onChange={(e) => set("channels", e.target.value)}
          />
        </FormField>
      </div>
    </Dialog>
  );
}
