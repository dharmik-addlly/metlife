import { useState } from "react";
import { CheckIcon, ShieldCheckIcon } from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import { repositoryBaseline, systemSettings } from "../../../data/mockData";
import {
  recordBaselineDetails,
  repositoryProgress,
} from "./repositoryProgress";

const ICON = { strokeWidth: 1.75 };

/**
 * The step between Context and Requirements. Every system is created new, so
 * there is no existing code to baseline: the named people record Not applicable
 * with a reason, and requirements review unlocks.
 */
export default function RepositoryBaseline({ system, onVerify }) {
  const repo = repositoryProgress.use(system.id);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const connected = repo.status === "connected";
  const details = systemSettings.repository;
  const { banner, gate, notes, scope } = repositoryBaseline;
  const ready = Boolean(repo.naReason.trim());
  const set = (patch) => recordBaselineDetails(system.id, patch);

  const facts = [
    { label: "Repository", value: connected ? `${details.organisation}/${details.repository}` : "Not connected" },
    { label: "Merge target", value: `${details.mainBranch} (protected; MetLife merges)` },
    { label: "Development branch", value: details.workingBranch },
    { label: "Connection", value: connected ? `Read access confirmed · ${repo.connectedAt}` : "Not connected yet" },
  ];

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="border-b border-line px-5 py-5 sm:px-6">
          <h2 className="flex flex-wrap items-center gap-2 text-[22px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            {repositoryBaseline.title}
            <span className="tag" data-tone={repo.baselineVerified ? "success" : "warning"}>
              {repo.baselineVerified ? "Not applicable" : "Awaiting record"}
            </span>
          </h2>
        </header>

        <div className="flex flex-col gap-4 px-5 py-5 sm:px-6">
          <div className="banner" data-tone="warning">
            <div className="flex items-start gap-2">
              <ShieldCheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-700" aria-hidden="true" {...ICON} />
              <div>
                <p className="text-[13px] font-semibold text-ink">{banner.title}</p>
                <p className="mt-1 text-[12px] leading-5 text-ink-2">{banner.body}</p>
              </div>
            </div>
          </div>

          <dl className="rounded-ctl border border-line">
            {facts.map((fact, index) => (
              <div
                key={fact.label}
                className={`flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2.5 ${index ? "border-t border-line" : ""}`}
              >
                <dt className="text-[13px] leading-5 text-ink-3">{fact.label}</dt>
                <dd className="min-w-0 truncate text-[13px] leading-5 font-medium text-ink">{fact.value}</dd>
              </div>
            ))}
          </dl>

          <div>
            <label htmlFor="baseline-na" className="label">{scope.naLabel}</label>
            <textarea
              id="baseline-na"
              rows={3}
              className="field mt-1.5"
              value={repo.naReason}
              onChange={(event) => set({ naReason: event.target.value })}
              placeholder={scope.naPlaceholder}
            />
          </div>
        </div>

        <section className="flex flex-col gap-3 border-t border-line bg-n-25 px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[14px] leading-6 font-semibold text-ink">
              <CheckIcon className="h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
              {gate.summary}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{gate.approvingAs}</p>
          </div>
          <button
            type="button"
            className="btn btn--approve shrink-0"
            disabled={!ready}
            title={ready ? undefined : "Add the reason first"}
            onClick={() => setConfirmOpen(true)}
          >
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {scope.naAction}
          </button>
        </section>

        <p className="border-t border-line px-5 py-3 text-[12px] leading-5 text-ink-3 sm:px-6">
          {connected ? notes.connected : notes.pending}
        </p>
      </article>

      {confirmOpen && (
        <Dialog
          title={scope.naConfirmTitle}
          description={scope.naConfirmBody}
          onClose={() => setConfirmOpen(false)}
          footer={
            <>
              <button type="button" className="btn btn--ghost" onClick={() => setConfirmOpen(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => {
                  setConfirmOpen(false);
                  onVerify?.();
                }}
              >
                <CheckIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                Record
              </button>
            </>
          }
        >
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {gate.startsNext.map((line) => (
              <li key={line} className="flex items-start gap-2 text-[13px] leading-5 text-ink-2">
                <CheckIcon className="mt-0.5 h-3.5 w-3.5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                <span>{line}</span>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </div>
  );
}
