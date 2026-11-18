import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftEllipsisIcon,
  ChevronDownIcon,
  DocumentIcon,
  ExclamationTriangleIcon,
  PencilSquareIcon,
  XCircleIcon,
} from "@heroicons/react/24/outline";
import { understanding } from "../../../data/mockData";
import Collapse from "../../../util/Collapse";
import PendingInputs from "./PendingInputs";

const ICON = { strokeWidth: 1.75 };
const READING_LINE_PX = 140;
const JUMP_SETTLE_MS = 900;

const CATEGORY_TONE = {
  Process: "bg-ai-50 text-ai-700",
  Data: "bg-blue-50 text-blue-700",
  Channel: "bg-ai-50 text-ai-700",
  Constraint: "bg-warning-50 text-warning-700",
  Test: "bg-success-50 text-success-700",
};

export default function Understanding({
  system,
  onRequestChanges,
  onEditAnswers,
  onCreatePackage,
}) {
  const topics = understanding.topics;
  const location = useLocation();
  const [open, setOpen] = useState({});
  const [active, setActive] = useState(topics[0]?.id);
  const jumpTimer = useRef(null);
  const conflicts = topics.filter((topic) => topic.conflict);
  const reviewCount = topics.filter((topic) => topic.confidence === "review").length;
  const highCount = topics.length - reviewCount;

  const jumpTo = (id) => {
    setActive(id);

    clearTimeout(jumpTimer.current);
    jumpTimer.current = setTimeout(() => {
      jumpTimer.current = null;
    }, JUMP_SETTLE_MS);

    document
      .getElementById(`u-${id}`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  useEffect(() => () => clearTimeout(jumpTimer.current), []);

  /* Arriving from the Context Package to record an owner: go straight to the list. */
  useEffect(() => {
    if (location.state?.focus !== "pending") return;
    document
      .getElementById("u-pending")
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [location.state]);

  useEffect(() => {
    const updateActive = () => {
      if (jumpTimer.current) return;

      const line = READING_LINE_PX;
      let seen = topics[0]?.id;

      for (const topic of topics) {
        const node = document.getElementById(`u-${topic.id}`);

        if (node && node.getBoundingClientRect().top <= line) {
          seen = topic.id;
        }
      }

      const lastTopic = topics.at(-1);
      const lastNode = lastTopic
        ? document.getElementById(`u-${lastTopic.id}`)
        : null;

      if (
        lastNode &&
        lastNode.getBoundingClientRect().bottom <= window.innerHeight + 4
      ) {
        seen = lastTopic.id;
      }

      setActive((current) => (current === seen ? current : seen));
    };

    updateActive();

    document.addEventListener("scroll", updateActive, {
      capture: true,
      passive: true,
    });
    window.addEventListener("resize", updateActive);

    return () => {
      document.removeEventListener("scroll", updateActive, {
        capture: true,
      });
      window.removeEventListener("resize", updateActive);
    };
  }, [topics]);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <section className="card">
        <header className="flex flex-col gap-5 border-b border-line px-6 py-5 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              AIAE understanding
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              {system.name}
            </h1>
            <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-2">
              {understanding.headline}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-3 lg:flex">
            <HeaderStat label="Topics" value={topics.length} />
            <HeaderStat label="High confidence" value={highCount} />
            <HeaderStat label="Needs review" value={reviewCount} tone="review" />
          </dl>
        </header>

        {conflicts.length > 0 && (
          <p
            role="status"
            className="flex flex-wrap items-center gap-2 border-b border-danger-200 bg-danger-50 px-6 py-3 text-[13px] leading-5 text-danger-700"
          >
            <XCircleIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            <span className="font-semibold">
              {conflicts.length} topic{conflicts.length === 1 ? "" : "s"} need
              {conflicts.length === 1 ? "s" : ""} a decision
            </span>
            <span className="text-danger-700/90">
              — resolve the conflict in the conversation, then return here.
            </span>
          </p>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-[280px_minmax(0,1fr)]">
          <aside
            aria-label="Understanding contents"
            className="border-b border-line bg-n-25 lg:rounded-bl-card lg:border-b-0 lg:border-r"
          >
            <nav
              aria-label="Understanding contents"
              className="px-5 py-5 lg:sticky lg:top-28"
            >
              <p className="eyebrow">Contents</p>

              <ol className="mt-3 grid list-none grid-cols-1 gap-0.5 p-0 sm:grid-cols-2 lg:grid-cols-1">
                {topics.map((topic, index) => {
                  const isActive = topic.id === active;
                  const needsReview = topic.confidence === "review";

                  return (
                    <li key={topic.id}>
                      <button
                        type="button"
                        onClick={() => jumpTo(topic.id)}
                        aria-current={isActive ? "true" : undefined}
                        className={`flex w-full items-start gap-2.5 rounded-ctl px-2 py-2 text-left text-[13px] leading-5 transition-colors duration-150 ${
                          isActive
                            ? "bg-blue-25 font-semibold text-blue-800"
                            : "text-ink-2 hover:bg-n-100 hover:text-ink"
                        }`}
                      >
                        <span
                          className={`grid h-6 w-6 shrink-0 place-items-center rounded-xs text-[12px] leading-none font-semibold tabular-nums ${
                            isActive
                              ? "bg-primary text-on-solid"
                              : "bg-n-100 text-ink-2"
                          }`}
                        >
                          {String(index + 1).padStart(2, "0")}
                        </span>
                        <span className="min-w-0 flex-1">{topic.label}</span>
                        {needsReview && (
                          <span
                            className="mt-1 h-2 w-2 shrink-0 rounded-full bg-warning-500"
                            title="Needs review"
                            aria-label="Needs review"
                          />
                        )}
                      </button>
                    </li>
                  );
                })}
              </ol>

              <button
                type="button"
                onClick={() =>
                  document
                    .getElementById("u-pending")
                    ?.scrollIntoView({ behavior: "smooth", block: "start" })
                }
                className="mt-2 flex w-full items-center gap-2.5 rounded-ctl border-t border-line px-2 pt-3 pb-2 text-left text-[13px] leading-5 text-ink-2 transition-colors duration-150 hover:text-ink"
              >
                <span className="min-w-0 flex-1">Pending inputs and decisions</span>
              </button>

              <div className="mt-4 rounded-ctl border border-line bg-surface px-3 py-2.5">
                <p className="text-[12px] leading-4 font-semibold text-ink">
                  Evidence stays linked.
                </p>
                <p className="mt-1 text-[12px] leading-4 text-ink-3">
                  Open any topic to see the exact source quotations behind it.
                </p>
              </div>
            </nav>
          </aside>

          <ol className="m-0 min-w-0 list-none p-0">
            {topics.map((topic, index) => (
              <Topic
                key={topic.id}
                index={index}
                topic={topic}
                onResolveConflict={onRequestChanges}
                open={Boolean(open[topic.id])}
                onToggle={() =>
                  setOpen((current) => ({
                    ...current,
                    [topic.id]: !current[topic.id],
                  }))
                }
              />
            ))}
          </ol>
        </div>

        <PendingInputs system={system} topics={topics} />

        <footer className="flex flex-col gap-3 rounded-b-card border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between lg:rounded-bl-none lg:rounded-br-card">
          <div className="min-w-0">
            <p className="text-[13px] leading-5 font-semibold text-ink">
              Review this understanding.
            </p>
            <p className="mt-0.5 max-w-[420px] text-[13px] leading-5 text-ink-3">
              This is AIAE's evidence review. Create the Context Package to
              freeze the accepted scope, sources, journey and assumptions.
            </p>

            {onEditAnswers && (
              <button
                type="button"
                onClick={onEditAnswers}
                className="mt-1.5 inline-flex items-center gap-1.5 rounded-ctl text-[13px] leading-5 font-medium text-blue-700 underline-offset-2 hover:text-blue-800 hover:underline"
              >
                <PencilSquareIcon
                  className="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Edit clarification answers
              </button>
            )}
          </div>

          <div className="flex shrink-0 gap-2 max-sm:flex-col sm:items-end">
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary max-sm:w-full"
            >
              <ChatBubbleLeftEllipsisIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Request changes
            </button>

            <button
              type="button"
              onClick={onCreatePackage}
              className="btn btn--primary max-sm:w-full"
            >
              Create Context Package
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        </footer>
      </section>
    </div>
  );
}

/** One statement, with its sources and the evidence behind them. */
function Topic({ topic, index, open, onToggle, onResolveConflict }) {
  const needsReview = topic.confidence === "review";
  const id = `u-${topic.id}`;

  return (
    <li
      id={id}
      className="scroll-mt-28 border-b border-line px-5 py-5 last:border-b-0 sm:px-6"
    >
      <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-3">
        <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-blue-50 text-[12px] leading-none font-semibold text-blue-700 tabular-nums">
          {String(index + 1).padStart(2, "0")}
        </span>

        <div className="min-w-0">
          <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
            <div className="min-w-0">
              <span
                className={`inline-block rounded-xs px-1.5 py-0.5 text-[11px] leading-4 font-semibold tracking-[0.04em] uppercase ${
                  CATEGORY_TONE[topic.category] ?? CATEGORY_TONE.Process
                }`}
              >
                {topic.category}
              </span>
              <h2
                id={`${id}-title`}
                className="mt-1.5 text-[16px] leading-6 font-semibold text-ink"
              >
                {topic.label}
              </h2>
            </div>

            <span
              className={`inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] leading-4 font-semibold ${
                needsReview
                  ? "bg-warning-50 text-warning-700"
                  : "bg-success-50 text-success-700"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${
                  needsReview ? "bg-warning-500" : "bg-success-600"
                }`}
              />
              {needsReview ? "Needs review" : "High confidence"}
            </span>
          </div>

          <p className="mt-3 max-w-[760px] text-[15px] leading-7 font-medium text-ink">
            {topic.statement}
          </p>

          {topic.sources.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 rounded-ctl border border-line bg-n-25 px-2.5 py-2">
              <span className="eyebrow shrink-0">Sources</span>
              <ul className="flex min-w-0 flex-wrap gap-2">
                {topic.sources.map((source) => (
                  <li key={source}>
                    <SourceChip source={source} />
                  </li>
                ))}
              </ul>
            </div>
          )}

          {topic.conflict && (
            <div className="mt-3 flex flex-wrap items-center gap-3 rounded-ctl border border-warning-200 bg-warning-50 px-3.5 py-3 sm:flex-nowrap">
              <ExclamationTriangleIcon
                className="h-5 w-5 shrink-0 text-warning-600"
                aria-hidden="true"
                {...ICON}
              />
              <div className="min-w-0 flex-1">
                <span className="block text-[13px] leading-5 font-semibold text-warning-700">
                  {topic.conflict.title}
                </span>
                <span className="mt-0.5 block text-[13px] leading-5 text-ink-2">
                  {topic.conflict.detail}
                </span>
              </div>
              {onResolveConflict && (
                <button
                  type="button"
                  onClick={onResolveConflict}
                  className="btn btn--secondary shrink-0 max-sm:w-full"
                >
                  <ChatBubbleLeftEllipsisIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Resolve Conflict
                </button>
              )}
            </div>
          )}

          <button
            type="button"
            onClick={onToggle}
            aria-expanded={open}
            className="btn btn--secondary mt-3 h-8 px-3 text-[12px]"
          >
            <ChevronDownIcon
              className={`h-3.5 w-3.5 shrink-0 transition-transform duration-150 ${
                open ? "rotate-180" : ""
              }`}
              aria-hidden="true"
              {...ICON}
            />
            {open ? "Hide" : "Show"} evidence ({topic.evidence.length})
          </button>

          <Collapse open={open}>
            <ul className="m-0 mt-3 flex list-none flex-col gap-2 p-0">
              {topic.evidence.map((item) => (
                <li
                  key={item.quote}
                  className="rounded-ctl border border-line bg-n-25 px-4 py-3"
                >
                  <p className="border-l-2 border-ai-200 pl-3 text-[13px] leading-6 text-ink-2">
                    “{item.quote}”
                  </p>

                  <div className="mt-2 flex flex-wrap items-center gap-2 pl-3">
                    <SourceChip source={item.source} />

                    {item.conflict && (
                      <span className="tag" data-tone="danger">
                        Conflict
                      </span>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          </Collapse>
        </div>
      </div>
    </li>
  );
}

function HeaderStat({ label, value, tone }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[92px]">
      <dt className="eyebrow">{label}</dt>
      <dd
        className={`mt-1 text-[15px] leading-5 font-semibold tabular-nums ${
          tone === "review" && Number(value) > 0 ? "text-warning-700" : "text-ink"
        }`}
      >
        {value}
      </dd>
    </div>
  );
}

/** Where a statement or a quotation came from. */
function SourceChip({ source }) {
  return (
    <span className="inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800">
      <DocumentIcon
        className="h-3.5 w-3.5 shrink-0 text-blue-600"
        aria-hidden="true"
        {...ICON}
      />
      {source}
    </span>
  );
}
