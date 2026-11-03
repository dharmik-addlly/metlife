/* eslint-disable react-refresh/only-export-components --
   Candidate handoff is one screen: the store the lifecycle rail reads lives
   here beside the view that writes it. */
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  CheckCircleIcon,
  CheckIcon,
  ExclamationTriangleIcon,
  ShareIcon,
} from "@heroicons/react/24/outline";
import { createSessionStore } from "../../../util/sessionStore";
import { useDevMode } from "../../../hooks/useDevMode";
import {
  candidate,
  candidateHandoff,
  directoryUsers,
  testingRun,
} from "../../../data/mockData";
import { BuildManifest, CandidateCard } from "../CandidateCard";
import { demoProgress } from "../Test/Testing";
import { metlifeProgress } from "../MetLife/metlifeProgress";

const ICON = { strokeWidth: 1.75 };

/**
 * The handoff, per system. `released` stays the name the rest of the app
 * reads, but it only means "handed to MetLife": AIAE deploys nothing.
 */
export const handoverProgress = createSessionStore(() => ({
  commitVerified: false,
  decision: null,
  reason: "",
  signoffs: [],
  prUpdated: false,
  released: false,
}));

export const handoverStagePercent = (systemId) => {
  const state = handoverProgress.read(systemId);
  if (state.decision === "ready") return 100;

  const done = [
    demoProgress.read(systemId).ready,
    state.commitVerified,
  ].filter(Boolean).length;

  return Math.round((done / candidateHandoff.readiness.length) * 100);
};

const nameOf = (personId) =>
  directoryUsers.find((user) => user.id === personId)?.name ?? "Not named";

function Check({ ok, label, action }) {
  return (
    <li className="flex items-start gap-3 rounded-ctl border border-line px-4 py-3">
      {ok ? (
        <CheckCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
      ) : (
        <span aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 rounded-full border border-line-strong" />
      )}
      <span className="min-w-0 flex-1 text-[13px] leading-5 font-medium text-ink">{label}</span>
      {action}
    </li>
  );
}

/**
 * Stage 09 · Candidate handoff. AIAE's initial generation ends here: a
 * versioned candidate and an open, unmerged development → main pull request go
 * to MetLife, which leads SIT, QA and UAT.
 */
export default function Handover({ system, onApproveHandover }) {
  const navigate = useNavigate();
  const devMode = useDevMode();
  const state = handoverProgress.use(system.id);
  const demo = demoProgress.use(system.id);
  const { corrections } = metlifeProgress.use(system.id);
  const [choice, setChoice] = useState(state.decision ?? "ready");
  const [notice, setNotice] = useState("");

  const set = (patch) =>
    handoverProgress.write(system.id, (current) => ({ ...current, ...patch }));

  const checks = {
    demo: demo.ready,
    commit: state.commitVerified,
    trace: true,
    package: demo.ready,
  };
  const allReady = Object.values(checks).every(Boolean);
  const decided = Boolean(state.decision);
  const needsReason = choice !== "ready";

  const sign = (signerId) => {
    const next = state.signoffs.includes(signerId) ? state.signoffs : [...state.signoffs, signerId];

    set({ signoffs: next });
    if (!candidateHandoff.owners.every((owner) => next.includes(owner.id))) return;

    set({
      signoffs: next,
      decision: choice,
      released: choice === "ready",
    });
    if (choice === "ready") onApproveHandover?.();
  };

  if (!demo.ready && !devMode) {
    return (
      <article className="card mx-auto max-w-[760px] px-6 py-8 text-center">
        <ExclamationTriangleIcon className="mx-auto h-6 w-6 text-warning-600" aria-hidden="true" {...ICON} />
        <h2 className="mt-3 text-[18px] leading-6 font-semibold text-ink">Complete the demonstration first</h2>
        <p className="mx-auto mt-1 max-w-[460px] text-[13px] leading-5 text-ink-2">
          The candidate is handed off once the demonstration clears it to package.
        </p>
        <button type="button" className="btn btn--primary mt-4" onClick={() => navigate(`/systems/${system.id}/test/demo`)}>
          Go to Demonstration
        </button>
      </article>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {decided && (
        <section role="status" className="flex flex-wrap items-center gap-3 rounded-card border border-success-200 bg-success-50 px-4 py-3.5">
          <CheckCircleIcon className="h-5 w-5 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
          <p className="min-w-0 flex-1 basis-64 text-[14px] leading-6 font-semibold text-ink">
            {state.decision === "ready"
              ? `Candidate ${candidate.version} handed to MetLife for validation`
              : state.decision === "return"
                ? `Candidate ${candidate.version} returned for correction`
                : `Candidate ${candidate.version} closed`}
            {state.reason ? ` · ${state.reason}` : ""}
          </p>
        </section>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="px-5 py-5 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
            AIAE Handoff · Stage 09
          </p>
          <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            Candidate handoff
          </h2>
          <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
            Verify the candidate, record the decision, and hand MetLife a versioned
            candidate with an open pull request. This is a proof of concept
            handoff, not a production release.
          </p>
        </header>

        <div className="flex flex-col gap-4 border-t border-line px-5 py-5 sm:px-6">
          <section aria-label="Readiness">
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Readiness</h3>
            <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
              {candidateHandoff.readiness.map((item) => (
                <Check
                  key={item.id}
                  ok={checks[item.id]}
                  label={item.label}
                  action={
                    item.id === "commit" && !state.commitVerified ? (
                      <button type="button" className="btn btn--secondary btn--sm shrink-0" onClick={() => set({ commitVerified: true })}>
                        Verify commit {candidate.commit}
                      </button>
                    ) : null
                  }
                />
              ))}
            </ul>
          </section>

          <CandidateCard note="The commit above is the exact development commit being handed over." />
          <BuildManifest />

          <section aria-label="Candidate package">
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Candidate package</h3>
            <ul className="m-0 mt-2 grid list-none grid-cols-1 gap-2 p-0 md:grid-cols-2">
              {candidateHandoff.package.map((item) => (
                <li key={item.id} className="rounded-ctl border border-line px-4 py-3">
                  <span className="block text-[13px] leading-5 font-semibold text-ink">{item.title}</span>
                  <span className="block text-[12px] leading-4 text-ink-3">
                    {item.id === "history"
                      ? corrections.length
                        ? corrections.map((c) => `${c.id}${c.commit ? ` → ${c.version} (${c.commit})` : " in progress"}`).join(" · ")
                        : "None yet. This is the first candidate."
                      : item.id === "limits"
                        ? `${testingRun.limitations.length} limitations recorded`
                        : item.detail}
                  </span>
                </li>
              ))}
            </ul>
          </section>

          <section aria-label="Pull request" className="rounded-ctl border border-line px-5 py-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
                <ShareIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
                Development → main pull request
              </h3>
              <span className="tag" data-tone="info">{candidate.pullRequest.status}</span>
            </div>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              <span className="font-mono">{candidate.pullRequest.reference}</span>{" "}
              {candidate.pullRequest.from} → {candidate.pullRequest.to}
              {state.prUpdated ? " · updated for the corrected candidate" : ""}. AIAE does not merge
              this pull request or write to main. MetLife reviews and merges it.
            </p>
            {state.decision === "return" && !state.prUpdated && (
              <button type="button" className="btn btn--secondary btn--sm mt-3" onClick={() => { set({ prUpdated: true }); setNotice("Pull request updated for the corrected candidate. It is still unmerged."); }}>
                Update pull request
              </button>
            )}
            {notice && <p role="status" className="mt-2 text-[12px] text-success-700">{notice}</p>}
          </section>
        </div>

        {!decided && (
          <section className="border-t border-line bg-n-25 px-5 py-4 sm:px-6">
            <p className="text-[13px] leading-5 font-semibold text-ink">Decision for candidate {candidate.version}</p>

            <div className="mt-2 grid grid-cols-1 gap-2 md:grid-cols-3">
              {candidateHandoff.decisions.map((option) => (
                <label
                  key={option.id}
                  className={`flex cursor-pointer items-start gap-2.5 rounded-ctl border bg-surface px-3.5 py-3 ${choice === option.id ? "border-blue-300" : "border-line"}`}
                >
                  <input type="radio" name="handoff-decision" className="mt-1 shrink-0" checked={choice === option.id} onChange={() => setChoice(option.id)} />
                  <span>
                    <span className="block text-[13px] leading-5 font-semibold text-ink">{option.label}</span>
                    <span className="block text-[12px] leading-4 text-ink-3">{option.hint}</span>
                  </span>
                </label>
              ))}
            </div>

            {needsReason && (
              <div className="mt-3">
                <label htmlFor="handoff-reason" className="label">Reason</label>
                <input id="handoff-reason" className="field mt-1.5" value={state.reason} onChange={(e) => set({ reason: e.target.value })} />
              </div>
            )}

            <ul className="m-0 mt-3 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
              {candidateHandoff.owners.map((owner) => {
                const blocked = (choice === "ready" && !allReady && !devMode) || (needsReason && !state.reason.trim());

                return (
                  <li key={owner.id} className="flex items-center justify-between gap-3 rounded-ctl border border-line bg-surface px-3 py-2.5">
                    <span className="min-w-0">
                      <span className="block text-[13px] leading-5 font-semibold text-ink">{owner.role}</span>
                      <span className="block truncate text-[12px] leading-4 text-ink-3">{nameOf(owner.personId)}</span>
                    </span>
                    {state.signoffs.includes(owner.id) ? (
                      <span className="tag shrink-0" data-tone="success">Recorded</span>
                    ) : (
                      <button type="button" disabled={blocked} onClick={() => sign(owner.id)} className="btn btn--approve btn--sm shrink-0">
                        <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                        Record
                      </button>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        )}

        <footer className="border-t border-line px-5 py-4 sm:px-6">
          <p className="text-[13px] leading-5 font-semibold text-ink">
            AIAE initial generation ends here. MetLife leads SIT, QA and UAT.
          </p>
          <ul className="m-0 mt-1 flex list-none flex-col gap-0.5 p-0">
            {candidateHandoff.boundary.map((line) => (
              <li key={line} className="text-[12px] leading-5 text-ink-3">{line}</li>
            ))}
          </ul>
        </footer>
      </article>
    </div>
  );
}
