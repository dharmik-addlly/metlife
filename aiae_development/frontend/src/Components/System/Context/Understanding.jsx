import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftEllipsisIcon,
  ChevronDownIcon,
  DocumentIcon,
  ExclamationTriangleIcon,
  PencilSquareIcon,
} from "@heroicons/react/24/outline";
import { understanding, directoryUsers, pendingPriorities, pendingTreatments } from "../../../data/mockData";
import Collapse from "../../../util/Collapse";
import { contextProgress } from "./contextProgress";
import Dropdown from "../../../util/Dropdown";
import { collectItems, isRecorded, personName } from "./pendingItems";
import { useToast } from "../../ToastNotifications";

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
  const topics = understanding.topics;
  const location = useLocation();
  const [open, setOpen] = useState({});
  const [view, setView] = useState("understanding");
  const [active, setActive] = useState(topics[0]?.id);
  const conflicts = topics.filter((topic) => topic.conflict);
  const reviewCount = topics.filter((topic) => topic.confidence === "review").length;
  const highCount = topics.length - reviewCount;
  const { pending, answers } = contextProgress.use(system.id);
  const { unknowns, decisions } = collectItems(topics, answers);
  const allPending = [...unknowns, ...decisions];
  const recordedCount = allPending.filter((item) => isRecorded(pending[item.id])).length;
  const selectedTopic = topics.find((topic) => topic.id === active) ?? topics[0];
  const selectedIndex = topics.findIndex((topic) => topic.id === selectedTopic?.id);
  const { notifyScenario } = useToast();
  const jumpTo = (id) => {
    setView("understanding");
    setActive(id);
  };

  // Context Package can deep-link to the Pending inputs tab.
  useEffect(() => {
    if (location.state?.focus === "pending") setView("pending");
  }, [location.state]);

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1320px] flex-col gap-5">
      <section className="card min-w-0 overflow-hidden">
        <header className="border-b border-line px-4 py-5 sm:px-6 sm:py-6 lg:px-7">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[11px] font-semibold tracking-[0.08em] text-ai-700 uppercase">
                <span className="h-2 w-2 rounded-full bg-ai-500" aria-hidden="true" />
                AIAE understanding
              </p>
              <h1 className="mt-2 break-words text-[22px] leading-tight font-semibold tracking-[-0.025em] text-ink sm:text-[29px]">
                {system.name}
              </h1>
              <p className="mt-1.5 max-w-[680px] text-[13px] leading-6 text-ink-2">
                {understanding.headline}
              </p>
            </div>
            <dl className="grid w-full min-w-0 grid-cols-3 gap-1.5 sm:w-auto sm:gap-3">
              <HeaderStat label="Topics" value={topics.length} />
              <HeaderStat label="High confidence" value={highCount} />
              <HeaderStat label="Needs review" value={reviewCount} tone="review" />
            </dl>
          </div>
          {conflicts.length > 0 && (
            <div className="mt-6 border-t border-line pt-4">
              <div className="flex min-w-0 flex-col gap-3 sm:flex-row sm:items-center sm:gap-5">
                <div className="flex min-w-0 flex-1 items-start gap-3">
                  <span
                    aria-hidden="true"
                    className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-ctl border border-warning-200 bg-warning-50 text-[12px] font-semibold tabular-nums text-warning-700"
                  >
                    {String(conflicts.length).padStart(2, "0")}
                  </span>
                  <div className="min-w-0">
                    <p className="eyebrow text-warning-700">Needs a decision · {conflicts[0].label}</p>
                    <p className="mt-1 text-[14px] font-semibold leading-5 text-ink sm:text-[15px]">
                      {conflicts[0].conflict.title}
                    </p>
                    <p className="mt-1 text-[12px] leading-5 text-ink-3">
                      Two sources need clarification before this topic can be finalized.
                      {conflicts.length > 1 ? ` ${conflicts.length - 1} more topic${conflicts.length > 2 ? "s" : ""} also need review.` : ""}
                    </p>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => jumpTo(conflicts[0].id)}
                  className="btn btn--secondary w-full shrink-0 sm:w-auto"
                >
                  Review evidence
                  <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                </button>
              </div>
            </div>
          )}
        </header>

        <div className="min-w-0 border-b border-line px-4 pt-2 sm:px-6 lg:px-7">
          <div role="tablist" aria-label="Understanding sections" className="grid grid-cols-2 gap-2 sm:flex sm:gap-6">
            <button type="button" role="tab" id="u-tab-understanding" aria-controls="u-panel-understanding" aria-selected={view === "understanding"} onClick={() => setView("understanding")}
              className={`min-w-0 border-b-2 px-1 py-3 text-center text-[12px] font-semibold leading-5 transition-colors sm:text-left sm:text-[14px] ${view === "understanding" ? "border-primary text-primary-ink" : "border-transparent text-ink-3 hover:text-ink"}`}>
              Understanding <span className="ml-1 rounded-full bg-n-100 px-2 py-0.5 text-[11px]">{topics.length}</span>
            </button>
            <button type="button" role="tab" id="u-tab-pending" aria-controls="u-panel-pending" aria-selected={view === "pending"} onClick={() => setView("pending")}
              className={`min-w-0 border-b-2 px-1 py-3 text-center text-[12px] font-semibold leading-5 transition-colors sm:text-left sm:text-[14px] ${view === "pending" ? "border-primary text-primary-ink" : "border-transparent text-ink-3 hover:text-ink"}`}>
              Pending inputs & decisions <span className="ml-1 rounded-full bg-warning-50 px-2 py-0.5 text-[11px] text-warning-700">{allPending.length - recordedCount}</span>
            </button>
          </div>
        </div>

        {view === "understanding" ? (
          <div role="tabpanel" id="u-panel-understanding" aria-labelledby="u-tab-understanding" className="grid min-w-0 grid-cols-1 lg:grid-cols-[250px_minmax(0,1fr)] xl:grid-cols-[265px_minmax(0,1fr)]">
            <aside className="min-w-0 border-b border-line bg-surface lg:border-b-0 lg:border-r">
              <nav aria-label="Understanding topics" className="min-w-0 px-4 py-4 sm:px-6 lg:sticky lg:top-24 lg:px-5 lg:py-5">
                <p className="eyebrow mb-3">Contents</p>
                <ol className="-mx-1 flex min-w-0 list-none gap-1.5 overflow-x-auto px-1 pb-2 lg:mx-0 lg:grid lg:grid-cols-1 lg:gap-0.5 lg:overflow-visible lg:px-0 lg:pb-0">
                  {topics.map((topic, index) => {
                    const isActive = active === topic.id;
                    const needsReview = topic.confidence === "review";
                    return (
                      <li key={topic.id} className="shrink-0 lg:min-w-0">
                        <button
                          type="button"
                          onClick={() => jumpTo(topic.id)}
                          aria-current={isActive ? "step" : undefined}
                          className={`flex min-h-10 w-full items-center gap-2.5 rounded-ctl px-2 py-2 text-left text-[13px] leading-5 transition-colors ${isActive ? "bg-blue-25 font-semibold text-blue-800" : "text-ink-2 hover:bg-n-100 hover:text-ink"}`}
                        >
                          <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-xs text-[12px] font-semibold tabular-nums ${isActive ? "bg-primary text-on-solid" : "bg-n-100 text-ink-2"}`}>
                            {index + 1}
                          </span>
                          <span className="max-w-[180px] min-w-0 flex-1 text-[12px] leading-5 lg:max-w-none lg:text-[13px]">
                            {topic.label}
                          </span>
                          {needsReview && (
                            <span className="h-2 w-2 shrink-0 rounded-full bg-warning-500" title="Needs review" aria-label="Needs review" />
                          )}
                        </button>
                      </li>
                    );
                  })}
                </ol>
              </nav>
            </aside>
            <div className="min-w-0 px-4 py-4 sm:px-6 sm:py-6 lg:px-7">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <p className="text-[12px] text-ink-3">Topic {selectedIndex + 1} of {topics.length}</p>
                <div className="flex items-center gap-2">
                  <button type="button" disabled={selectedIndex <= 0} onClick={() => jumpTo(topics[selectedIndex - 1].id)} className="btn btn--secondary btn--sm min-h-10 disabled:opacity-40">Previous</button>
                  <button type="button" disabled={selectedIndex >= topics.length - 1} onClick={() => jumpTo(topics[selectedIndex + 1].id)} className="btn btn--secondary btn--sm min-h-10 disabled:opacity-40">Next</button>
                </div>
              </div>
              {selectedTopic && (
                <ol className="m-0 list-none p-0">
                  <Topic key={selectedTopic.id} index={selectedIndex} topic={selectedTopic}
                    onResolveConflict={onRequestChanges} open={Boolean(open[selectedTopic.id])}
                    onToggle={() => setOpen((current) => ({ ...current, [selectedTopic.id]: !current[selectedTopic.id] }))} />
                </ol>
              )}
              {allPending.some((item) => item.topic === selectedTopic?.label) && (
                <div className="mt-5 flex flex-col gap-2 border-t border-line pt-4 sm:flex-row sm:items-center sm:justify-between">
                  <span className="text-[13px] text-ink-2">This topic has an open decision or missing input.</span>
                  <button type="button" onClick={() => setView("pending")}
                    className="link-btn shrink-0 text-[13px] font-semibold">
                    View pending inputs <ArrowRightIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
                  </button>
                </div>
              )}
            </div>
          </div>
        ) : (
          <div role="tabpanel" id="u-panel-pending" aria-labelledby="u-tab-pending">
            <PendingInputs system={system} topics={topics} />
          </div>
        )}

        <footer className="flex min-w-0 flex-col gap-4 border-t border-line bg-sidebar px-4 py-5 sm:px-6 lg:flex-row lg:items-center lg:justify-between lg:px-7">
          <div className="min-w-0">
            <p className="text-[13px] font-semibold text-ink">Review this understanding.</p>
            <p className="mt-1 max-w-[590px] text-[12px] leading-5 text-ink-3">
              This is AIAE's evidence review. Create the Context Package to freeze the accepted scope, sources, journey and assumptions.
            </p>
            {onEditAnswers && <button type="button" onClick={onEditAnswers} className="link-btn mt-2 text-[12px]"><PencilSquareIcon className="h-4 w-4" {...ICON} />Edit clarification answers</button>}
          </div>
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row sm:flex-wrap lg:shrink-0">
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary w-full justify-center sm:w-auto"><ChatBubbleLeftEllipsisIcon className="h-4 w-4" {...ICON} />Request changes</button>
            <button type="button" onClick={onCreatePackage} className="btn btn--primary w-full justify-center sm:w-auto">Create Context Package<ArrowRightIcon className="h-4 w-4" {...ICON} /></button>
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
      className="min-w-0 rounded-card border border-line bg-surface p-3 sm:p-5"
    >
      <div className="grid min-w-0 grid-cols-[auto_minmax(0,1fr)] gap-2 sm:gap-3">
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
              className="tag shrink-0" data-tone={needsReview ? "warning" : "success"}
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

          <p className="mt-4 max-w-[760px] break-words text-[14px] leading-6 text-ink sm:text-[15px] sm:leading-7">
            {topic.statement}
          </p>

          {topic.sources.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-2 rounded-ctl border border-line bg-canvas px-2.5 py-2">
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
            <div className="banner mt-3 flex flex-wrap items-center gap-3 sm:flex-nowrap" data-tone="warning">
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
            className="btn btn--secondary btn--sm mt-3"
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
                  className="rounded-ctl border border-line bg-canvas px-4 py-3"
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
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-1.5 py-2.5 text-center sm:min-w-[110px] sm:px-3 sm:py-3">
      <dd className={`text-[22px] leading-7 font-semibold tabular-nums ${tone === "review" && Number(value) > 0 ? "text-warning-700" : "text-ink"}`}>{value}</dd>
      <dt className="mt-1 text-[10px] leading-4 font-medium text-ink-3">{label}</dt>
    </div>
  );
}

/** Where a statement or a quotation came from. */
function SourceChip({ source }) {
  return (
    <span className="inline-flex max-w-full items-start gap-1.5 break-words rounded-sm bg-blue-50 px-2 py-1 text-[12px] leading-4 text-blue-800">
      <DocumentIcon
        className="h-3.5 w-3.5 shrink-0 text-blue-600"
        aria-hidden="true"
        {...ICON}
      />
      {source}
    </span>
  );
}

// Pending-input UI remains here; shared item definitions come from pendingItems.js.
const NOT_RECORDED = "Not recorded";

function PendingInputs({ system, topics }) {
  const { pending, answers } = contextProgress.use(system.id);
  const [editingId, setEditingId] = useState(null);
  const { unknowns, decisions } = collectItems(topics, answers);
  const all = [...unknowns, ...decisions];
  const recorded = all.filter((item) => isRecorded(pending[item.id])).length;

  const save = (id, record) => {
    contextProgress.write(system.id, (current) => ({
      ...current,
      pending: { ...current.pending, [id]: record },
    }));
    setEditingId(null);
  };

  return (
    <section
      id="u-pending"
      aria-labelledby="u-pending-title"
      className="px-5 py-6 sm:px-7"
    >
      <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
        <div className="min-w-0">
          <h2
            id="u-pending-title"
            className="text-[16px] leading-6 font-semibold text-ink"
          >
            Pending inputs and decisions
          </h2>
          <p className="mt-1 max-w-[640px] text-[13px] leading-5 text-ink-3">
            Assign owners and next actions to unresolved questions, gaps and decisions. Recording a responsibility does not approve or release the work.
          </p>
        </div>
        {all.length > 0 && (
          <span
            className="tag shrink-0"
            data-tone={recorded === all.length ? "success" : "warning"}
          >
            {recorded} of {all.length} have an owner and next action
          </span>
        )}
      </header>

      <PendingGroup
        title="Questionnaire unknowns"
        empty="No question was skipped or left as Not sure."
        items={unknowns}
        pending={pending}
        editingId={editingId}
        onEdit={setEditingId}
        onSave={save}
      />
      <PendingGroup
        title="Topic gaps and decisions"
        empty="No topic gaps or decisions are currently listed."
        items={decisions}
        pending={pending}
        editingId={editingId}
        onEdit={setEditingId}
        onSave={save}
      />
    </section>
  );
}

function PendingGroup({ title, empty, items, pending, editingId, onEdit, onSave }) {
  return (
    <div className="mt-6">
      <h3 className="eyebrow">{title}</h3>

      {items.length === 0 ? (
        <p className="mt-2 text-[13px] leading-5 text-ink-3">{empty}</p>
      ) : (
        <ul className="m-0 mt-2 flex list-none flex-col gap-2.5 p-0">
          {items.map((item) => (
            <PendingItem
              key={item.id}
              item={item}
              record={pending[item.id]}
              editing={editingId === item.id}
              onEdit={() => onEdit(item.id)}
              onCancel={() => onEdit(null)}
              onSave={(record) => onSave(item.id, record)}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function PendingItem({ item, record, editing, onEdit, onCancel, onSave }) {
  const done = isRecorded(record);
  const titleId = `pending-${item.id.replace(/[^a-z0-9]/gi, "-")}`;
  const fields = [
    ["Impact", record?.impact],
    ["Priority", record?.priority],
    ["Owner", personName(record?.ownerId)],
    ["Treatment", record?.treatment],
    ["Next action", record?.action],
  ];

  return (
    <li
      aria-labelledby={titleId}
      className="rounded-card border border-line bg-surface px-4 py-4 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] leading-4 text-ink-3">
            <span
              className="tag"
              data-tone={item.label === "Gap" ? "warning" : "info"}
            >
              {item.label}
            </span>
            {item.topic && <span>{item.topic}</span>}
          </p>
          <p
            id={titleId}
            className="mt-1.5 text-[14px] leading-5 font-semibold text-ink"
          >
            {item.title}
          </p>
          {item.text && (
            <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{item.text}</p>
          )}
          <p className="mt-1 text-[12px] leading-5 text-ink-3">
            Source:{" "}
            {item.sources.length > 0
              ? item.sources.join(", ")
              : "Not covered by any document"}
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span className="tag" data-tone={done ? "success" : "warning"}>
            {done ? "Owner and next action set" : "Needs owner and next action"}
          </span>
          {!editing && (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={onEdit}
              aria-label={`Edit pending input: ${item.title}`}
            >
              <PencilSquareIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              {record ? "Edit" : "Record"}
            </button>
          )}
        </div>
      </div>

      {editing ? (
        <PendingForm
          idPrefix={titleId}
          record={record}
          onSave={onSave}
          onCancel={onCancel}
        />
      ) : (
        <dl className="mt-3 grid grid-cols-2 gap-x-5 gap-y-3 border-t border-line pt-3 sm:grid-cols-3 lg:grid-cols-5">
          {fields.map(([label, value]) => (
            <div key={label} className="min-w-0">
              <dt className="eyebrow">{label}</dt>
              <dd
                className={`mt-0.5 text-[13px] leading-5 break-words ${
                  value ? "text-ink" : "text-ink-3"
                }`}
              >
                {value || "—"}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  );
}

function PendingForm({ idPrefix, record, onSave, onCancel }) {
  const [draft, setDraft] = useState({
    impact: record?.impact ?? "",
    priority: record?.priority ?? "",
    ownerId: record?.ownerId ?? "",
    treatment: record?.treatment ?? "",
    action: record?.action ?? "",
  });
  const set = (key) => (event) =>
    setDraft((current) => ({ ...current, [key]: event.target.value }));
  const pick = (key, value) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSave({
      ...draft,
      impact: draft.impact.trim(),
      action: draft.action.trim(),
    });
  };

  return (
    <form
      onSubmit={submit}
      className="mt-3 grid grid-cols-1 gap-3 border-t border-line pt-3 sm:grid-cols-2"
    >
      <div className="sm:col-span-2">
        <label htmlFor={`${idPrefix}-impact`} className="label">
          Impact
        </label>
        <input
          id={`${idPrefix}-impact`}
          className="field mt-1.5"
          value={draft.impact}
          onChange={set("impact")}
          placeholder="What work is affected?"
        />
      </div>

      <div>
        <label htmlFor={`${idPrefix}-owner`} className="label">
          Accountable person
        </label>
        <div className="mt-1.5">
          <Dropdown
            id={`${idPrefix}-owner`}
            field
            full
            ariaLabel="Accountable person"
            label={
              directoryUsers.find((person) => person.id === draft.ownerId)?.name ??
              NOT_RECORDED
            }
            selected={draft.ownerId || "none"}
            items={[
              { id: "none", label: NOT_RECORDED, onSelect: () => pick("ownerId", "") },
              ...directoryUsers.map((person) => ({
                id: person.id,
                label: person.name,
                detail: person.title,
                onSelect: () => pick("ownerId", person.id),
              })),
            ]}
          />
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={`${idPrefix}-priority`} className="label">
            Priority
          </label>
          <div className="mt-1.5">
            <Dropdown
              id={`${idPrefix}-priority`}
              field
              full
              ariaLabel="Priority"
              label={draft.priority || NOT_RECORDED}
              selected={draft.priority || "none"}
              items={[
                { id: "none", label: NOT_RECORDED, onSelect: () => pick("priority", "") },
                ...pendingPriorities.map((value) => ({
                  id: value,
                  label: value,
                  onSelect: () => pick("priority", value),
                })),
              ]}
            />
          </div>
        </div>
        <div>
          <label htmlFor={`${idPrefix}-treatment`} className="label">
            Treatment
          </label>
          <div className="mt-1.5">
            <Dropdown
              id={`${idPrefix}-treatment`}
              field
              full
              ariaLabel="Treatment"
              label={draft.treatment || NOT_RECORDED}
              selected={draft.treatment || "none"}
              items={[
                { id: "none", label: NOT_RECORDED, onSelect: () => pick("treatment", "") },
                ...pendingTreatments.map((value) => ({
                  id: value,
                  label: value,
                  onSelect: () => pick("treatment", value),
                })),
              ]}
            />
          </div>
        </div>
      </div>

      <div className="sm:col-span-2">
        <label htmlFor={`${idPrefix}-action`} className="label">
          Next action
        </label>
        <input
          id={`${idPrefix}-action`}
          className="field mt-1.5"
          value={draft.action}
          onChange={set("action")}
          placeholder="How will this be resolved?"
        />
      </div>

      <div className="flex flex-wrap gap-2 sm:col-span-2">
        <button type="submit" className="btn btn--primary btn--sm">
          Save pending input
        </button>
        <button type="button" className="btn btn--secondary btn--sm" onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  );
}
