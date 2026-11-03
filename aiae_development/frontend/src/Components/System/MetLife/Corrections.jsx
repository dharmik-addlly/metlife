import { useNavigate } from "react-router-dom";
import { CheckCircleIcon } from "@heroicons/react/24/outline";
import { candidate } from "../../../data/mockData";
import Dropdown from "../../../util/Dropdown";
import {
  CORRECTION_STEPS,
  metlifeProgress,
  updateCorrection,
} from "./metlifeProgress";

const ICON = { strokeWidth: 1.75 };
const COMMITS = ["a3f81c2d", "7be04d19", "c19e6a50", "5d2f8e73"];

const STEP_BLURB = {
  scope: "What the applicable defect needs changed, and nothing else. Environment, integration and access issues stay with MetLife.",
  fix: "The fix is made on a feature branch from development and goes through the same PR and CI checks as the build. AIAE merges into development only.",
  recheck: "AIAE re-runs the impacted cases and the regression set on the development candidate. This is not SIT, QA or UAT.",
  candidate: "The corrected candidate gets a new version and commit, and the existing pull request is updated. It stays unmerged for MetLife.",
  retest: "MetLife reviews the updated pull request and reruns the affected SIT, QA or UAT cases. AIAE records what MetLife reports.",
};

/**
 * Corrections: the loop from a MetLife defect back to a corrected candidate.
 * AIAE only returns here for an applicable POC correction, fixes it on a
 * feature branch, and updates the open pull request. There is no release.
 */
export default function Corrections({ system, viewId }) {
  const navigate = useNavigate();
  const { corrections, defects } = metlifeProgress.use(system.id);
  const correction = corrections.at(-1);
  const stepIndex = CORRECTION_STEPS.findIndex((step) => step.id === viewId);
  const step = CORRECTION_STEPS[stepIndex] ?? CORRECTION_STEPS[0];

  if (!correction) {
    return (
      <article className="card mx-auto max-w-[760px] px-6 py-8 text-center">
        <h2 className="text-[18px] leading-6 font-semibold text-ink">No correction in progress</h2>
        <p className="mx-auto mt-1 max-w-[460px] text-[13px] leading-5 text-ink-2">
          AIAE returns to Build only when MetLife records an applicable POC correction under SIT and QA.
        </p>
        <button type="button" className="btn btn--primary mt-4" onClick={() => navigate(`/systems/${system.id}/metlife/sitqa`)}>
          Open SIT and QA
        </button>
      </article>
    );
  }

  const defect = defects.find((item) => item.id === correction.defectId);
  const done = correction.step >= CORRECTION_STEPS.length;
  const locked = stepIndex > correction.step;
  const set = (patch) => updateCorrection(system.id, correction.id, patch);
  const next = (patch = {}) => set({ ...patch, step: Math.max(correction.step, stepIndex + 1) });
  const go = (id) => navigate(`/systems/${system.id}/corrections/${id}`);
  const newCommit = COMMITS[(Number(correction.id.slice(2)) - 1) % COMMITS.length];
  const newVersion = `${candidate.version}-c${correction.id.slice(2)}`;

  let body;

  if (locked) {
    body = <p className="text-[13px] leading-5 text-ink-3">Finish “{CORRECTION_STEPS[correction.step]?.label}” first.</p>;
  } else if (step.id === "scope") {
    body = (
      <>
        <label htmlFor="corr-scope" className="label">What changes</label>
        <textarea id="corr-scope" rows={3} className="field mt-1.5" value={correction.scope} onChange={(e) => set({ scope: e.target.value })} />
        <button type="button" disabled={!correction.scope.trim()} className="btn btn--primary mt-3" onClick={() => { next(); go("fix"); }}>Confirm scope</button>
      </>
    );
  } else if (step.id === "fix") {
    body = (
      <>
        <p className="text-[13px] leading-5 text-ink-2">Feature branch <span className="font-mono">{correction.branch}</span>, from development.</p>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button type="button" className="btn btn--secondary" disabled={correction.checks} onClick={() => set({ checks: true })}>Run PR and CI checks</button>
          <span className="tag" data-tone={correction.checks ? "success" : undefined}>{correction.checks ? "Checks passed" : "Not run"}</span>
          <button type="button" className="btn btn--primary" disabled={!correction.checks || correction.merged} onClick={() => { next({ merged: true }); go("recheck"); }}>Merge into development</button>
        </div>
      </>
    );
  } else if (step.id === "recheck") {
    body = (
      <>
        <p className="text-[13px] leading-5 text-ink-2">Impacted cases for {defect?.reqId}, then the regression set.</p>
        <button type="button" className="btn btn--primary mt-3" onClick={() => { next({ rechecked: true }); go("candidate"); }}>Run development re-check</button>
      </>
    );
  } else if (step.id === "candidate") {
    body = (
      <>
        <dl className="m-0 grid grid-cols-1 gap-3 sm:grid-cols-3">
          {[["Version", correction.version ?? newVersion], ["Development commit", correction.commit ?? newCommit], ["Pull request", `${candidate.pullRequest.reference} · ${candidate.pullRequest.status}`]].map(([label, value]) => (
            <div key={label}><dt className="eyebrow">{label}</dt><dd className="m-0 mt-0.5 font-mono text-[13px] text-ink">{value}</dd></div>
          ))}
        </dl>
        <button type="button" className="btn btn--primary mt-3" onClick={() => { next({ version: newVersion, commit: newCommit }); go("retest"); }}>Update the pull request</button>
      </>
    );
  } else {
    body = (
      <>
        <label htmlFor="corr-retest" className="label">MetLife retest status</label>
        <div className="mt-1.5 max-w-[280px]">
          <Dropdown
            id="corr-retest"
            field
            full
            ariaLabel="MetLife retest status"
            selected={correction.retest}
            label={correction.retest}
            items={["Not requested", "Requested", "Passed", "Failed"].map((status) => ({
              id: status,
              label: status,
              onSelect: () => set({ retest: status, step: status === "Passed" ? CORRECTION_STEPS.length : correction.step }),
            }))}
          />
        </div>
        {correction.retest === "Failed" && (
          <button type="button" className="btn btn--secondary btn--sm mt-3" onClick={() => { set({ retest: "Not requested", step: 0, checks: false, merged: false, rechecked: false }); go("scope"); }}>Reopen this correction</button>
        )}
      </>
    );
  }

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="px-5 py-5 sm:px-6">
          <p className="text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">Correction {correction.id} · {defect?.id}</p>
          <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">{step.label}</h2>
          <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">{STEP_BLURB[step.id]}</p>
          {defect && (
            <p className="mt-2 text-[12px] leading-5 text-ink-3">
              {defect.caseId} · {defect.reqId} · {defect.severity}. Actual: {defect.actual}
            </p>
          )}
        </header>

        <div className="border-t border-line px-5 py-5 sm:px-6">
          {done && (
            <p role="status" className="mb-4 flex items-center gap-2 text-[14px] leading-6 font-semibold text-success-700">
              <CheckCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              MetLife's retest passed. Correction {correction.id} is closed.
            </p>
          )}
          {body}
        </div>

        <footer className="border-t border-line bg-n-25 px-5 py-3 text-[12px] leading-5 text-ink-3">
          AIAE does not merge to main or release anything. The corrected candidate and updated pull request go back to MetLife.
        </footer>
      </article>
    </div>
  );
}
