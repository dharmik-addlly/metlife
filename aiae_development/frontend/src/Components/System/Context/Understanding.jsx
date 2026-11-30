import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import {
  ArrowRightIcon,
  ChatBubbleLeftEllipsisIcon,
  CheckIcon,
  ChevronDownIcon,
  DocumentIcon,
  ExclamationTriangleIcon,
  PencilSquareIcon,
  PlayIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import { understandingDocumentFor, directoryUsers, pendingPriorities, pendingTreatments } from "../../../data/mockData";
import Collapse from "../../../util/Collapse";
import { LoaderStatus } from "../../../util/Loader";
import { contextProgress, answerChoice, isAnswerComplete } from "./contextProgress";
import Dropdown from "../../../util/Dropdown";
import { collectItems, isRecorded, personName } from "./pendingItems";

const ICON = { strokeWidth: 1.75 };
export default function Understanding({
  system,
  inputFilesCount = 0,
  onRequestChanges,
  onEditAnswers,
  onCreatePackage,
}) {
  const { topics, sections, questions, documents } = understandingDocumentFor(system.id);
  const location = useLocation();
  const [open, setOpen] = useState({});
  const [active, setActive] = useState("overview");
  const { answers, analysisDone } = contextProgress.use(system.id);
  const [running, setRunning] = useState(false);
  const [progress, setProgress] = useState(0);
  const jumpTo = (id) => {
    setActive(id);
    document.getElementById(`understanding-${id}`)?.scrollIntoView({ block: "start", behavior: "smooth" });
  };
  useEffect(() => {
    if (analysisDone && location.state?.focus === "pending") {
      setActive("confirmation");
      document.getElementById("understanding-confirmation")?.scrollIntoView({ block: "start" });
    }
  }, [analysisDone, location.key, location.state?.focus]);
  const unresolved = questions.filter((q) => !isAnswerComplete(answers?.[q.id]) || ["Skip", "Not sure"].includes(answerChoice(answers?.[q.id])));

  useEffect(() => {
    if (!running) return undefined;

    const timer = setInterval(
      () => setProgress((value) => Math.min(value + 8, 96)),
      140,
    );
    const done = setTimeout(() => {
      setProgress(100);
      contextProgress.write(system.id, (current) => ({
        ...current,
        analysisDone: true,
      }));
      setRunning(false);
    }, 1900);

    return () => {
      clearInterval(timer);
      clearTimeout(done);
    };
  }, [running, system.id]);

  if (!analysisDone) {
    return (
      <AnalysisReadyCard
        fileCount={inputFilesCount}
        running={running}
        progress={progress}
        onStart={() => {
          setProgress(0);
          setRunning(true);
        }}
      />
    );
  }

  return (
    <div className="mx-auto w-full min-w-0 max-w-[1320px]">
      <section className="card min-w-0">
        <header className="border-b border-line px-5 py-5 sm:px-7">
          <h1 className="text-[20px] font-semibold text-ink">Overall understanding</h1>
          <p className="mt-1 text-[13px] leading-6 text-ink-3">Review what the system will do, how leads will be handled and what still needs a decision.</p>
        </header>
        <div className="grid min-w-0 grid-cols-1 lg:grid-cols-[230px_minmax(0,1fr)] xl:grid-cols-[255px_minmax(0,1fr)]">
          <aside className="min-w-0 border-b border-line lg:border-b-0 lg:border-r">
            <nav aria-label="On this page" className="px-4 py-5 lg:sticky lg:top-24">
              <p className="eyebrow mb-3">On this page</p>
              <ol className="m-0 flex list-none flex-col gap-1 p-0">
                {sections.map((section, index) => <li key={section.id}>
                  <button type="button" aria-current={active === section.id ? "location" : undefined} onClick={() => jumpTo(section.id)} className={`flex w-full items-start gap-2 rounded-ctl px-2 py-1.5 text-left text-[12px] leading-5 ${active === section.id ? "bg-blue-25 font-semibold text-blue-800" : "text-ink-2 hover:bg-n-100"}`}>
                    <span className="w-5 shrink-0 tabular-nums">{index + 1}.</span><span>{section.title}</span>
                  </button>
                </li>)}
              </ol>
            </nav>
          </aside>
          <article className="min-w-0 px-5 sm:px-7 lg:px-9">
            {sections.map((section, index) => <section key={section.id} id={`understanding-${section.id}`} className="scroll-mt-28 border-b border-line py-6 last:border-b-0">
              <h2 className="text-[16px] font-semibold leading-6 text-ink">{index + 1}. {section.title}</h2>
              <p className="mt-2 text-[14px] leading-7 text-ink-2">{section.body}</p>
              {section.sources.length > 0 && <p className="mt-2 break-words text-[12px] leading-5 text-ink-3">Based on: {section.sources.join(" · ")}</p>}
              {section.topics.length > 0 && <ol className="m-0 mt-3 list-none space-y-4 p-0">{section.topics.map((topic) => <Topic key={topic.id} topic={topic} open={Boolean(open[topic.id])} onToggle={() => setOpen((current) => ({ ...current, [topic.id]: !current[topic.id] }))} onResolveConflict={onRequestChanges} />)}</ol>}
              {section.id === "sources" && <div className="mt-3 space-y-3">{documents.map((doc) => <div key={doc.id}><p className="break-words text-[13px] font-medium text-ink">{doc.name}</p><p className="text-[12px] leading-5 text-ink-3">{doc.sourceType || "Reference input"} · Mock reference</p></div>)}</div>}
              {section.id === "confirmation" && <>
                <div className="mt-4 space-y-4">{unresolved.length ? unresolved.map((q) => <div key={q.id} className="border-l-2 border-line pl-3"><p className="text-[13px] font-semibold text-ink">{q.topic || q.question}</p><p className="mt-1 text-[12px] text-ink-3">Response: {answerChoice(answers?.[q.id]) || "Not recorded"}</p><p className="mt-1 text-[13px] leading-6 text-ink-2">{q.reason}</p><p className="text-[13px] leading-6 text-ink-2"><strong>Confirm:</strong> {q.question}</p></div>) : <p className="text-[13px] text-ink-3">No unresolved questionnaire responses.</p>}</div>
                <PendingInputs system={system} topics={topics} />
              </>}
              {section.id === "documents" && <ol className="mt-3 list-decimal space-y-2 pl-5 text-[13px] leading-6 text-ink-2">{documents.map((doc) => <li key={doc.id} className="break-words">{doc.name}</li>)}</ol>}
            </section>)}
          </article>
        </div>
        <footer className="flex flex-wrap items-center justify-between gap-3 border-t border-line bg-sidebar px-5 py-4 sm:px-7">
          {onEditAnswers && <button type="button" onClick={onEditAnswers} className="link-btn text-[13px]"><PencilSquareIcon className="h-4 w-4" {...ICON} />Edit clarification answers</button>}
          <div className="ml-auto flex flex-wrap gap-2">
            <button type="button" onClick={onRequestChanges} className="btn btn--secondary"><ChatBubbleLeftEllipsisIcon className="h-4 w-4" {...ICON} />Request changes</button>
            <button type="button" onClick={onCreatePackage} className="btn btn--primary">Create Context Package<ArrowRightIcon className="h-4 w-4" {...ICON} /></button>
          </div>
        </footer>
      </section>
    </div>
  );
}

/** The first view of Understanding: confirm the inputs before AIAE reads them. */
function AnalysisReadyCard({ fileCount, running, progress, onStart }) {
  const reviewed = Math.min(fileCount, Math.round((progress / 100) * fileCount));

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1000px] flex-col gap-5">
      <section className="card px-5 py-6 sm:px-7 sm:py-8">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="flex min-w-0 items-start gap-4">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-700">
              <SparklesIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <p className="eyebrow text-ai-700">Document analysis</p>
                <span className="tag" data-tone={running ? "ai" : "success"}>
                  {running ? "In progress" : "Ready"}
                </span>
              </div>
              <h1 className="mt-2 text-[22px] leading-tight font-semibold tracking-[-0.025em] text-ink sm:text-[26px]">
                {running ? "Preparing your understanding" : "Ready to review your inputs"}
              </h1>
              <p className="mt-2 max-w-[620px] text-[13px] leading-6 text-ink-2">
                Connecting your requirements, sources and answers into a clear understanding of what to build.
              </p>
            </div>
          </div>

          {running ? (
            <div className="w-full max-w-[340px] shrink-0">
              <LoaderStatus
                title="Reading inputs"
                subtitle="Finding the facts, rules and gaps in your sources"
                percent={progress}
              />
            </div>
          ) : (
            <button type="button" className="btn btn--primary shrink-0" onClick={onStart}>
              <PlayIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
              Start analysis
            </button>
          )}
        </div>

        <footer className="mt-7 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-4 text-[12px] leading-5 text-ink-3">
          <span className="inline-flex items-center gap-1.5">
            <CheckIcon className="h-4 w-4 shrink-0 text-success-600" aria-hidden="true" {...ICON} />
            {reviewed} of {fileCount} inputs reviewed
          </span>
          <span>AIAE reads accepted sources only.</span>
        </footer>
      </section>
    </div>
  );
}

/** One statement, with its sources and the evidence behind them. */
function Topic({ topic, open, onToggle, onResolveConflict }) {
  return <li className="min-w-0">
    <h3 className="text-[13px] font-semibold text-ink">{topic.label}</h3>
    <p className="mt-1 text-[14px] leading-7 text-ink-2">{topic.statement}</p>
    {topic.sources.length > 0 && <p className="mt-1 break-words text-[12px] leading-5 text-ink-3">Based on: {topic.sources.join(" · ")}</p>}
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

    {topic.evidence.length > 0 && <>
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
    </>}
  </li>;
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
      className="mt-5 border-t border-line pt-5"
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