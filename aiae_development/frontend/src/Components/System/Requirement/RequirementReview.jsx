import { useEffect, useState } from "react";
import {
  ArrowRightIcon,
  CheckIcon,
  ChevronDownIcon,
  ExclamationCircleIcon,
  MinusIcon,
  Square2StackIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Loader from "../../../util/Loader";
import {
  outOfScope,
  requirementDetails,
  requirementGate,
} from "../../../data/mockData";
import { contextProgress } from "../Context/contextProgress";
import { currentDecisions, isReviewed } from "./useRequirementState";
import RequirementCard from "./RequirementCard";
import SupportingRequirements from "./SupportingRequirements";
import ApprovalGate from "./ApprovalGate";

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
    signoffs,
    sign,
    counts,
    reviewItem,
    unreviewItem,
    saveItemEdit,
    duplicateItem,
    removeItem,
  } = requirements;

  const [preparing, setPreparing] = useState(
    () => !preparedSystems.has(system.id),
  );
  const contextVersion = contextProgress.use(system.id).version;
  const [step, setStep] = useState(0);
  const [filter, setFilter] = useState("all");
  const [active, setActive] = useState("req-scope");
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

  /* The rail follows the reader: the last section whose top has passed the reading line. */
  useEffect(() => {
    if (preparing) return undefined;

    const ids = [
      "req-scope",
      ...items.map((item) => `requirement-${item.id}`),
      "req-supporting",
      "req-signoff",
    ];
    const update = () => {
      let seen = ids[0];
      for (const id of ids) {
        const node = document.getElementById(id);
        if (node && node.getBoundingClientRect().top <= 210) seen = id;
      }
      setActive((current) => (current === seen ? current : seen));
    };

    update();
    document.addEventListener("scroll", update, { capture: true, passive: true });
    return () => document.removeEventListener("scroll", update, { capture: true });
  }, [preparing, items]);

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

  const goTo = (id) =>
    document
      .getElementById(id)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  const nextUnreviewed = items.find((item) => !isReviewed(item));
  const nextDecision = items.find((item) => openDecisionIds.has(item.id));
  const signed = requirementGate.signers.filter((signer) => signoffs[signer.id]).length;

  /* The road to approval, in the order the owners walk it. */
  const path = [
    {
      id: "review",
      title: "Review requirements",
      status: `${counts.reviewed} of ${counts.total} reviewed`,
      done: counts.pending === 0,
      action: nextUnreviewed ? "Review next" : null,
      go: () => nextUnreviewed && goTo(`requirement-${nextUnreviewed.id}`),
    },
    {
      id: "decide",
      title: "Settle open decisions",
      status:
        counts.open === 0
          ? "No decisions open"
          : `${counts.open} decision${counts.open === 1 ? "" : "s"} open`,
      done: counts.open === 0,
      action: nextDecision ? "Show next" : null,
      go: () => nextDecision && goTo(`requirement-${nextDecision.id}`),
    },
    {
      id: "approve",
      title: "Both owners approve",
      status: approved
        ? "Approved and locked"
        : `${signed} of ${requirementGate.signers.length} approved`,
      done: Boolean(approved),
      action: approved ? null : "Go to approval",
      go: () => goTo("req-signoff"),
    },
  ];
  const currentStep = path.findIndex((entry) => !entry.done);

  const railState = (item) =>
    openDecisionIds.has(item.id) ? "decision" : isReviewed(item) ? "done" : "open";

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
        <header className="flex flex-col gap-4 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-ai-500" />
              AIAE Requirements · Approval {requirementGate.code}
            </p>

            <h1 className="mt-2 text-[28px] leading-9 font-semibold tracking-[-0.02em] text-ink">
              Review &amp; approve requirements
            </h1>
            <p className="mt-1.5 max-w-[680px] text-[13px] leading-5 text-ink-2">
              {approved
                ? `These ${counts.total} requirements are approved and locked. ${requirementGate.unlocks} is unlocked.`
                : "Agree what the system must do and the check that proves each rule. The Business Owner and the Technical Owner both approve this version before the next stage opens."}
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <span className="tag" data-tone={approved ? "success" : "ai"}>
              {approved ? "Approved" : requirementDetails.status} · Version{" "}
              {requirementDetails.version}
            </span>
            <button type="button" onClick={onOpenContextPackage} className="btn btn--ghost btn--sm">
              <Square2StackIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Context package
            </button>
          </div>
        </header>

        <nav aria-label="Path to approval" className="border-b border-line bg-surface px-5 py-4 sm:px-6">
          <ol className="m-0 grid list-none gap-2 p-0 sm:grid-cols-3">
            {path.map((entry, index) => {
              const current = index === currentStep;

              return (
                <li key={entry.id}>
                  <button
                    type="button"
                    onClick={entry.go}
                    aria-current={current ? "step" : undefined}
                    className={`flex h-full w-full items-start gap-3 rounded-ctl border px-3.5 py-3 text-left transition-colors duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 ${
                      entry.done
                        ? "border-success-200 bg-success-50"
                        : current
                          ? "border-blue-300 bg-blue-25"
                          : "border-line bg-surface hover:border-line-strong"
                    }`}
                  >
                    <span
                      aria-hidden="true"
                      className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-[12px] leading-none font-semibold tabular-nums ${
                        entry.done
                          ? "bg-success-600 text-on-solid"
                          : current
                            ? "bg-primary text-on-solid"
                            : "bg-n-100 text-ink-2"
                      }`}
                    >
                      {entry.done ? (
                        <CheckIcon className="h-4 w-4" strokeWidth={2.25} />
                      ) : (
                        index + 1
                      )}
                    </span>
                    <span className="min-w-0">
                      <span className="block text-[14px] leading-5 font-semibold text-ink">
                        {entry.title}
                      </span>
                      <span className="block text-[13px] leading-5 text-ink-2">
                        {entry.status}
                      </span>
                      {entry.action && current && (
                        <span className="mt-0.5 inline-flex items-center gap-1 text-[12px] leading-5 font-medium text-blue-700">
                          {entry.action}
                          <ArrowRightIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                        </span>
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </nav>

        <div className="grid grid-cols-1 lg:grid-cols-[270px_minmax(0,1fr)]">
          <aside
            aria-label="Requirements contents"
            className="border-b border-line bg-surface lg:border-r lg:border-b-0"
          >
            <nav className="px-4 py-5 lg:sticky lg:top-28" aria-label="Requirements contents">
              <p className="eyebrow px-2">Contents</p>
              <ol className="m-0 mt-3 flex list-none flex-col gap-0.5 p-0">
                <RailLink id="req-scope" active={active} onGo={goTo} label="Scope and outcomes" />
                {items.map((item) => (
                  <RailLink
                    key={item.id}
                    id={`requirement-${item.id}`}
                    active={active}
                    onGo={goTo}
                    tag={item.id}
                    label={item.title}
                    state={railState(item)}
                  />
                ))}
                <RailLink id="req-supporting" active={active} onGo={goTo} label="Supporting requirements" />
                <RailLink id="req-signoff" active={active} onGo={goTo} label={`Approval ${requirementGate.code}`} />
              </ol>

              <ul className="m-0 mt-4 flex list-none flex-col gap-1 border-t border-line px-2 pt-3 text-[12px] leading-4 text-ink-3">
                <li className="flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-success-600" aria-hidden="true" />Reviewed</li>
                <li className="flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-warning-500" aria-hidden="true" />Decision needed</li>
                <li className="flex items-center gap-2"><span className="h-2 w-2 rounded-full border border-line-strong" aria-hidden="true" />Not reviewed</li>
              </ul>
            </nav>
          </aside>

          <div className="flex min-w-0 flex-col gap-5 bg-n-25 p-4 sm:p-6">
            <section
              id="req-scope"
              aria-labelledby="req-scope-title"
              className="scroll-mt-28 rounded-card border border-line bg-surface"
            >
              <details className="group" open>
                <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-5 py-4">
                  <span id="req-scope-title" className="text-[16px] leading-6 font-semibold text-ink">
                    Scope and outcomes
                  </span>
                  <span className="tag" data-tone="ai">Drafted by AIAE</span>
                  <ChevronDownIcon
                    className="ml-auto h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 group-open:rotate-180"
                    aria-hidden="true"
                    {...ICON}
                  />
                </summary>

                <div className="px-5 pb-5">
                  <p className="max-w-[760px] text-[14px] leading-6 text-ink-2">
                    {requirementDetails.scope.body}
                  </p>

                  <div className="mt-4 rounded-ctl border border-ai-100 bg-ai-50 px-3.5 py-3">
                    <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ai-700 uppercase">
                      <SparklesIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                      Outcome
                    </p>
                    <p className="mt-1.5 text-[14px] leading-6 text-ink">
                      {requirementDetails.brd.objective}
                    </p>
                  </div>

                  <dl className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2">
                    {requirementDetails.scope.facts.map((fact) => (
                      <ScopeFact key={fact.label} label={fact.label} value={fact.value} />
                    ))}
                  </dl>

                  <div className="mt-4 grid gap-2 md:grid-cols-3">
                    <FenceList title="In scope" items={requirementDetails.brd.inScope} tone="in" />
                    <FenceList title="Out of scope" items={outOfScope} tone="out" />
                    <FenceList title="Depends on" items={requirementDetails.brd.dependencies} tone="dep" />
                  </div>

                  <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
                    <span className="text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
                      Built from
                    </span>
                    <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
                      {requirementDetails.scope.cites.map((source) => (
                        <li key={source}>
                          <span className={SOURCE_CHIP}>{source}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              </details>
            </section>

            <section aria-labelledby="requirements-heading">
              <div className="flex flex-col gap-1">
                <h2
                  id="requirements-heading"
                  className="flex items-baseline gap-2 text-[20px] leading-7 font-semibold text-ink"
                >
                  Requirements
                  <span className="text-[13px] leading-5 font-medium text-ink-3 tabular-nums">
                    {filteredItems.length === counts.total
                      ? counts.total
                      : `${filteredItems.length} of ${counts.total}`}
                  </span>
                </h2>
                <p className="text-[13px] leading-5 text-ink-2">
                  Each rule is shown with its acceptance criterion. Mark it
                  &ldquo;Looks right&rdquo; when both are correct.
                </p>
                {counts.open > 0 && (
                  <p className="flex max-w-[680px] items-start gap-1.5 text-[13px] leading-5 text-ink-3">
                    <ExclamationCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-warning-600" aria-hidden="true" {...ICON} />
                    A decision is needed when the approved sources do not define
                    one clear rule. Settle it before approval so AIAE knows
                    exactly what to build and test.
                  </p>
                )}
              </div>

              <div
                className="mt-3 inline-flex max-w-full flex-wrap gap-1 rounded-ctl border border-line-strong bg-surface p-1"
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
                          : "font-medium text-ink-2 hover:border-line hover:bg-n-25 hover:text-ink"
                      }`}
                    >
                      {label}
                      <span className="ml-1.5 text-[12px] text-current opacity-75 tabular-nums">{count}</span>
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
                    decision={decisions.find((question) => question.affects === item.id)}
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
                  <div className="rounded-card border border-dashed border-line-strong bg-surface px-6 py-8 text-center">
                    <p className="text-[15px] leading-6 font-semibold text-ink">Nothing in this lane.</p>
                    <p className="mt-1 text-[13px] leading-5 text-ink-3">
                      Switch the filter to see the rest of the requirements.
                    </p>
                    <button type="button" className="btn btn--secondary btn--sm mt-4" onClick={() => setFilter("all")}>
                      Show all requirements
                    </button>
                  </div>
                )}
              </div>
            </section>

            <div
              id="req-supporting"
              className="scroll-mt-28 overflow-hidden rounded-card border border-line bg-surface [&>details]:border-t-0"
            >
              <SupportingRequirements />
            </div>

            <ApprovalGate
              counts={counts}
              total={counts.total}
              resolved={counts.resolved}
              signoffs={signoffs}
              approved={approved}
              onSign={sign}
              onRequestChanges={onRequestChanges}
              onContinue={onContinue}
            />
          </div>
        </div>
      </article>
    </div>
  );
}

/** One entry in the contents rail: where it goes, and where the requirement stands. */
function RailLink({ id, label, tag, state, active, onGo }) {
  const current = id === active;

  return (
    <li>
      <button
        type="button"
        onClick={() => onGo(id)}
        aria-current={current ? "true" : undefined}
        className={`flex w-full items-start gap-2 rounded-ctl px-2 py-1.5 text-left text-[13px] leading-5 transition-colors duration-150 ${
          current
            ? "bg-blue-25 font-semibold text-blue-800"
            : "text-ink-2 hover:bg-n-100 hover:text-ink"
        }`}
      >
        {tag ? (
          <span className="mt-0.5 shrink-0 font-mono text-[11px] leading-4 text-ink-3 tabular-nums">
            {tag}
          </span>
        ) : null}
        <span className="line-clamp-2 min-w-0 flex-1">{label}</span>
        {state && (
          <span
            aria-label={
              state === "done" ? "Reviewed" : state === "decision" ? "Decision needed" : "Not reviewed"
            }
            className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${
              state === "done"
                ? "bg-success-600"
                : state === "decision"
                  ? "bg-warning-500"
                  : "border border-line-strong"
            }`}
          />
        )}
      </button>
    </li>
  );
}
