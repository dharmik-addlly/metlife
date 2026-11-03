import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { CheckCircleIcon, ChevronDownIcon, LockClosedIcon } from "@heroicons/react/24/outline";
import {
  candidate,
  metlifeValidation,
  requirements,
  userTesting,
} from "../../../data/mockData";
import { enablerStore, statusOf } from "../enablerProgress";
import Dropdown from "../../../util/Dropdown";
import {
  addDefect,
  metlifeProgress,
  recordOf,
  setRecord,
  startCorrection,
} from "./metlifeProgress";

const ICON = { strokeWidth: 1.75 };

const META = {
  registration: { stage: "M1", title: "Registration and approvals", blurb: "EAI, DPC, PEGA AI Lifecycle, RUAI, PRA, SAD and AI ARB (checklist actions 01–07)." },
  onboard: { stage: "M2", title: "Onboard and provision", blurb: "MetIQ and CAF onboarding (checklist actions 08–31)." },
  pr: { stage: "M3", title: "Main-branch PR and security", blurb: "MetLife's decision on the pull request, plus security, containers and CI/CD (checklist actions 32–41)." },
  sitqa: { stage: "M4", title: "SIT and QA", blurb: "Results and defects from MetLife's SIT and QA, and network and SSO work (checklist actions 42–52)." },
  uat: { stage: "M5", title: "UAT and final acceptance", blurb: "UAT results and retests, and the Action 56 sign-off (checklist actions 53–56)." },
};

const STATUS_TONE = { "Not started": "warning", "In progress": "info", Done: "success" };

/** One checklist item MetLife works on. AIAE only records what is reported. */
function RecordRow({ systemId, item, record }) {
  const [open, setOpen] = useState(false);
  const set = (key) => (e) => setRecord(systemId, item.id, { [key]: e.target.value });

  return (
    <li className="overflow-hidden rounded-ctl border border-line">
      <button type="button" aria-expanded={open} onClick={() => setOpen(!open)} className="flex w-full items-start gap-3 px-4 py-3 text-left hover:bg-n-25">
        <span className="mt-0.5 rounded-xs border border-line bg-n-50 px-1.5 py-0.5 font-mono text-[11px] text-ink-2">{item.action}</span>
        <span className="min-w-0 flex-1">
          <span className="block text-[13px] leading-5 font-semibold text-ink">{item.title}</span>
          <span className="block text-[12px] leading-4 text-ink-3">{item.detail}</span>
          <span className="mt-1.5 flex flex-wrap items-center gap-2 text-[12px] text-ink-3">
            <span className="tag" data-tone={STATUS_TONE[record.status]}>{record.status}</span>
            {record.ticket && <span>Ticket {record.ticket}</span>}
            <span>{record.owner ? `Owner ${record.owner}` : "No MetLife owner recorded"}</span>
          </span>
        </span>
        <ChevronDownIcon className={`mt-1 h-4 w-4 shrink-0 text-ink-3 transition-transform ${open ? "rotate-180" : ""}`} {...ICON} />
      </button>

      {open && (
        <div className="grid grid-cols-1 gap-3 border-t border-line px-4 py-4 sm:grid-cols-2">
          <div>
            <label htmlFor={`${item.id}-status`} className="label">Status reported by MetLife</label>
            <Dropdown
              id={`${item.id}-status`}
              field
              full
              ariaLabel="Status reported by MetLife"
              selected={record.status}
              label={record.status}
              items={metlifeValidation.statuses.map((status) => ({
                id: status,
                label: status,
                onSelect: () => setRecord(systemId, item.id, { status }),
              }))}
            />
          </div>
          <div>
            <label htmlFor={`${item.id}-ticket`} className="label">MetLife ticket or reference</label>
            <input id={`${item.id}-ticket`} className="field mt-1.5" value={record.ticket} onChange={set("ticket")} />
          </div>
          <div>
            <label htmlFor={`${item.id}-owner`} className="label">Named MetLife owner</label>
            <input id={`${item.id}-owner`} className="field mt-1.5" value={record.owner} onChange={set("owner")} />
          </div>
          <div>
            <label htmlFor={`${item.id}-evidence`} className="label">Where the evidence is</label>
            <input id={`${item.id}-evidence`} className="field mt-1.5" value={record.evidence} onChange={set("evidence")} placeholder="A link or reference in MetLife's systems" />
          </div>
        </div>
      )}
    </li>
  );
}

function Rows({ systemId, items, state }) {
  return (
    <ul className="m-0 flex list-none flex-col gap-2 p-0">
      {items.map((item) => (
        <RecordRow key={item.id} systemId={systemId} item={item} record={recordOf(state, item.id)} />
      ))}
    </ul>
  );
}

/** M1: actions 01–05 are the Enabler readiness rows; 06 and 07 are recorded here. */
function Registration({ system, state }) {
  const navigate = useNavigate();
  const { records } = enablerStore.use(system.id);
  const mirrored = records.filter((record) => record.source === "intake" && record.action);

  return (
    <div className="flex flex-col gap-3">
      <section aria-label="Registration actions 01 to 05">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">Actions 01–05 · tracked in Enabler readiness</h3>
        <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
          {mirrored.map((record) => (
            <li key={record.id} className="flex flex-wrap items-center justify-between gap-2 rounded-ctl border border-line px-4 py-3">
              <span className="min-w-0">
                <span className="block text-[13px] leading-5 font-semibold text-ink">
                  <span className="mr-2 font-mono text-[11px] text-ink-3">{record.action}</span>{record.title}
                </span>
                <span className="block text-[12px] leading-4 text-ink-3">{record.owner ? `Owner ${record.owner}` : "No MetLife owner recorded"}</span>
              </span>
              <span className="tag" data-tone={statusOf(record) === "verified" ? "success" : "warning"}>{statusOf(record) === "verified" ? "Verified" : "Open"}</span>
            </li>
          ))}
        </ul>
        <button type="button" className="btn btn--secondary btn--sm mt-2" onClick={() => navigate(`/systems/${system.id}/enablers`)}>Update in Enabler readiness</button>
      </section>

      <section aria-label="Actions 06 and 07">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">Actions 06–07</h3>
        <div className="mt-2"><Rows systemId={system.id} items={metlifeValidation.m1} state={state} /></div>
      </section>
    </div>
  );
}

/** M3: MetLife's decision on the unmerged pull request. */
function PullRequest({ system, state }) {
  const { pr } = state;
  const set = (patch) => metlifeProgress.write(system.id, (current) => ({ ...current, pr: { ...current.pr, ...patch } }));

  return (
    <section className="rounded-ctl border border-line px-5 py-4" aria-label="Pull request decision">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">Development → main pull request</h3>
        <span className="tag" data-tone={pr.decision === "Merged" ? "success" : pr.decision === "Declined" ? "danger" : "info"}>{pr.decision ?? candidate.pullRequest.status}</span>
      </div>
      <p className="mt-1 text-[13px] leading-5 text-ink-2">
        <span className="font-mono">{candidate.pullRequest.reference}</span> was opened by AIAE and is unmerged. MetLife merges or declines it; AIAE records the decision.
      </p>
      <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-[180px_minmax(0,1fr)]">
        <div>
          <label htmlFor="pr-decision" className="label">MetLife decision</label>
          <Dropdown
            id="pr-decision"
            field
            full
            ariaLabel="MetLife decision"
            selected={pr.decision ?? ""}
            label={pr.decision ?? "Not decided"}
            items={[
              { id: "", label: "Not decided" },
              { id: "Merged", label: "Merged" },
              { id: "Declined", label: "Declined" },
            ].map((choice) => ({
              ...choice,
              onSelect: () => set({ decision: choice.id || null }),
            }))}
          />
        </div>
        <div>
          <label htmlFor="pr-reason" className="label">Reference or reason</label>
          <input id="pr-reason" className="field mt-1.5" value={pr.reason} onChange={(e) => set({ reason: e.target.value })} />
        </div>
      </div>
      {pr.decision === "Declined" && (
        <p className="mt-2 text-[12px] leading-5 text-ink-3">A declined pull request is only sent back to AIAE as an applicable POC correction, recorded under SIT and QA.</p>
      )}
    </section>
  );
}

/** M4: defects MetLife found, and whether AIAE has to correct them. */
function Defects({ system, state }) {
  const [draft, setDraft] = useState({
    caseId: "", reqId: requirements[0].code, commit: candidate.commit, env: candidate.environment,
    expected: "", actual: "", evidence: "", severity: "Medium", owner: "", classification: "applicable",
  });
  const set = (key) => (e) => setDraft({ ...draft, [key]: e.target.value });
  const input = (key, label, props = {}) => (
    <div className="min-w-0">
      <label htmlFor={`df-${key}`} className="label">{label}</label>
      <input id={`df-${key}`} className="field mt-1.5" value={draft[key]} onChange={set(key)} {...props} />
    </div>
  );

  const submit = (event) => {
    event.preventDefault();
    if (!draft.caseId.trim() || !draft.actual.trim()) return;
    addDefect(system.id, draft);
    setDraft({ ...draft, caseId: "", expected: "", actual: "", evidence: "" });
  };

  const classLabel = (id) => metlifeValidation.classifications.find((item) => item.id === id)?.label;

  return (
    <section aria-label="Defect register">
      <h3 className="text-[14px] leading-5 font-semibold text-ink">Defect register</h3>
      <p className="mt-0.5 text-[12px] leading-5 text-ink-3">Recorded in AIAE as MetLife reports them. Only an applicable POC correction returns to AIAE.</p>

      <form onSubmit={submit} className="mt-3 grid grid-cols-1 gap-3 rounded-ctl border border-line p-4 sm:grid-cols-2 lg:grid-cols-3">
        {input("caseId", "Case ID")}
        <div>
          <label htmlFor="df-reqId" className="label">Requirement</label>
          <Dropdown
            id="df-reqId"
            field
            full
            ariaLabel="Requirement"
            selected={draft.reqId}
            label={draft.reqId}
            items={requirements.map((req) => ({
              id: req.code,
              label: req.code,
              onSelect: () => setDraft({ ...draft, reqId: req.code }),
            }))}
          />
        </div>
        {input("commit", "Candidate commit")}
        {input("env", "Environment")}
        {input("expected", "Expected")}
        {input("actual", "Actual")}
        {input("evidence", "Evidence reference")}
        <div>
          <label htmlFor="df-severity" className="label">Severity</label>
          <Dropdown
            id="df-severity"
            field
            full
            ariaLabel="Severity"
            selected={draft.severity}
            label={draft.severity}
            items={metlifeValidation.severities.map((item) => ({
              id: item,
              label: item,
              onSelect: () => setDraft({ ...draft, severity: item }),
            }))}
          />
        </div>
        {input("owner", "Named MetLife owner")}
        <div className="sm:col-span-2 lg:col-span-3">
          <label htmlFor="df-class" className="label">Classification</label>
          <Dropdown
            id="df-class"
            field
            full
            ariaLabel="Classification"
            selected={draft.classification}
            label={classLabel(draft.classification)}
            items={metlifeValidation.classifications.map((item) => ({
              id: item.id,
              label: item.label,
              onSelect: () => setDraft({ ...draft, classification: item.id }),
            }))}
          />
        </div>
        <div className="sm:col-span-2 lg:col-span-3">
          <button type="submit" className="btn btn--secondary">Record defect</button>
        </div>
      </form>

      <ul className="m-0 mt-3 flex list-none flex-col gap-2 p-0">
        {state.defects.map((defect) => (
          <li key={defect.id} className="flex flex-wrap items-start justify-between gap-3 rounded-ctl border border-line px-4 py-3">
            <span className="min-w-0 flex-1 basis-64">
              <span className="block text-[13px] leading-5 font-medium text-ink">
                <span className="mr-1.5 font-mono text-[11px] text-ink-3">{defect.id}</span>{defect.caseId} · {defect.reqId} · {defect.severity}
              </span>
              <span className="block text-[12px] leading-5 text-ink-2">Expected: {defect.expected || "—"} · Actual: {defect.actual}</span>
              <span className="block text-[12px] leading-4 text-ink-3">Commit {defect.commit} · {defect.env}{defect.owner ? ` · Owner ${defect.owner}` : ""}</span>
            </span>
            <span className="flex shrink-0 items-center gap-2">
              <span className="tag" data-tone={defect.classification === "applicable" ? "ai" : undefined}>{classLabel(defect.classification)}</span>
              {defect.classification === "applicable" && (defect.correctionId ? (
                <span className="tag" data-tone="info">Correction {defect.correctionId}</span>
              ) : (
                <button type="button" className="btn btn--secondary btn--sm" onClick={() => startCorrection(system.id, defect.id)}>Start correction</button>
              ))}
            </span>
          </li>
        ))}
        {!state.defects.length && <li className="rounded-ctl border border-dashed border-line px-4 py-4 text-center text-[13px] text-ink-3">No defects recorded yet.</li>}
      </ul>
    </section>
  );
}

/** M5: UAT results, retests and the Action 56 sign-off. */
function Uat({ system, state }) {
  const { uat } = state;
  const { acceptance } = metlifeValidation;
  const set = (patch) => metlifeProgress.write(system.id, (current) => ({ ...current, uat: { ...current.uat, ...patch } }));
  const cases = userTesting.scenarios;
  const resultOf = (id) => uat.results[id] ?? "Not run";
  const allPassed = cases.every((item) => resultOf(item.id) === "Passed");
  const canSign = allPassed || uat.limitations.trim().length > 0;

  return (
    <div className="flex flex-col gap-4">
      <section aria-label="UAT results">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">UAT cases and results</h3>
        <p className="mt-0.5 text-[12px] leading-5 text-ink-3">MetLife's business testers run these on the exact candidate. AIAE records the result.</p>
        <ul className="m-0 mt-2 flex list-none flex-col gap-2 p-0">
          {cases.map((item) => (
            <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 rounded-ctl border border-line px-4 py-3">
              <span className="min-w-0 flex-1 basis-64">
                <span className="block text-[13px] leading-5 font-medium text-ink"><span className="mr-1.5 font-mono text-[11px] text-ink-3">{item.id}</span>{item.title}</span>
                <span className="block text-[12px] leading-4 text-ink-3">{item.req} · Expected: {item.expected}</span>
              </span>
              <div className="w-[140px]">
                <Dropdown
                  field
                  full
                  ariaLabel={`Result for ${item.id}`}
                  selected={resultOf(item.id)}
                  label={resultOf(item.id)}
                  items={["Not run", "Passed", "Failed", "Retest passed"].map((result) => ({
                    id: result,
                    label: result,
                    onSelect: () => set({ results: { ...uat.results, [item.id]: result } }),
                  }))}
                />
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section aria-label="Final acceptance" className="rounded-ctl border border-line bg-n-25 px-5 py-4">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">Action {acceptance.action} · {acceptance.title}</h3>
        <p className="mt-0.5 text-[12px] leading-5 text-ink-3">{acceptance.rule} AIAE records MetLife's sign-off; it does not accept the POC.</p>
        {uat.accepted ? (
          <p role="status" className="mt-3 flex items-center gap-2 text-[14px] leading-6 font-semibold text-success-700">
            <CheckCircleIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            Final POC acceptance recorded by MetLife (Action {acceptance.action})
          </p>
        ) : (
          <>
            <label htmlFor="uat-limits" className="label mt-3 block">Limitations accepted <span className="font-normal text-ink-3">(needed if any case has not passed)</span></label>
            <textarea id="uat-limits" rows={2} className="field mt-1.5" value={uat.limitations} onChange={(e) => set({ limitations: e.target.value })} />
            <button type="button" disabled={!canSign} className="btn btn--approve mt-3" onClick={() => set({ accepted: true })}>Record MetLife's Action {acceptance.action} sign-off</button>
          </>
        )}
      </section>
    </div>
  );
}

/**
 * MetLife validation (M1–M5). Every screen says it is MetLife-owned: AIAE
 * records results and defects here, and never calls any of it an AIAE approval.
 */
export default function MetLifeValidation({ system, viewId }) {
  const state = metlifeProgress.use(system.id);
  const meta = META[viewId] ?? META.registration;

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="px-5 py-5 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <LockClosedIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
            MetLife validation · {meta.stage}
          </p>
          <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">{meta.title}</h2>
          <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">{meta.blurb}</p>
          <div className="banner mt-3" data-tone="info"><p className="text-[12px] leading-5 text-ink-2">{metlifeValidation.banner}</p></div>
        </header>

        <div className="flex flex-col gap-4 border-t border-line px-5 py-5 sm:px-6">
          {viewId === "registration" && <Registration system={system} state={state} />}
          {viewId === "onboard" && <Rows systemId={system.id} items={metlifeValidation.m2} state={state} />}
          {viewId === "pr" && (
            <>
              <PullRequest system={system} state={state} />
              <Rows systemId={system.id} items={metlifeValidation.m3} state={state} />
            </>
          )}
          {viewId === "sitqa" && (
            <>
              <Rows systemId={system.id} items={metlifeValidation.m4} state={state} />
              <Defects system={system} state={state} />
            </>
          )}
          {viewId === "uat" && <Uat system={system} state={state} />}
        </div>
      </article>
    </div>
  );
}
