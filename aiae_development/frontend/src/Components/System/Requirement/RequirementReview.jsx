import { useEffect, useState } from "react";
import {
  ClipboardDocumentCheckIcon,
  ChevronDownIcon,
  Square2StackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Loader, { Spinner } from "../../../util/Loader";
import { requirementDetails } from "../../../data/mockData";
import { currentDecisions } from "./useRequirementState";
import RequirementCard from "./RequirementCard";
import SupportingRequirements from "./SupportingRequirements";
import RequirementDecisionBar from "./RequirementDecisionBar";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;

// Systems whose requirements have already been prepared this session. The
// draft is built once; stepping back to Context and returning opens the
// requirements that are already here.
const preparedSystems = new Set();

const SOURCE_CHIP =
  "inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800";

/** One line of the scope fact grid, such as Market or Languages. */
function ScopeFact({ label, value }) {
  return (
    <div className="border-l-2 border-line pl-3">
      <dt className="text-[12px] leading-4 font-semibold text-ink-3">
        {label}
      </dt>
      <dd className="mt-0.5 text-[13px] leading-5 text-ink-2">{value}</dd>
    </div>
  );
}

/** What AIAE is doing the first time the stage is opened. */
function PreparingRequirements({ step, total }) {
  return (
    <div className="mx-auto flex max-w-[1000px] flex-col gap-4">
      <Loader
        title="Preparing requirements"
        detail="Discovery agent is reading the approved Context Package and drafting the requirements, their acceptance checks and any rules that still need a decision."
        percent={Math.round((step / total) * 100)}
        percentClassName="text-[15px] font-semibold text-primary"
        className="w-full"
      />

      <section className="card px-0 py-0">
        <header className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-line px-5 py-4 sm:px-6">
          <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700">
            <SparklesIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </span>
          <div className="min-w-0 flex-[1_1_12rem]">
            <h2 className="text-[15px] leading-6 font-semibold text-ink">
              Discovery agent
            </h2>
            <p className="text-[13px] leading-5 text-ink-3">
              Turns the approved Context Package into requirements a business
              owner can check
            </p>
          </div>
          <span className="tag shrink-0" data-tone="ai">
            AI working
          </span>
        </header>

        <ol className="m-0 flex list-none flex-col p-0">
          {requirementDetails.prepareSteps.map((step, index) => {
            const done = index < step;
            const running = index === step;

            return (
              <li
                key={step.id}
                className="flex items-center gap-3 border-t border-line px-5 py-3 sm:px-6"
              >
                {done ? (
                  <ClipboardDocumentCheckIcon
                    className="h-4 w-4 shrink-0 text-success-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                ) : running ? (
                  <Spinner className="h-4 w-4 shrink-0 text-primary" />
                ) : (
                  <span
                    aria-hidden="true"
                    className="h-4 w-4 shrink-0 rounded-full border border-line-strong"
                  />
                )}

                <span
                  className={`text-[14px] leading-6 ${
                    running ? "font-semibold text-ink" : "text-ink-2"
                  }`}
                >
                  {step.label}
                  {running && (
                    <span aria-hidden="true" className="text-ink-3">
                      …
                    </span>
                  )}
                </span>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}

/**
 * The Requirements stage: what AIAE drafted from the approved Context Package,
 * which you review, settle the open rules in, and approve to unlock Data design.
 */
export default function RequirementReview({
  system,
  requirements,
  onOpenContextPackage,
  onMakeDecision,
  onRequestChanges,
  onContinueToData,
}) {
  const {
    items,
    questions,
    approved,
    counts,
    reviewItem,
    unreviewItem,
    saveItemEdit,
    duplicateItem,
    removeItem,
    approve,
  } = requirements;

  const [preparing, setPreparing] = useState(
    () => !preparedSystems.has(system.id),
  );
  const [step, setStep] = useState(0);
  const steps = requirementDetails.prepareSteps;
  const total = steps.length;

  useEffect(() => {
    if (!preparing) return undefined;

    const timer = setInterval(
      () => setStep((current) => Math.min(current + 1, total)),
      TICK,
    );
    const done = setTimeout(
      () => {
        preparedSystems.add(system.id);
        setPreparing(false);
      },
      TICK * (total + 1),
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [preparing, total, system.id]);

  if (preparing) return <PreparingRequirements step={step} total={total} />;

  const locked = Boolean(approved);

  const decisions = currentDecisions(questions);

  return (
    <div className="mx-auto flex max-w-[1000px] flex-col gap-4">
      <header className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <div className="min-w-0 flex-[1_1_16rem]">
          <h1 className="text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink">
            Review requirements
          </h1>
          <p className="mt-1 text-[13px] leading-5 text-ink-2">
            {approved
              ? `These ${counts.total} requirements are approved and locked. Data design is unlocked.`
              : `${counts.total} draft requirements. Approval unlocks Data.`}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span className="tag" data-tone="ai">
            {requirementDetails.status} · Version {requirementDetails.version}
          </span>
          <button
            type="button"
            onClick={onOpenContextPackage}
            className="btn btn--ghost btn--sm"
          >
            <Square2StackIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Context package
          </button>
        </div>
      </header>

      <article className="card overflow-hidden px-0 py-0">
        <details className="group" open>
          <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-4 sm:px-8">
            <span className="text-[15px] leading-6 font-semibold text-ink">
              Scope summary
            </span>
            <ChevronDownIcon
              className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open:rotate-180"
              aria-hidden="true"
              {...ICON}
            />
          </summary>

          <div className="px-5 pb-7 sm:px-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-[18px] leading-6 font-semibold text-ink">
                Scope
              </h2>
              <span className="tag" data-tone="ai">
                Drafted by AIAE
              </span>
            </div>

            <p className="mt-2.5 max-w-[720px] text-[14px] leading-6 text-ink-2">
              {requirementDetails.scope.body}
            </p>

            <dl className="mt-4 grid grid-cols-1 gap-x-8 gap-y-3 sm:grid-cols-2">
              {requirementDetails.scope.facts.map((fact) => (
                <ScopeFact
                  key={fact.label}
                  label={fact.label}
                  value={fact.value}
                />
              ))}
            </dl>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
                Built from
              </span>
              <ul className="flex flex-wrap gap-1.5">
                {requirementDetails.scope.cites.map((source) => (
                  <li key={source}>
                    <span className={SOURCE_CHIP}>{source}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </details>

        <section
          aria-labelledby="requirements-heading"
          className="border-t border-line px-5 pt-6 pb-6 sm:px-8"
        >
          <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-3">
            <div className="min-w-0">
              <h2
                id="requirements-heading"
                className="flex items-baseline gap-2 text-[18px] leading-6 font-semibold text-ink"
              >
                Requirements
                <span className="text-[13px] leading-5 font-medium text-ink-3 tabular-nums">
                  {counts.total}
                </span>
              </h2>

              <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
                {counts.reviewed} reviewed ·{" "}
                {counts.open
                  ? `${counts.open} decision${counts.open === 1 ? "" : "s"} needed`
                  : "No unresolved decisions"}
              </p>

              {counts.open > 0 && (
                <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-3">
                  A decision is needed when the approved sources do not define
                  one clear rule. Resolve it before approval so AIAE knows
                  exactly what to build and test.
                </p>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-2.5">
              <div
                role="progressbar"
                aria-label="Requirements reviewed"
                aria-valuenow={counts.reviewed}
                aria-valuemin={0}
                aria-valuemax={counts.total}
                className="h-1 w-28 overflow-hidden rounded-full bg-n-200"
              >
                <div
                  className="h-full rounded-full bg-primary transition-[width] duration-300"
                  style={{
                    width: `${counts.total ? (counts.reviewed / counts.total) * 100 : 0}%`,
                  }}
                />
              </div>
              <span className="text-[13px] leading-5 font-medium text-ink-2 tabular-nums">
                {counts.reviewed} of {counts.total}
              </span>
            </div>
          </div>

          <div className="mt-4 flex flex-col gap-3">
            {items.map((item) => (
              <RequirementCard
                key={item.id}
                item={item}
                requirements={items}
                decision={decisions.find(
                  (question) => question.affects === item.id,
                )}
                locked={locked}
                onReview={reviewItem}
                onUnreview={unreviewItem}
                onSaveEdit={saveItemEdit}
                onMakeDecision={onMakeDecision}
                onDuplicate={duplicateItem}
                onRemove={removeItem}
              />
            ))}
          </div>
        </section>

        <SupportingRequirements />

        <RequirementDecisionBar
          counts={counts}
          approved={approved}
          onApprove={approve}
          onRequestChanges={onRequestChanges}
          onContinueToData={onContinueToData}
        />
      </article>
    </div>
  );
}
