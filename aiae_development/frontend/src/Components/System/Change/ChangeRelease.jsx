import { useState } from "react";
import {
  ArrowPathIcon,
  CheckCircleIcon,
  RocketLaunchIcon,
  SignalIcon,
} from "@heroicons/react/24/outline";
import Toast from "../../../util/Toast";
import { DecisionBar, LockedState, ProgressStrip } from "./changeShared";
import {
  approverIds,
  defFor,
  fill,
  latest,
  openChange,
  personName,
  releaseChange,
  requestRelease,
  rollback,
  signedOff,
  useChanges,
} from "../../../util/changeKit";

const ICON = { strokeWidth: 1.75 };

const TONE_CLASS = {
  better: "text-success-700",
  same: "text-ink",
  worse: "text-warning-700",
};

function Row({ label, value }) {
  return (
    <div className="flex flex-col gap-0.5 border-b border-line py-2.5 last:border-0">
      <span className="eyebrow">{label}</span>
      <span className="text-[13px] leading-5 text-ink-2">{value}</span>
    </div>
  );
}

export default function ChangeRelease({ system, onChangeView }) {
  useChanges(system.id);
  const [toast, setToast] = useState(null);

  const change = openChange(system) || latest(system);

  if (!change) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <LockedState
          reason="No change is in progress. Changes start from an AIAE suggestion in monitoring."
          onGo={() => onChangeView?.("overview", "monitor")}
          goLabel="Open monitoring"
        />
      </div>
    );
  }

  const def = defFor(system, change.recId);

  if (!signedOff(change)) {
    return (
      <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
        <ProgressStrip system={system} change={change} />
        <LockedState
          reason="Release opens after the user check is signed off."
          onGo={() => onChangeView?.("user-check")}
          goLabel="Go to user check"
        />
      </div>
    );
  }

  const released = change.status === "released";
  const rolledBack = change.status === "rolled-back";
  const deployOwner = approverIds(system, ["deploymentOwner"])[0];
  const releaseStatus = change.gates?.release?.status;

  const doRelease = () => {
    releaseChange(system, change.id);
    setToast({
      tone: "success",
      title: `Version ${change.workingVersion} released`,
      text: `Version ${change.baseVersion} is kept for roll-back.`,
    });
  };

  const doRollback = () => {
    rollback(system, change.id);
    setToast({
      tone: "info",
      title: `Rolled back to Version ${change.baseVersion}`,
      text: `Version ${change.workingVersion} stopped. Records are kept.`,
    });
  };

  const bannerTone = released ? "success" : rolledBack ? "warning" : "ai";
  const bannerTitle = released
    ? `Version ${change.workingVersion} is running`
    : rolledBack
      ? `Rolled back to Version ${change.baseVersion}`
      : "Ready to release";
  const bannerBody = released
    ? `Approved by ${personName(change.gates.release.approvedBy)}. Version ${change.baseVersion} is kept for roll-back.`
    : rolledBack
      ? `Version ${change.workingVersion} stopped. Records are kept.`
      : `The Deployment Owner approves, then AIAE deploys Version ${change.workingVersion} to the India pilot.`;

  return (
    <div className="mx-auto flex max-w-[1200px] flex-col gap-4">
      <ProgressStrip system={system} change={change} />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex flex-col gap-4">
          <section className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
            <h2 className="card__title">
              Release notes · Version {change.workingVersion}
            </h2>
            <ul className="flex list-none flex-col gap-2 p-0">
              {def.release.notes.map((note) => (
                <li
                  key={note}
                  className="flex items-start gap-2 text-[13px] leading-6 text-ink-2"
                >
                  <CheckCircleIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                  {fill(system, change, note)}
                </li>
              ))}
            </ul>
          </section>

          <section className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
            <h2 className="card__title">
              Version {change.baseVersion} and Version {change.workingVersion},
              side by side
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left">
                <thead>
                  <tr className="border-b border-line">
                    <th className="py-2 pr-3 text-[12px] leading-4 font-medium text-ink-3">
                      On the same sample leads
                    </th>
                    <th className="py-2 pr-3 text-right text-[12px] leading-4 font-medium text-ink-3">
                      Version {change.baseVersion}
                    </th>
                    <th className="py-2 text-right text-[12px] leading-4 font-medium text-ink-3">
                      Version {change.workingVersion}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {def.comparison.map((row) => (
                    <tr
                      key={row.label}
                      className="border-b border-line last:border-0"
                    >
                      <td className="py-2.5 pr-3 text-[13px] leading-5 text-ink-2">
                        {fill(system, change, row.label)}
                      </td>
                      <td className="py-2.5 pr-3 text-right text-[13px] leading-5 text-ink-2 tabular-nums">
                        {fill(system, change, row.v1)}
                      </td>
                      <td
                        className={`py-2.5 text-right text-[13px] leading-5 font-semibold tabular-nums ${
                          TONE_CLASS[row.tone] ?? "text-ink"
                        }`}
                      >
                        {fill(system, change, row.v2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <aside className="card flex flex-col gap-3 px-4 py-4 sm:px-5">
          <h2 className="card__title">Release</h2>

          <div className="flex flex-col">
            <Row label="Where" value={def.release.rollout} />
            <Row
              label="Approves"
              value={`${personName(deployOwner)} · Deployment Owner`}
            />
            <Row
              label="Roll back"
              value={fill(system, change, def.release.rollback)}
            />
          </div>

          <div
            className={`rounded-ctl border px-3.5 py-3 ${
              bannerTone === "success"
                ? "border-success-200 bg-success-50"
                : bannerTone === "warning"
                  ? "border-warning-200 bg-warning-50"
                  : "border-line bg-n-25"
            }`}
          >
            <p className="flex items-start gap-2">
              <CheckCircleIcon
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  bannerTone === "success"
                    ? "text-success-600"
                    : bannerTone === "warning"
                      ? "text-warning-600"
                      : "text-blue-700"
                }`}
                aria-hidden="true"
                {...ICON}
              />
              <span>
                <strong className="block text-[13px] leading-5 font-semibold text-ink">
                  {bannerTitle}
                </strong>
                <span className="block text-[12px] leading-5 text-ink-2">
                  {bannerBody}
                </span>
              </span>
            </p>
          </div>

          <div className="flex flex-col gap-2">
            {released ? (
              <>
                <button
                  type="button"
                  className="btn btn--primary"
                  onClick={() => onChangeView?.("overview", "monitor")}
                >
                  <SignalIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Open monitoring
                </button>
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={doRollback}
                >
                  <ArrowPathIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Roll back to Version {change.baseVersion}
                </button>
              </>
            ) : rolledBack ? (
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => onChangeView?.("overview", "monitor")}
              >
                Open monitoring
              </button>
            ) : releaseStatus === "awaiting" ? (
              <button type="button" className="btn btn--approve" disabled>
                Waiting for {personName(deployOwner)}
              </button>
            ) : (
              <>
                <button
                  type="button"
                  className="btn btn--approve"
                  onClick={doRelease}
                >
                  <RocketLaunchIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Approve and release Version {change.workingVersion}
                </button>
                <button
                  type="button"
                  className="btn btn--ghost"
                  onClick={() => {
                    requestRelease(system, change.id);
                    setToast({
                      tone: "info",
                      title: "Release request recorded",
                      text: `Waiting for ${personName(deployOwner)}.`,
                    });
                  }}
                >
                  Request release approval
                </button>
              </>
            )}
          </div>
        </aside>
      </div>

      <DecisionBar
        icon={releaseStatus === "approved" ? CheckCircleIcon : RocketLaunchIcon}
        status={releaseStatus === "approved" ? "approved" : "ready"}
        title={
          releaseStatus === "approved"
            ? "Release approved"
            : "Waiting for the Deployment Owner"
        }
        sub={`Version ${change.baseVersion} keeps running until release.`}
        actions={
          <button
            type="button"
            className="btn btn--ghost"
            onClick={() => onChangeView?.("overview", "monitor")}
          >
            Keep Version {change.baseVersion} for now
          </button>
        }
      />

      {toast && (
        <Toast
          tone={toast.tone}
          title={toast.title}
          text={toast.text}
          onClose={() => setToast(null)}
        />
      )}
    </div>
  );
}
