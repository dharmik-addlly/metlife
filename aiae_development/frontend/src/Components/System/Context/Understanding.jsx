import { useState } from "react";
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

const ICON = { strokeWidth: 1.75 };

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
  const [open, setOpen] = useState({});
  const conflicts = understanding.topics.filter((topic) => topic.conflict);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-4">
      <section className="card overflow-hidden">
        <header className="px-6 py-5">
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

        <ol className="m-0 list-none p-0">
          {understanding.topics.map((topic) => (
            <Topic
              key={topic.id}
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

        <footer className="flex flex-col gap-3 border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between">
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

          <div className="flex shrink-0 gap-2 sm:items-end">
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary"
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
              className="btn btn--primary"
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
function Topic({ topic, open, onToggle, onResolveConflict }) {
  const needsReview = topic.confidence === "review";

  return (
    <li className="border-b border-line px-6 py-5 last:border-b-0">
      <div className="flex flex-col gap-3 sm:flex-row sm:gap-6">
        <div className="shrink-0 sm:w-[170px]">
          <span
            className={`inline-block rounded-xs px-1.5 py-0.5 text-[11px] leading-4 font-semibold tracking-[0.04em] uppercase ${
              CATEGORY_TONE[topic.category] ?? CATEGORY_TONE.Process
            }`}
          >
            {topic.category}
          </span>
          <p className="mt-1.5 text-[13px] leading-5 font-semibold text-ink">
            {topic.label}
          </p>
        </div>

        <div className="min-w-0 flex-1">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[12px] leading-4 font-semibold ${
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

          <p className="mt-2 text-[14px] leading-6 text-ink-2">
            {topic.statement}
          </p>

          {topic.sources.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-2">
              {topic.sources.map((source) => (
                <li key={source}>
                  <SourceChip source={source} />
                </li>
              ))}
            </ul>
          )}

          {topic.conflict && (
            <div className="mt-3 flex flex-wrap items-center gap-3 rounded-ctl border border-warning-200 bg-warning-50 px-3.5 py-3 sm:flex-nowrap">
              <ExclamationTriangleIcon
                className="h-4 w-4 shrink-0 text-warning-600"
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
                  className="btn btn--secondary shrink-0"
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
            <ul className="mt-3 overflow-hidden rounded-ctl border border-line">
              {topic.evidence.map((item) => (
                <li
                  key={item.quote}
                  className="border-b border-line px-4 py-3 last:border-b-0"
                >
                  <p className="text-[13px] leading-5 text-ink-2">
                    “{item.quote}”
                  </p>

                  <div className="mt-2 flex flex-wrap items-center gap-2">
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
