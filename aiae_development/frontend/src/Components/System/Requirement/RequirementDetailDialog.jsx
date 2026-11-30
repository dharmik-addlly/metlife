import { useState } from "react";
import {
  ArrowsRightLeftIcon,
  ChatBubbleLeftRightIcon,
  CheckCircleIcon,
  CheckIcon,
  DocumentDuplicateIcon,
  ExclamationCircleIcon,
  PencilSquareIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Dialog from "../../../util/Dialog";
import { currentUser, requirementDetails } from "../../../data/mockData";
import { isReviewed } from "./useRequirementState";
import wordDiff, { changedFields } from "./wordDiff";

const ICON = { strokeWidth: 1.75 };

/** The same tone language as the rest of the app, used on a requirement tile. */
function StatusChip({ item }) {
  if (item.status === "reviewed") {
    return <span className="tag" data-tone="success">Reviewed</span>;
  }

  if (item.status === "changed") {
    return item.pendingReview ? (
      <span className="tag" data-tone="ai">Revised by AIAE</span>
    ) : (
      <span className="tag" data-tone="warning">Changed</span>
    );
  }

  return <span className="tag" data-tone="ai">Drafted</span>;
}

function Detail({ label, children }) {
  return (
    <div className="mt-4 first:mt-0">
      <h3 className="text-[12px] leading-4 font-semibold tracking-[0.04em] text-ink-3 uppercase">
        {label}
      </h3>
      <div className="mt-1.5 text-[14px] leading-6 text-ink">{children}</div>
    </div>
  );
}

function SourceChips({ sources }) {
  if (!sources?.length) return null;

  return (
    <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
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

function Dependencies({ item, requirements, onGoto }) {
  const names = item.dependencies
    ?.map((id) => requirements.find((entry) => entry.id === id))
    .filter(Boolean);

  if (!names?.length) {
    return (
      <p className="mt-1.5 text-[13px] leading-5 text-ink-3">
        No earlier requirement.
      </p>
    );
  }

  return (
    <ul className="m-0 mt-1.5 flex list-none flex-wrap gap-1.5 p-0">
      {names.map((name) => (
        <li key={name.id}>
          <button
            type="button"
            onClick={() => onGoto(name.id)}
            title={name.title}
            className="inline-flex items-center rounded-xs bg-n-100 px-2 py-1 text-[12px] leading-4 font-medium text-ink-2 transition-colors duration-150 hover:bg-n-200 hover:text-ink"
          >
            {name.id}
          </button>
        </li>
      ))}
    </ul>
  );
}

function DecisionBlock({ decision, onOpenChat }) {
  if (!decision) return null;

  const answered = decision.status === "answered";

  return (
    <div
      className={`mt-4 flex flex-wrap items-start gap-3 rounded-ctl border px-4 py-3 ${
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

      <div className="min-w-0 flex-[1_1_16rem]">
        <p
          className={`m-0 text-[12px] leading-4 font-semibold tracking-[0.04em] uppercase ${
            answered ? "text-success-700" : "text-warning-700"
          }`}
        >
          {answered ? "Decision confirmed" : "Decision needed: the rule is unclear"}
        </p>
        <p className="mt-1 text-[14px] leading-6 font-medium text-ink">
          {decision.text}
        </p>
        {answered && (
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            <strong className="font-semibold text-ink">Selected rule:</strong>{" "}
            {decision.answerLabel}
          </p>
        )}
        {decision.why && (
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
            <strong className="font-semibold text-ink">Why it is unclear:</strong>{" "}
            {decision.why}
          </p>
        )}
        {decision.impact && (
          <p className="mt-1 text-[13px] leading-5 text-ink-2">
            <strong className="font-semibold text-ink">What this affects:</strong>{" "}
            {decision.impact}
          </p>
        )}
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

/** Word-level comparison used by both the editor and the compare dialog. */
export function RequirementDiff({ before, after }) {
  const fields = changedFields(before, after);

  if (!fields.length) {
    return (
      <p className="m-0 flex items-center gap-1.5 text-[13px] leading-5 text-ink-3">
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
    <dl className="m-0 flex flex-col gap-2.5">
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
      title: item.rewrite?.title ?? item.title,
      statement: item.rewrite?.statement ?? item.statement,
      acceptance: item.rewrite?.acceptance ?? item.acceptance,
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
        <p className="m-0 rounded-ctl border border-ai-200 bg-ai-50 px-3.5 py-2.5 text-[13px] leading-5 text-ai-700">
          <strong className="font-semibold">Local rewrite preview</strong> — a
          reference wording or simple local rewrite is shown. Check the meaning
          before you save.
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
          Description
        </span>
        <textarea
          rows={4}
          value={draft.statement}
          onChange={change("statement")}
          className="field min-h-[100px] resize-y"
        />
      </label>

      <label className="flex flex-col gap-1.5">
        <span className="text-[13px] leading-5 font-medium text-ink">
          Acceptance criteria
        </span>
        <textarea
          rows={3}
          value={draft.acceptance}
          onChange={change("acceptance")}
          className="field min-h-[76px] resize-y"
        />
        <span className="text-[12px] leading-4 text-ink-3">
          Write one testable outcome per line.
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
          <RequirementDiff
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
        <button type="button" onClick={rewrite} className="btn btn--ai btn--sm">
          <SparklesIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          Ask AIAE to rewrite
        </button>

        <span className="flex-1" />

        <button type="button" onClick={onCancel} className="btn btn--ghost btn--sm">
          Cancel
        </button>
        <button type="submit" className="btn btn--primary btn--sm">
          <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          Save change
        </button>
      </div>
    </form>
  );
}

function EvidenceSection({ item, onSave }) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(
    item.evidence ?? {
      owner: currentUser.name,
      sourceRecords: "",
      pendingOwner: "",
      nextAction: "",
    },
  );

  const sources = String(draft.sourceRecords ?? "")
    .split(",")
    .map((source) => source.trim())
    .filter(Boolean);

  const change = (field) => (event) =>
    setDraft((current) => ({ ...current, [field]: event.target.value }));

  return (
    <details className="group mt-5 rounded-ctl border border-line bg-n-25">
      <summary className="flex cursor-pointer list-none flex-wrap items-center gap-2 px-4 py-3 text-[13px] leading-5 font-medium text-ink">
        Sources and ownership
        <span className="text-ink-3">
          · {draft.owner || "Not recorded"} · {sources.length ? `${sources.length} sources` : "No source linked"}
        </span>
      </summary>

      <div className="border-t border-line px-4 py-4">
        {!editing ? (
          <>
            <p className="m-0 text-[13px] leading-5 text-ink-2">
              Owner: <strong className="font-semibold text-ink">{draft.owner || "Not recorded"}</strong>
              {" · "}Recorded source links:{" "}
              <strong className="font-semibold text-ink">
                {sources.length ? sources.join(", ") : "None"}
              </strong>
            </p>
            <button
              type="button"
              onClick={() => setEditing(true)}
              className="btn btn--ghost btn--sm mt-3"
            >
              Edit owner and evidence
            </button>
          </>
        ) : (
          <form
            className="flex flex-col gap-3"
            onSubmit={(event) => {
              event.preventDefault();
              onSave(item.id, draft);
              setEditing(false);
            }}
          >
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] leading-5 font-medium text-ink">
                Requirement owner
              </span>
              <input
                type="text"
                value={draft.owner}
                onChange={change("owner")}
                className="field"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] leading-5 font-medium text-ink">
                Actual approved source records
              </span>
              <input
                type="text"
                value={draft.sourceRecords}
                onChange={change("sourceRecords")}
                className="field"
                placeholder="Separate links with commas"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] leading-5 font-medium text-ink">
                Pending input owner
              </span>
              <input
                type="text"
                value={draft.pendingOwner}
                onChange={change("pendingOwner")}
                className="field"
              />
            </label>
            <label className="flex flex-col gap-1.5">
              <span className="text-[13px] leading-5 font-medium text-ink">
                Next action if source or owner is missing
              </span>
              <textarea
                rows={2}
                value={draft.nextAction}
                onChange={change("nextAction")}
                className="field min-h-[60px] resize-y"
              />
            </label>
            <div>
              <button type="submit" className="btn btn--primary btn--sm">
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Save owner and evidence
              </button>
            </div>
          </form>
        )}
      </div>
    </details>
  );
}

/**
 * The prototype's centred requirement dialog, rebuilt with the app's card,
 * tag, banner and button language.
 */
export default function RequirementDetailDialog({
  item,
  requirements,
  decision,
  locked,
  version,
  onClose,
  onReview,
  onUnreview,
  onSaveEdit,
  onMakeDecision,
  onRequestChanges,
  onCompare,
  onSaveEvidence,
  onGoto,
}) {
  const [editing, setEditing] = useState(false);
  const reviewed = isReviewed(item);
  const extras = requirementDetails.itemExtras?.[item.id];
  const type = item.type ?? "Functional";
  const priority = item.priority ?? extras?.priority ?? "Must";
  const exclusions = item.exclusions ?? extras?.exclusions;
  const criteria = String(item.acceptance ?? "")
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean);

  return (
    <Dialog
      title={`${item.id} · ${item.title}`}
      description={`Requirements · Version ${version}`}
      wide
      fit
      onClose={onClose}
      footer={
        locked ? (
          <button type="button" onClick={onClose} className="btn btn--ghost">
            Close
          </button>
        ) : (
          <>
            <button
              type="button"
              onClick={onRequestChanges}
              className="btn btn--secondary"
            >
              Request changes
            </button>
            <button type="button" onClick={onClose} className="btn btn--ghost">
              Close
            </button>
          </>
        )
      }
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="tag" data-tone="info">{type}</span>
        <span className="tag" data-tone="info">{priority}</span>
        <StatusChip item={item} />

        {!locked && !editing && (
          <>
            <span className="flex-1" />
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
              Edit requirement
            </button>
            {reviewed ? (
              <button
                type="button"
                onClick={() => onUnreview(item.id)}
                className="btn btn--secondary btn--sm"
              >
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Reviewed · Undo
              </button>
            ) : (
              <button
                type="button"
                onClick={() => onReview(item.id)}
                className="btn btn--secondary btn--sm"
              >
                <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
                Mark reviewed
              </button>
            )}
            {item.revisedFrom && (
              <button
                type="button"
                onClick={() => onCompare(item.id)}
                className="btn btn--ghost btn--sm"
              >
                <ArrowsRightLeftIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Compare changes
              </button>
            )}
          </>
        )}
      </div>

      {editing ? (
        <RequirementEditor
          item={item}
          onSave={(fields) => {
            onSaveEdit(item.id, fields);
            setEditing(false);
          }}
          onCancel={() => setEditing(false)}
        />
      ) : (
        <>
          <Detail label="Description">
            <p className="m-0 font-medium text-ink">{item.statement}</p>
            {item.businessReason && (
              <p className="mt-1 text-[13px] leading-5 text-ink-2">
                {item.businessReason}
              </p>
            )}
          </Detail>

          <Detail label="Acceptance criteria">
            <ol className="m-0 flex list-decimal flex-col gap-1.5 pl-5 marker:font-semibold marker:text-primary">
              {criteria.map((criterion, index) => (
                <li key={index} className="pl-1 text-[14px] leading-6 text-ink">
                  {criterion}
                </li>
              ))}
            </ol>
          </Detail>

          {exclusions && (
            <Detail label="Out of scope">
              {Array.isArray(exclusions) ? (
                <ul className="m-0 flex list-none flex-col gap-1 p-0">
                  {exclusions.map((exclusion) => (
                    <li key={exclusion} className="text-[13px] leading-5 text-ink-2">
                      {exclusion}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="m-0 text-[13px] leading-5 text-ink-2">{exclusions}</p>
              )}
            </Detail>
          )}

          <Detail label="Dependencies">
            <Dependencies
              item={item}
              requirements={requirements}
              onGoto={onGoto}
            />
          </Detail>

          <DecisionBlock decision={decision} onOpenChat={() => onMakeDecision(decision)} />

          {item.notes?.length > 0 && (
            <Detail label="Confirmed details">
              <ul className="m-0 flex list-none flex-col gap-1.5 p-0">
                {item.notes.map((note) => (
                  <li
                    key={note.questionId}
                    className="flex gap-1.5 text-[13px] leading-5 text-ink-2"
                  >
                    <ChatBubbleLeftRightIcon
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-3"
                      aria-hidden="true"
                      {...ICON}
                    />
                    {note.text}
                  </li>
                ))}
              </ul>
            </Detail>
          )}

          <Detail label="Sources">
            <SourceChips sources={item.cites} />
          </Detail>

          <EvidenceSection item={item} onSave={onSaveEvidence} />
        </>
      )}
    </Dialog>
  );
}
