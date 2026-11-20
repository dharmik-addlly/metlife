import { useState } from "react";
import {
  ArrowsRightLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  ClipboardDocumentCheckIcon,
  DocumentDuplicateIcon,
  EllipsisHorizontalIcon,
  ExclamationCircleIcon,
  PencilSquareIcon,
  SparklesIcon,
  TrashIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../../util/Dropdown";
import Dialog from "../../../util/Dialog";
import { requirementDetails } from "../../../data/mockData";
import { isReviewed } from "./useRequirementState";
import wordDiff, { changedFields } from "./wordDiff";

const ICON = { strokeWidth: 1.75 };

const STATUS_RULE = {
  done: "bg-success-600",
  changed: "bg-warning-500",
  drafted: "bg-line-strong",
};

/** Which colour the leading rule takes, which follows where the requirement stands. */
const ruleForStatus = (item) => {
  if (isReviewed(item)) return STATUS_RULE.done;
  if (item.status === "changed") return STATUS_RULE.changed;
  return STATUS_RULE.drafted;
};

/** What the header chip says, which follows where the requirement stands. */
function StatusChip({ item }) {
  if (item.status === "reviewed") {
    return (
      <span className="tag" data-tone="success">
        Reviewed
      </span>
    );
  }

  if (item.status === "changed") {
    return item.pendingReview ? (
      <span className="tag" data-tone="ai">
        Revised by AIAE
      </span>
    ) : (
      <span className="tag" data-tone="warning">
        Changed
      </span>
    );
  }

  return (
    <span className="tag" data-tone="ai">
      Drafted
    </span>
  );
}

/** One labelled piece of a requirement: the rule, or why it matters. */
function Detail({ label, children, icon: Icon }) {
  return (
    <div className="mt-3 first:mt-0">
      <span className="flex items-center gap-1.5 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
        {Icon && (
          <Icon
            className="h-3.5 w-3.5 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
        )}
        {label}
      </span>
      <div className="mt-1 text-[14px] leading-6 text-ink">{children}</div>
    </div>
  );
}

function SourceChips({ sources }) {
  if (!sources?.length) return null;

  return (
    <ul className="flex flex-wrap gap-1.5">
      {sources.map((source) => (
        <li key={source}>
          <span className="inline-flex items-center gap-1.5 rounded-xs bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800">
            <DocumentDuplicateIcon
              className="h-3.5 w-3.5 shrink-0 text-blue-600"
              aria-hidden="true"
              {...ICON}
            />
            {source}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** The rules a requirement depends on, and the sentence explaining why. */
function Dependencies({ item, requirements }) {
  const names = item.dependencies
    .map((id) => requirements.find((entry) => entry.id === id))
    .filter(Boolean);

  return (
    <div className="mt-3 flex flex-wrap items-start gap-x-6 gap-y-1">
      <span className="flex h-6 items-center gap-1.5 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
        <ArrowsRightLeftIcon
          className="h-3.5 w-3.5 shrink-0 text-ink-3"
          aria-hidden="true"
          {...ICON}
        />
        Needs first
      </span>

      <div className="min-w-0 flex-[1_1_14rem]">
        {names.length ? (
          <ul className="flex flex-wrap gap-1.5">
            {names.map((name) => (
              <li key={name.id}>
                <a
                  href={`#requirement-${name.id}`}
                  title={name.title}
                  className="inline-flex items-center rounded-xs bg-n-100 px-2 py-1 max-md:py-2.5 pointer-coarse:py-2.5 text-[12px] leading-4 font-medium text-ink-2 transition-colors duration-150 hover:bg-n-200 hover:text-ink"
                >
                  {name.id}
                </a>
              </li>
            ))}
          </ul>
        ) : (
          <span className="block text-[13px] leading-6 text-ink-3">
            No earlier requirement
          </span>
        )}

        <p className="mt-1 text-[13px] leading-5 text-ink-3">
          {!names.length
            ? "This requirement can run without another requirement being completed first."
            : names.length === 1
              ? "This requirement provides the data or rule needed before this one can run."
              : "These requirements provide the data or rule needed before this one can run."}
        </p>
      </div>
    </div>
  );
}

function DecisionBlock({ decision, onOpenChat }) {
  const answered = decision.status === "answered";

  return (
    <div
      className={`mt-3 flex flex-wrap items-start gap-3 rounded-ctl border px-3.5 py-3 ${
        answered
          ? "border-success-200 bg-success-50"
          : "border-warning-200 bg-warning-50"
      }`}
    >
      {answered ? (
        <CheckCircleIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
          aria-hidden="true"
          {...ICON}
        />
      ) : (
        <ExclamationCircleIcon
          className="mt-0.5 h-4 w-4 shrink-0 text-warning-600"
          aria-hidden="true"
          {...ICON}
        />
      )}

      <div className="min-w-0 flex-[1_1_14rem]">
        <span
          className={`block text-[12px] leading-4 font-semibold tracking-[0.04em] uppercase ${
            answered ? "text-success-700" : "text-warning-700"
          }`}
        >
          {answered ? "Decision confirmed" : "Decision needed: the rule is unclear"}
        </span>

        <p className="mt-1 text-[14px] leading-6 font-medium text-ink">
          {decision.text}
        </p>

        {answered && (
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            <strong className="font-semibold text-ink">Selected rule:</strong>{" "}
            {decision.answerLabel}
          </p>
        )}

        <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">Why it is unclear:</strong>{" "}
          {decision.why}
        </p>
        <p className="mt-1 text-[13px] leading-5 text-ink-2">
          <strong className="font-semibold text-ink">What this affects:</strong>{" "}
          {decision.impact}
        </p>
      </div>

      {!answered && (
        <button
          type="button"
          onClick={onOpenChat}
          className="btn btn--secondary btn--sm shrink-0"
        >
          <ChatBubbleLeftRightIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Make this decision
        </button>
      )}
    </div>
  );
}

/** Renders a before/after comparison, marking only the words that differ. */
function Diff({ before, after }) {
  const fields = changedFields(before, after);

  if (!fields.length) {
    return (
      <p className="flex items-center gap-1.5 text-[13px] leading-5 text-ink-3">
        <CheckIcon
          className="h-3.5 w-3.5 shrink-0 text-success-600"
          aria-hidden="true"
          {...ICON}
        />
        No changes yet.
      </p>
    );
  }

  return (
    <dl className="flex flex-col gap-2.5">
      {fields.map(({ key, label }) => (
        <div key={key}>
          <dt className="text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
            {label}
          </dt>
          <dd className="mt-1 text-[13px] leading-6 text-ink">
            {wordDiff(before[key], after[key]).map((part, index) => {
              if (part.kind === "removed") {
                return (
                  <del
                    key={index}
                    className="rounded-xs bg-danger-50 text-danger-700 line-through decoration-danger-600"
                  >
                    {part.text}
                  </del>
                );
              }

              if (part.kind === "added") {
                return (
                  <ins
                    key={index}
                    className="rounded-xs bg-success-50 text-success-700 no-underline"
                  >
                    {part.text}
                  </ins>
                );
              }

              return <span key={index}>{part.text}</span>;
            })}
          </dd>
        </div>
      ))}
    </dl>
  );
}

/** Editing a requirement in place, with the change shown as it is typed. */
function RequirementEditor({ item, onSave, onCancel }) {
  const [draft, setDraft] = useState({
    title: item.title,
    statement: item.statement,
    acceptance: item.acceptance,
  });
  const [rewritten, setRewritten] = useState(false);

  const change = (field) => (event) =>
    setDraft((current) => ({ ...current, [field]: event.target.value }));

  const rewrite = () => {
    setDraft({
      title: item.rewrite.title ?? item.title,
      statement: item.rewrite.statement ?? item.statement,
      acceptance: item.rewrite.acceptance ?? item.acceptance,
    });
    setRewritten(true);
  };

  const submit = (event) => {
    event.preventDefault();

    if (!draft.title.trim() || !draft.statement.trim() || !draft.acceptance.trim()) {
      return;
    }

    onSave({
      title: draft.title.trim(),
      statement: draft.statement.trim(),
      acceptance: draft.acceptance.trim(),
    });
  };

  return (
    <form className="mt-4 flex flex-col gap-3.5" onSubmit={submit}>
      {rewritten && (
        <p className="rounded-ctl border border-ai-200 bg-ai-50 px-3.5 py-2.5 text-[13px] leading-5 text-ai-700">
          <strong className="font-semibold">Rewritten by AIAE</strong> — plainer
          wording with the same meaning. Check it before you save.
        </p>
      )}

      <label className="flex flex-col gap-1.5">
        <span className="text-[13px] leading-5 font-medium text-ink">Title</span>
        <input
          type="text"
          value={draft.title}
          onChange={change("title")}
          className="field"
        />
      </label>

      <label className="flex flex-col gap-1.5">
        <span className="text-[13px] leading-5 font-medium text-ink">
          Requirement
        </span>
        <textarea
          rows={3}
          value={draft.statement}
          onChange={change("statement")}
          className="field min-h-[80px] resize-y"
        />
      </label>

      <label className="flex flex-col gap-1.5">
        <span className="text-[13px] leading-5 font-medium text-ink">
          Acceptance check
        </span>
        <textarea
          rows={2}
          value={draft.acceptance}
          onChange={change("acceptance")}
          className="field min-h-[60px] resize-y"
        />
        <span className="text-[12px] leading-4 text-ink-3">
          Something a tester can prove with lead records.
        </span>
      </label>

      <div className="rounded-ctl border border-line bg-n-25 px-3.5 py-3">
        <span className="flex items-center gap-1.5 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
          <ArrowsRightLeftIcon
            className="h-3.5 w-3.5 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
          Before and after
        </span>
        <div className="mt-2">
          <Diff
            before={{
              title: item.title,
              statement: item.statement,
              acceptance: item.acceptance,
            }}
            after={draft}
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={rewrite}
          className="btn btn--ai btn--sm"
        >
          <SparklesIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Ask AIAE to rewrite
        </button>

        <span className="flex-1" />

        <button
          type="button"
          onClick={onCancel}
          className="btn btn--ghost btn--sm"
        >
          Cancel
        </button>
        <button type="submit" className="btn btn--primary btn--sm">
          <CheckIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Save change
        </button>
      </div>
    </form>
  );
}

/**
 * One requirement: what AIAE drafted, why it matters, how it is proved, what it
 * depends on and any rule still waiting on a decision.
 */
export default function RequirementCard({
  item,
  requirements,
  decision,
  locked,
  onReview,
  onUnreview,
  onSaveEdit,
  onMakeDecision,
  onDuplicate,
  onRemove,
}) {
  const [editing, setEditing] = useState(false);
  const [compareOpen, setCompareOpen] = useState(false);
  const [removeOpen, setRemoveOpen] = useState(false);
  const reviewed = isReviewed(item);
  const extras = requirementDetails.itemExtras?.[item.id];

  const menuItems = [
    {
      id: "duplicate",
      label: "Duplicate",
      icon: DocumentDuplicateIcon,
      onSelect: onDuplicate,
    },
    {
      id: "remove",
      label: "Remove",
      icon: TrashIcon,
      onSelect: () => setRemoveOpen(true),
    },
  ];

  return (
    <article
      id={`requirement-${item.id}`}
      aria-labelledby={`requirement-${item.id}-title`}
      className="relative flex scroll-mt-20 flex-col rounded-card border border-line bg-surface transition-all duration-150 hover:-translate-y-0.5 hover:border-line-strong hover:shadow-md md:scroll-mt-48"
    >
      {/* A short rule down the leading edge says where the requirement stands. */}
      <span
        aria-hidden="true"
        className={`absolute inset-y-0 left-0 w-1 rounded-l-card ${ruleForStatus(item)}`}
      />
      <header className="flex flex-wrap items-start gap-x-3 gap-y-2 rounded-t-card border-b border-line bg-n-25/70 px-5 py-4 sm:px-6">
        <span className="mt-0.5 rounded-sm border border-line bg-surface px-2 py-1 font-mono text-[11px] leading-4 font-semibold text-ink-2 tabular-nums">
          {item.id}
        </span>
        <h3
          id={`requirement-${item.id}-title`}
          className="order-last min-w-0 basis-full text-[17px] leading-6 font-semibold text-ink sm:order-none sm:basis-0 sm:flex-1"
        >
          {item.title}
        </h3>

        <span className="ml-auto sm:ml-0">
          <StatusChip item={item} />
        </span>

        {!locked && (
          <Dropdown
            iconOnly
            align="end"
            className="icon-btn"
            icon={() => (
              <EllipsisHorizontalIcon
                className="h-5 w-5"
                aria-hidden="true"
                {...ICON}
              />
            )}
            ariaLabel={`More actions for ${item.id}`}
            items={menuItems}
          />
        )}
      </header>

      <div className="px-5 pb-4 sm:px-6">
        {editing ? (
          <RequirementEditor
            item={item}
            onCancel={() => setEditing(false)}
            onSave={(fields) => {
              onSaveEdit(item.id, fields);
              setEditing(false);
            }}
          />
        ) : (
          <>
            {/* The rule and the check that proves it, side by side: agreeing a
                requirement means agreeing both. */}
            <div className="grid gap-4 pt-1 lg:grid-cols-2">
              <div className="min-w-0">
                <Detail label="Requirement">
                  <p className="text-[15px] leading-6 font-medium">{item.statement}</p>
                </Detail>
                <Detail label="Why it matters">
                  <p className="text-[13px] leading-5 text-ink-2">{item.businessReason}</p>
                </Detail>
              </div>

              <div className="min-w-0 rounded-ctl border border-blue-100 bg-blue-25 px-4 py-3">
                <span className="flex items-center gap-1.5 text-[12px] leading-4 font-semibold tracking-[0.04em] text-blue-800 uppercase">
                  <ClipboardDocumentCheckIcon
                    className="h-4 w-4 shrink-0 text-primary"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Acceptance criterion
                </span>
                <p className="mt-1.5 text-[14px] leading-6 text-ink">
                  {item.acceptance}
                </p>
                <p className="mt-1 text-[12px] leading-4 text-ink-3">
                  How a tester proves this requirement.
                </p>
              </div>
            </div>

            {extras && (
              <dl className="mt-3 flex flex-wrap gap-x-6 gap-y-1.5 text-[13px] leading-5">
                <div className="flex items-baseline gap-1.5">
                  <dt className="text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
                    Priority
                  </dt>
                  <dd className="m-0 font-semibold text-ink">{extras.priority}</dd>
                </div>
                <div className="flex min-w-0 items-baseline gap-1.5">
                  <dt className="shrink-0 text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
                    Leaves out
                  </dt>
                  <dd className="m-0 text-ink-2">{extras.exclusions}</dd>
                </div>
              </dl>
            )}

            <Dependencies item={item} requirements={requirements} />

            {decision && (
              <DecisionBlock
                decision={decision}
                onOpenChat={() => onMakeDecision(decision)}
              />
            )}

            {item.revisionNote && (
              <p className="mt-3 flex items-start gap-1.5 text-[13px] leading-5 text-ai-700">
                <SparklesIcon
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ai-600"
                  aria-hidden="true"
                  {...ICON}
                />
                {item.revisionNote}
              </p>
            )}

            {item.notes.map((note) => (
              <p
                key={note.questionId}
                className="mt-2 flex items-start gap-1.5 text-[13px] leading-5 text-ink-2"
              >
                <ChatBubbleLeftRightIcon
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-3"
                  aria-hidden="true"
                  {...ICON}
                />
                <span>
                  From your answer:{" "}
                  <strong className="font-semibold text-ink">{note.text}</strong>
                </span>
              </p>
            ))}

            {item.origin === "copy" && (
              <span className="tag mt-3" data-tone="info">
                Copy
              </span>
            )}
          </>
        )}

        <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-line pt-3">
          <SourceChips sources={item.cites} />
        </div>
      </div>

      {!editing && !locked && (
        <footer className="flex flex-wrap items-center gap-x-1 gap-y-1 rounded-b-card border-t border-line bg-n-25 px-5 py-3 sm:gap-x-2 sm:px-6 max-sm:[&_.btn]:px-2.5">
          {reviewed ? (
            <>
              <span className="flex items-center gap-1.5 text-[13px] leading-5 font-semibold text-success-700">
                <CheckCircleIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {item.status === "changed" ? "Changed by you" : "Reviewed"}
              </span>
              <button
                type="button"
                onClick={() => onUnreview(item.id)}
                className="btn btn--ghost btn--sm"
              >
                Undo
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={() => onReview(item.id)}
              className="btn btn--secondary btn--sm"
            >
              <CheckIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Looks right
            </button>
          )}

          <button
            type="button"
            onClick={() => setEditing(true)}
            className="btn btn--ghost btn--sm"
          >
            <PencilSquareIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Suggest a change
          </button>

          {item.revisedFrom && (
            <button
              type="button"
              onClick={() => setCompareOpen(true)}
              className="btn btn--ghost btn--sm"
            >
              <ArrowsRightLeftIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Compare
            </button>
          )}
        </footer>
      )}

      {compareOpen && (
        <Dialog
          title={`${item.id} · what changed`}
          description="Removed words are struck through; new words are underlined."
          onClose={() => setCompareOpen(false)}
          footer={
            <button
              type="button"
              onClick={() => setCompareOpen(false)}
              className="btn btn--primary"
            >
              <XMarkIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Close
            </button>
          }
        >
          <Diff
            before={item.revisedFrom}
            after={{
              title: item.title,
              statement: item.statement,
              acceptance: item.acceptance,
            }}
          />
        </Dialog>
      )}

      {removeOpen && (
        <Dialog
          title={`Remove ${item.id}?`}
          description={`"${item.title}" will no longer be part of this lead nurturing system. It stops counting toward approval.`}
          onClose={() => setRemoveOpen(false)}
          footer={
            <>
              <button
                type="button"
                onClick={() => setRemoveOpen(false)}
                className="btn btn--ghost"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => {
                  onRemove(item.id);
                  setRemoveOpen(false);
                }}
                className="btn btn--danger"
              >
                <TrashIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Remove requirement
              </button>
            </>
          }
        >
          <p className="text-[14px] leading-6 text-ink-2">
            AIAE keeps the rest of the requirements as they are.
          </p>
        </Dialog>
      )}
    </article>
  );
}
