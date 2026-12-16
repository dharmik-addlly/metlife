import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowRightIcon, CheckIcon, PlusIcon } from "@heroicons/react/24/outline";
import { demonstration, directoryUsers, testingRun } from "../../../data/mockData";
import { CandidateCard } from "../CandidateCard";
import Dropdown from "../../../util/Dropdown";
import { createSessionStore } from "../../../util/sessionStore";

const ICON = { strokeWidth: 1.75 };

const demoProgress = createSessionStore(() => ({
  feedback: [],
  signoffs: [],
  ready: false,
}));

const SIGNERS = [
  { id: "business", role: "Business Owner", personId: "dir-001" },
  { id: "technical", role: "AIAE Technical Reviewer", personId: "dir-004" },
];

const nameOf = (personId) =>
  directoryUsers.find((user) => user.id === personId)?.name ?? "Not named";

/**
 * Stage 08 · POC demonstration. The candidate is shown with its evidence and
 * limitations; every piece of feedback is classified and sent back to the stage
 * its impact belongs to. When it is clean, the candidate is cleared to package.
 */
export default function Demonstration({ system, onReady }) {
  const navigate = useNavigate();
  const { feedback, signoffs, ready } = demoProgress.use(system.id);
  const [draft, setDraft] = useState({ type: "defect", text: "", artifact: "" });

  const typeOf = (id) => demonstration.feedbackTypes.find((type) => type.id === id);
  const open = feedback.filter((item) => item.status === "Open" && item.type !== "downstream");

  const addFeedback = (event) => {
    event.preventDefault();
    if (!draft.text.trim()) return;

    demoProgress.write(system.id, (current) => ({
      ...current,
      feedback: [
        ...current.feedback,
        { id: `FB-${current.feedback.length + 1}`, ...draft, text: draft.text.trim(), status: "Open" },
      ],
      signoffs: [],
    }));
    setDraft({ type: "defect", text: "", artifact: "" });
  };

  const disposition = (id) =>
    demoProgress.write(system.id, (current) => ({
      ...current,
      feedback: current.feedback.map((item) =>
        item.id === id ? { ...item, status: "Dispositioned" } : item,
      ),
    }));

  const sign = (signerId) => {
    if (open.length) return;
    const next = signoffs.includes(signerId) ? signoffs : [...signoffs, signerId];

    demoProgress.write(system.id, (current) => ({ ...current, signoffs: next }));
    if (SIGNERS.every((signer) => next.includes(signer.id))) {
      demoProgress.write(system.id, (current) => ({ ...current, ready: true }));
      onReady?.();
    }
  };

  const go = (path) => navigate(`/systems/${system.id}/${path}`);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <article className="card overflow-hidden px-0 py-0">
        <header className="px-5 py-5 sm:px-6">
          <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
            <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
            AIAE Test · Demonstration
          </p>
          <h2 className="type-page-title mt-2 flex flex-wrap items-center gap-2">
            POC demonstration
            <span className="tag" data-tone={ready ? "success" : "ai"}>{ready ? "Cleared to package" : "In review"}</span>
          </h2>
          <p className="type-subtitle mt-1.5 max-w-[640px]">
            Show the candidate against business scenarios, with its architecture, traceability, evidence and limitations. Feedback is classified and routed by impact. This is not SIT, QA or UAT.
          </p>
        </header>

        <div className="flex flex-col gap-4 border-t border-line px-5 py-5 sm:px-6">
          <CandidateCard note="The demonstration shows this exact candidate and commit." />

          <section aria-label="Scenarios">
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Business scenarios</h3>
            <ul className="m-0 mt-2 grid list-none grid-cols-1 gap-2 p-0 md:grid-cols-2">
              {demonstration.scenarios.map((scenario) => (
                <li key={scenario.id} className="rounded-ctl border border-line px-4 py-3">
                  <span className="font-mono text-[11px] text-ink-3">{scenario.req}</span>
                  <span className="block text-[13px] leading-5 font-medium text-ink">{scenario.title}</span>
                  <span className="block text-[12px] leading-4 text-ink-3">Evidence: development test report</span>
                </li>
              ))}
            </ul>
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className="btn btn--secondary btn--sm" onClick={() => go("design/architecture")}>View architecture</button>
              <button type="button" className="btn btn--secondary btn--sm" onClick={() => go("requirements/review")}>View traceability register</button>
              <button type="button" className="btn btn--secondary btn--sm" onClick={() => go("test/evidence")}>Open test report</button>
            </div>
          </section>

          <section aria-label="Limitations">
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Limitations</h3>
            <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
              {testingRun.limitations.map((item) => (
                <li key={item.id} className="flex gap-2 text-[13px] leading-5 text-ink-2">
                  <span className="font-mono text-[11px] leading-5 text-ink-3">{item.id}</span>
                  {item.text}
                </li>
              ))}
            </ul>
          </section>

          <section aria-label="Feedback register">
            <h3 className="text-[14px] leading-5 font-semibold text-ink">Feedback register</h3>
            <p className="mt-0.5 text-[12px] leading-5 text-ink-3">
              Each item is classified and routed back to the stage its impact belongs to.
            </p>

            <form onSubmit={addFeedback} className="mt-3 grid grid-cols-1 gap-3 rounded-ctl border border-line p-4 md:grid-cols-[160px_minmax(0,1fr)_200px_auto] md:items-end">
              <div>
                <label htmlFor="fb-type" className="label">Type</label>
                <Dropdown
                  id="fb-type"
                  field
                  full
                  ariaLabel="Type"
                  selected={draft.type}
                  label={typeOf(draft.type)?.label ?? "Choose a type"}
                  items={demonstration.feedbackTypes.map((type) => ({
                    id: type.id,
                    label: type.label,
                    onSelect: () => setDraft({ ...draft, type: type.id }),
                  }))}
                />
              </div>
              <div>
                <label htmlFor="fb-text" className="label">What was said</label>
                <input id="fb-text" className="field mt-1.5" value={draft.text} onChange={(e) => setDraft({ ...draft, text: e.target.value })} />
              </div>
              <div>
                <label htmlFor="fb-artifact" className="label">Affected artifact</label>
                <input id="fb-artifact" className="field mt-1.5" value={draft.artifact} onChange={(e) => setDraft({ ...draft, artifact: e.target.value })} placeholder="For example REQ-02" />
              </div>
              <button type="submit" className="btn btn--secondary"><PlusIcon className="h-4 w-4" aria-hidden="true" {...ICON} />Add</button>
            </form>

            <ul className="m-0 mt-3 flex list-none flex-col gap-2 p-0">
              {feedback.map((item) => {
                const type = typeOf(item.type);

                return (
                  <li key={item.id} className="flex flex-wrap items-start justify-between gap-3 rounded-ctl border border-line px-4 py-3">
                    <span className="min-w-0 flex-1 basis-64">
                      <span className="block text-[13px] leading-5 font-medium text-ink">
                        <span className="mr-1.5 font-mono text-[11px] text-ink-3">{item.id}</span>{item.text}
                      </span>
                      <span className="block text-[12px] leading-4 text-ink-3">
                        {type.label}{item.artifact ? ` · ${item.artifact}` : ""} · routed to {type.routeLabel}
                      </span>
                    </span>
                    <span className="flex shrink-0 items-center gap-2">
                      <span className="tag" data-tone={item.status === "Open" ? "warning" : "success"}>{item.status}</span>
                      {routeFor(type) && <button type="button" className="btn btn--ghost btn--sm" onClick={() => go(routeFor(type))}>Open stage</button>}
                      {item.status === "Open" && <button type="button" className="btn btn--secondary btn--sm" onClick={() => disposition(item.id)}>Mark dispositioned</button>}
                    </span>
                  </li>
                );
              })}
              {!feedback.length && <li className="rounded-ctl border border-dashed border-line px-4 py-4 text-center text-[13px] text-ink-3">No feedback recorded yet.</li>}
            </ul>
          </section>
        </div>

        <section className="border-t border-line bg-n-25 px-5 py-4 sm:px-6">
          <p className="text-[13px] leading-5 font-semibold text-ink">{demonstration.gate.question}</p>
          <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
            {open.length ? `${open.length} open feedback item${open.length === 1 ? "" : "s"} must be dispositioned first.` : demonstration.gate.note}
          </p>
          <ul className="m-0 mt-3 grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2">
            {SIGNERS.map((signer) => (
              <li key={signer.id} className="flex items-center justify-between gap-3 rounded-ctl border border-line bg-surface px-3 py-2.5">
                <span className="min-w-0">
                  <span className="block text-[13px] leading-5 font-semibold text-ink">{signer.role}</span>
                  <span className="block truncate text-[12px] leading-4 text-ink-3">{nameOf(signer.personId)}</span>
                </span>
                {signoffs.includes(signer.id) ? (
                  <span className="tag shrink-0" data-tone="success">Agreed</span>
                ) : (
                  <button type="button" disabled={open.length > 0} onClick={() => sign(signer.id)} className="btn btn--approve btn--sm shrink-0">
                    <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />Ready to package
                  </button>
                )}
              </li>
            ))}
          </ul>
          {ready && (
            <button type="button" className="btn btn--primary mt-3" onClick={() => go("handover/readiness")}>
              Continue to Candidate handoff
              <ArrowRightIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            </button>
          )}
        </section>
      </article>
    </div>
  );
}

/** Where "Open stage" goes for a feedback type, if it has a stage in AIAE. */
function routeFor(type) {
  const path = demonstration.routeLinks[type.route];

  return path ?? null;
}
