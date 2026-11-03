import { useState } from "react";
import {
  CheckCircleIcon,
  CheckIcon,
  LinkIcon,
  ShieldCheckIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import { repositoryBaseline, systemSettings } from "../../../data/mockData";
import {
  chooseBaselineScope,
  connectRepository,
  recordBaselineDetails,
  repositoryProgress,
} from "./repositoryProgress";

const ICON = { strokeWidth: 1.75 };

/**
 * The step between Context and Requirements. Requirements are drafted from the
 * repository, so the named people verify its baseline first — and a system
 * that chose "Connect later" has to connect before they can.
 */
export default function RepositoryBaseline({ system, onVerify, onConnected }) {
  const repo = repositoryProgress.use(system.id);
  const [confirmOpen, setConfirmOpen] = useState(false);

  const connected = repo.status === "connected";
  const details = systemSettings.repository;
  const { banner, connectBanner, gate, checks, notes, scope } = repositoryBaseline;
  const notApplicable = repo.scope === "new";
  const existing = repo.scope === "existing";
  const set = (patch) => recordBaselineDetails(system.id, patch);

  const rows = checks.map((check) => {
    const ok = check.needsConnection ? connected : true;

    return {
      ...check,
      ok,
      note: ok
        ? check.needsConnection
          ? `Read access confirmed · ${details.organisation}/${details.repository}`
          : check.detail
        : check.pending,
    };
  });
  const ready = notApplicable
    ? Boolean(repo.naReason.trim())
    : rows.every((row) => row.ok) && Boolean(repo.commit.trim()) && Boolean(repo.branch.trim());
  const met = notApplicable ? (ready ? 1 : 0) : rows.filter((row) => row.ok).length;
  const total = notApplicable ? 1 : rows.length;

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
            <span className="tag" data-tone={connected ? "info" : "warning"}>
              {notApplicable ? "Not applicable" : existing && !connected ? "Not connected" : "Awaiting verification"}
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

          <fieldset className="m-0 rounded-ctl border border-line p-4">
            <legend className="px-1 text-[13px] font-semibold text-ink">{scope.title}</legend>
            <div className="mt-1 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {scope.options.map((option) => (
                <label
                  key={option.id}
                  className={`flex cursor-pointer items-start gap-2.5 rounded-ctl border px-3.5 py-3 ${
                    repo.scope === option.id ? "border-blue-300 bg-blue-25" : "border-line hover:bg-n-25"
                  }`}
                >
                  <input
                    type="radio"
                    name="baseline-scope"
                    className="mt-1 shrink-0"
                    checked={repo.scope === option.id}
                    onChange={() => chooseBaselineScope(system.id, option.id)}
                  />
                  <span>
                    <span className="block text-[13px] leading-5 font-semibold text-ink">{option.label}</span>
                    <span className="block text-[12px] leading-4 text-ink-3">{option.hint}</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          {notApplicable && (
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
          )}

          {existing && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="baseline-branch" className="label">{scope.branchLabel}</label>
                <input
                  id="baseline-branch"
                  className="field mt-1.5"
                  value={repo.branch}
                  onChange={(event) => set({ branch: event.target.value })}
                />
              </div>
              <div>
                <label htmlFor="baseline-commit" className="label">{scope.commitLabel}</label>
                <input
                  id="baseline-commit"
                  className="field mt-1.5 font-mono"
                  value={repo.commit}
                  onChange={(event) => set({ commit: event.target.value })}
                  placeholder="For example 9f3c2ab"
                />
                <p className="hint mt-1.5">{scope.commitHint}</p>
              </div>
            </div>
          )}

          {existing && !connected && (
            <div className="banner" data-tone="info">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[13px] font-semibold text-ink">{connectBanner.title}</p>
                  <p className="mt-1 text-[12px] leading-5 text-ink-2">{connectBanner.body}</p>
                </div>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm shrink-0"
                  onClick={() => {
                    connectRepository(system.id);
                    onConnected?.();
                  }}
                >
                  <LinkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  {connectBanner.action}
                </button>
              </div>
            </div>
          )}

          {existing && (
          <ul className="m-0 flex list-none flex-col gap-2 p-0">
            {rows.map((row) => (
              <li key={row.id} className="flex items-start gap-3 rounded-ctl border border-line px-4 py-3">
                {row.ok ? (
                  <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
                ) : (
                  <span aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 rounded-full border border-line-strong" />
                )}
                <span className="min-w-0">
                  <span className="block text-[13px] leading-5 font-medium text-ink">{row.label}</span>
                  <span className="block text-[12px] leading-4 text-ink-3">{row.note}</span>
                </span>
              </li>
            ))}
          </ul>
          )}
        </div>

        <section className="flex flex-col gap-3 border-t border-line bg-n-25 px-5 py-4 sm:px-6 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              {met}/{total} · {gate.summary}
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{gate.approvingAs}</p>
          </div>
          <button
            type="button"
            className="btn btn--approve shrink-0"
            disabled={!repo.scope || !ready}
            title={!repo.scope ? "Choose whether existing code is in scope" : ready ? undefined : notApplicable ? "Add the reason first" : "Connect the repository and record the commit first"}
            onClick={() => setConfirmOpen(true)}
          >
            <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            {notApplicable ? scope.naAction : gate.action}
          </button>
        </section>

        <p className="border-t border-line px-5 py-3 text-[12px] leading-5 text-ink-3 sm:px-6">
          {connected ? notes.connected : notes.pending}
        </p>
      </article>

      {confirmOpen && (
        <Dialog
          title={notApplicable ? scope.naConfirmTitle : gate.confirmTitle}
          description={notApplicable ? scope.naConfirmBody : gate.confirmBody}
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
                {notApplicable ? "Record" : "Verify"}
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
