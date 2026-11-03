import { useEffect, useState } from "react";
import {
  ChevronDownIcon,
  Square2StackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { buildPlan, outOfScope, requirementDetails } from "../../../data/mockData";
import { contextProgress } from "../Context/contextProgress";
import { currentDecisions } from "./useRequirementState";
import RequirementCard from "./RequirementCard";
import SupportingRequirements from "./SupportingRequirements";
import RequirementDecisionBar from "./RequirementDecisionBar";

const ICON = { strokeWidth: 1.75 };
const TICK = 620;

/** Which Context Package version each system's requirements were drafted from. */
const preparedSystems = new Map();

const SOURCE_CHIP =
  "inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800";


/** One list in the BRD summary. */
function BrdList({ title, items }) {
  return (
    <div>
      <h3 className="text-[13px] leading-5 font-semibold text-ink">{title}</h3>
      <ul className="m-0 mt-1.5 flex list-none flex-col gap-1 p-0">
        {items.map((item) => (
          <li
            key={item}
            className="flex gap-2 text-[13px] leading-5 text-ink-2 before:mt-2 before:h-1 before:w-1 before:shrink-0 before:rounded-full before:bg-n-400 before:content-['']"
          >
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Requirement → scenarios → tasks → evidence. The first three are known from
 * the plan; evidence is filled in as Test completes, so it reads as pending.
 */
function TraceabilityRegister({ items }) {
  const rows = items.map((item) => {
    const tasks = buildPlan.tasks.filter((task) => task.reqs.includes(item.id));
    const scenarios = [...new Set(tasks.flatMap((task) => task.scenarios))];

    return { item, tasks: tasks.map((task) => task.id), scenarios };
  });

  return (
    <section
      aria-labelledby="trace-heading"
      className="border-t border-line px-5 py-6 sm:px-8"
    >
      <h2 id="trace-heading" className="text-[18px] leading-6 font-semibold text-ink">
        Traceability register
      </h2>
      <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
        Every requirement, the test cases that check it, the tasks that build it
        and the evidence that proves it. The last column fills in as Test completes.
      </p>

      <div className="mt-3 overflow-x-auto rounded-ctl border border-line">
        <table className="w-full min-w-[640px] border-collapse text-left text-[13px] leading-5">
          <thead className="bg-n-25">
            <tr>
              {["Requirement", "Test cases", "Tasks", "Evidence"].map((head) => (
                <th key={head} scope="col" className="eyebrow px-4 py-2.5 font-medium">
                  {head}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ item, tasks, scenarios }) => (
              <tr key={item.id} className="border-t border-line align-top">
                <td className="px-4 py-2.5">
                  <span className="font-mono text-[11px] text-ink-3">{item.id}</span>
                  <span className="block text-ink">{item.title}</span>
                </td>
                <td className="px-4 py-2.5 text-ink-2">{scenarios.join(", ") || "None yet"}</td>
                <td className="px-4 py-2.5 text-ink-2">{tasks.join(", ") || "None yet"}</td>
                <td className="px-4 py-2.5 text-ink-3">Added in Test</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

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

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

/** What AIAE is doing the first time the stage is opened. */
function PreparingRequirements({ step }) {
  return (
    <Loader
      title="Preparing requirements"
      subtitle="Reading the approved Context Package and drafting the requirements, their acceptance checks and any rules that still need a decision."
      lines={requirementDetails.prepareSteps}
      current={step}
      agent={{
        title: "Discovery agent",
        icon: SparklesIcon,
        desc: "Turns the approved Context Package into requirements a business owner can check",
      }}
    />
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
  onContinue,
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
  const contextVersion = contextProgress.use(system.id).version;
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
        preparedSystems.set(system.id, contextVersion);
        setPreparing(false);
      },
      TICK * (total + 1),
    );

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [preparing, total, system.id, contextVersion]);

  if (preparing) return <PreparingRequirements step={step} total={total} />;

  const locked = Boolean(approved);

  const decisions = currentDecisions(questions);
  const contextChanged = contextVersion > (preparedSystems.get(system.id) ?? 1);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      {contextChanged && (
        <section role="status" className="flex flex-wrap items-center gap-3 rounded-card border border-warning-200 bg-warning-50 px-4 py-3.5">
          <div className="min-w-0 flex-1 basis-64">
            <p className="text-[14px] leading-6 font-semibold text-ink">
              Context changed — Version {contextVersion} of the Context Package
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              These requirements were drafted from an earlier version. Return to
              Context, approve the new version, then re-check the requirements.
            </p>
          </div>
          <button type="button" className="btn btn--secondary btn--sm shrink-0" onClick={onOpenContextPackage}>
            Return to Context
          </button>
        </section>
      )}

      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Requirements · Phase 2
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Review requirements
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {approved
                ? `These ${counts.total} requirements are approved and locked. Data design is unlocked.`
                : `${counts.total} draft requirements. Approval unlocks Data.`}
            </p>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="tag" data-tone="ai">
                {requirementDetails.status} · Version{" "}
                {requirementDetails.version}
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
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Requirements" value={counts.total} />
            <Stat label="Reviewed" value={`${counts.reviewed}/${counts.total}`} />
            <Stat
              label="Status"
              value={approved ? "Approved" : "Draft"}
              tone={approved ? "approved" : true}
            />
          </dl>
        </header>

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

            <p className="mt-5 text-[13px] leading-5 text-ink-2">
              <span className="font-semibold text-ink">Objective. </span>
              {requirementDetails.brd.objective}
            </p>
            <div className="mt-4 grid grid-cols-1 gap-x-8 gap-y-4 md:grid-cols-3">
              <BrdList title="In scope" items={requirementDetails.brd.inScope} />
              <BrdList title="Out of scope" items={outOfScope} />
              <BrdList title="Dependencies" items={requirementDetails.brd.dependencies} />
            </div>
            <p className="mt-4 text-[12px] leading-5 text-ink-3">
              {requirementDetails.brd.gate} Approval records this as the scope
              baseline and requirement baseline. IDs and history stay the same if
              a requirement is corrected later.
            </p>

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

        <TraceabilityRegister items={items} />

        <RequirementDecisionBar
          counts={counts}
          approved={approved}
          onApprove={approve}
          onRequestChanges={onRequestChanges}
          onContinue={onContinue}
        />
      </article>
    </div>
  );
}
