import { useEffect, useState } from "react";
import {
  CheckIcon,
  ChevronDownIcon,
  MinusIcon,
  Square2StackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import { outOfScope, requirementDetails } from "../../../data/mockData";
import { contextProgress } from "../Context/contextProgress";
import { currentDecisions, isReviewed } from "./useRequirementState";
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
function FenceList({ title, items, tone }) {
  const toneClass =
    tone === "in"
      ? "text-success-600"
      : tone === "out"
        ? "text-danger-600"
        : "text-warning-600";
  const Icon = tone === "in" ? CheckIcon : tone === "out" ? MinusIcon : Square2StackIcon;

  return (
    <div className="rounded-ctl border border-line bg-surface p-3">
      <h3 className="flex items-center justify-between gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">
        {title}
        <span className="text-[11px] text-ink-3 tabular-nums">{items.length}</span>
      </h3>
      <ul className="m-0 mt-2 flex list-none flex-col gap-1.5 p-0">
        {items.map((item) => (
          <li
            key={item}
            className="flex gap-2 text-[13px] leading-5 text-ink-2"
          >
            <Icon
              className={`mt-0.5 h-4 w-4 shrink-0 ${toneClass}`}
              aria-hidden="true"
              {...ICON}
            />
            <span>{item}</span>
          </li>
        ))}
      </ul>
    </div>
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

function ProgressRing({ reviewed, total, approved }) {
  const percent = total ? Math.round((reviewed / total) * 100) : 0;
  const radius = 30;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (percent / 100) * circumference;

  return (
    <div className="flex shrink-0 items-center gap-4 rounded-card border border-line bg-n-25 px-4 py-3">
      <svg viewBox="0 0 84 84" className="h-20 w-20" role="img" aria-label={`${reviewed} of ${total} requirements reviewed`}>
        <circle cx="42" cy="42" r={radius} fill="none" stroke="var(--n-100)" strokeWidth="8" />
        <circle
          cx="42"
          cy="42"
          r={radius}
          fill="none"
          stroke={approved ? "var(--success-600)" : "var(--primary)"}
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          transform="rotate(-90 42 42)"
          className="transition-[stroke-dashoffset] duration-500"
        />
        <text x="42" y="39" textAnchor="middle" className="fill-ink text-[17px] font-semibold tabular-nums">
          {percent}%
        </text>
        <text x="42" y="55" textAnchor="middle" className="fill-ink-3 text-[9px] font-medium">
          reviewed
        </text>
      </svg>
      <div className="min-w-0">
        <p className="text-[12px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">
          Review desk
        </p>
        <p className="mt-1 text-[20px] leading-6 font-semibold text-ink tabular-nums">
          {reviewed}<span className="text-ink-3">/{total}</span>
        </p>
        <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
          {approved ? "Approved & locked" : "Business approval pending"}
        </p>
      </div>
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
 * which you review, settle the open rules in, and approve to unlock Data.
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
  const [filter, setFilter] = useState("all");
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
  const openDecisionIds = new Set(
    decisions
      .filter((decision) => decision.status !== "answered")
      .map((decision) => decision.affects),
  );
  const unreviewed = counts.total - counts.reviewed;
  const filteredItems = items.filter((item) => {
    if (filter === "needs") return openDecisionIds.has(item.id);
    if (filter === "reviewed") return isReviewed(item);
    if (filter === "unreviewed") return !isReviewed(item);
    return true;
  });
  const filterCounts = {
    all: counts.total,
    needs: items.filter((item) => openDecisionIds.has(item.id)).length,
    reviewed: counts.reviewed,
    unreviewed,
  };
  const filters = [
    ["all", "All", filterCounts.all],
    ["needs", "Needs decision", filterCounts.needs],
    ["unreviewed", "Unreviewed", filterCounts.unreviewed],
    ["reviewed", "Reviewed", filterCounts.reviewed],
  ];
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

      <article className="card">
        <header className="grid gap-6 border-b border-line px-5 py-5 sm:px-6 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-center">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE Requirements · Phase 2
            </p>

            <h1 className="mt-2 text-[28px] leading-9 font-semibold tracking-[-0.02em] text-ink">
              Review requirements
            </h1>
            <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
              {approved
                ? `These ${counts.total} requirements are approved and locked. Data is unlocked.`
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

          <ProgressRing
            reviewed={counts.reviewed}
            total={counts.total}
            approved={Boolean(approved)}
          />
        </header>

        <details className="group border-b border-line" open>
          <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-5 py-4 sm:px-6">
            <span className="text-[15px] leading-6 font-semibold text-ink">
              Scope brief
            </span>
            <span className="text-[13px] leading-5 text-ink-3">
              What is in, what is out, what it rests on
            </span>
            <ChevronDownIcon
              className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open:rotate-180"
              aria-hidden="true"
              {...ICON}
            />
          </summary>

          <div className="px-5 pb-6 sm:px-6">
            <div className="grid gap-5 lg:grid-cols-[minmax(0,1.35fr)_minmax(340px,1fr)] lg:items-start">
              <div>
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

                <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
                  {requirementDetails.scope.facts.map((fact) => (
                    <ScopeFact
                      key={fact.label}
                      label={fact.label}
                      value={fact.value}
                    />
                  ))}
                </dl>

                <div className="mt-4 rounded-ctl border border-ai-100 bg-ai-50 px-3.5 py-3">
                  <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ai-700 uppercase">
                    <SparklesIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                    Objective
                  </p>
                  <p className="mt-1.5 text-[14px] leading-6 text-ink">
                    {requirementDetails.brd.objective}
                  </p>
                </div>

                <p className="mt-4 text-[12px] leading-5 text-ink-3">
                  {requirementDetails.brd.gate} Approval records this as the scope
                  baseline and requirement baseline. IDs and history stay the same if
                  a requirement is corrected later.
                </p>

                <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-4">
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

              <div className="rounded-card border border-line bg-n-25 p-3">
                <p className="px-1 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ink-3 uppercase">
                  Scope fence
                </p>
                <div className="mt-2 grid gap-2">
                  <FenceList title="In scope" items={requirementDetails.brd.inScope} tone="in" />
                  <FenceList title="Out of scope" items={outOfScope} tone="out" />
                  <FenceList title="Dependencies" items={requirementDetails.brd.dependencies} tone="dep" />
                </div>
              </div>
            </div>
          </div>
        </details>

        <section
          aria-labelledby="requirements-heading"
          className="px-5 pt-6 pb-6 sm:px-6"
        >
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div className="min-w-0">
              <p className="eyebrow">Review queue</p>
              <h2
                id="requirements-heading"
                className="mt-1 flex items-baseline gap-2 text-[20px] leading-7 font-semibold text-ink"
              >
                Requirements
                <span className="text-[13px] leading-5 font-medium text-ink-3 tabular-nums">
                  {filteredItems.length === counts.total
                    ? counts.total
                    : `${filteredItems.length} of ${counts.total}`}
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
                className="h-1.5 w-36 overflow-hidden rounded-full bg-n-200"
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

          <div
            className="mt-4 inline-flex max-w-full flex-wrap gap-1 rounded-ctl border border-line-strong bg-n-25 p-1"
            role="tablist"
            aria-label="Filter requirements"
          >
            {filters.map(([id, label, count]) => {
              const selected = filter === id;

              return (
                <button
                  key={id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  onClick={() => setFilter(id)}
                  className={`rounded-sm border border-transparent px-3 py-1.5 text-[13px] leading-5 transition-colors duration-150 max-sm:flex-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 ${
                    selected
                      ? "accent-chip font-semibold"
                      : "font-medium text-ink-2 hover:border-line hover:bg-surface hover:text-ink"
                  }`}
                >
                  {label}
                  <span className="ml-1.5 text-[12px] text-current opacity-75 tabular-nums">
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4">
            {filteredItems.map((item) => (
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

            {filteredItems.length === 0 && (
              <div className="rounded-card border border-dashed border-line-strong bg-n-25 px-6 py-8 text-center">
                <p className="text-[15px] leading-6 font-semibold text-ink">
                  Nothing in this lane.
                </p>
                <p className="mt-1 text-[13px] leading-5 text-ink-3">
                  Switch the filter to see the rest of the requirements.
                </p>
                <button
                  type="button"
                  className="btn btn--secondary btn--sm mt-4"
                  onClick={() => setFilter("all")}
                >
                  Show all requirements
                </button>
              </div>
            )}
          </div>
        </section>

        <SupportingRequirements />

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
