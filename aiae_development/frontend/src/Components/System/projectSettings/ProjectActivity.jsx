import { useState } from "react";
import { ArrowPathIcon, ChatBubbleLeftRightIcon, ClipboardDocumentCheckIcon, ClockIcon } from "@heroicons/react/24/outline";
import { useGetProjectActivityQuery, useGetProjectActivityMessagesQuery } from "../../../features/systems/systemsApi.js";
import { displayNameFromEmail, STAGE_LABELS } from "../../../features/systems/systemMappers.js";
import Dialog from "../../../util/Dialog.jsx";
import Drawer from "../../../util/Drawer.jsx";
import ChatLogo from "../../../util/ChatLogo.jsx";
import { GroundedReply } from "../Lifecycle/Shared/ReviewDocument.jsx";
import EmptyState from "../../../util/EmptyState.jsx";
import NumberedTable from "../../../util/NumberedTable.jsx";
import Pagination from "../../../util/Pagination.jsx";
import PreviewButton from "../../../util/PreviewButton.jsx";

const sections = [
  { id: "conversations", label: "Conversations", icon: ChatBubbleLeftRightIcon, empty: "No human conversations yet", hint: "Chats will appear after someone sends a message." },
  { id: "approvals", label: "Approvals", icon: ClipboardDocumentCheckIcon, empty: "No human approval decisions yet", hint: "People’s approval decisions and feedback will appear here." },
  { id: "other", label: "Other", icon: ClockIcon, empty: "No other human activity yet", hint: "Submitted answers, recorded decisions, saved edits, and document uploads will appear here." },
];
const sectionLabels = {
  context_package: "Context review", requirement_baseline: "Business requirements",
  data_mapping_feasibility: "Field mapping", data_flow_design: "Data flow",
  entity_relationship_design: "ER diagram", architecture_design: "Architecture",
  test_case_baseline: "Test cases", html_prototype: "Interactive prototype",
  synthetic_dataset: "Synthetic test data", implementation_plan: "Implementation plan",
  build_candidate: "Code build", final_test_report: "Application testing",
  "project-conversation": "Project conversation",
};
const humanize = (value = "") => value.replace(/[_.-]+/g, " ").replace(/^\w/, (letter) => letter.toUpperCase());
const sectionName = (value) => sectionLabels[value] ?? STAGE_LABELS[value] ?? humanize(value);
const isReply = (entry) => ["clarification.answered", "decision.answered"].includes(entry.action);
const recordName = (entry) => entry.action === "artifact.uploaded" ? entry.subject : sectionName(entry.subject);
const actionLabel = (entry) => ({
  "clarification.answered": "Clarification answered", "decision.answered": "Decision answered",
  "artifact.uploaded": "Document added", "requirements.working_draft_edited": "Requirement draft updated",
}[entry.action] ?? (entry.action.endsWith(".manually_revised") ? "Section edited" : humanize(entry.action)));
const revisionLabel = (entry) => entry.action === "requirements.working_draft_edited" ? "Base section version" : "Section version";
const when = (value) => new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
const tone = (status) => ["approved", "resolved"].includes(status) ? "success"
  : ["rejected", "changes_requested", "invalidated"].includes(status) ? "warning" : undefined;

function Person({ email, fallback = "Person" }) {
  return <div className="min-w-0">
    <p className="text-ui font-medium text-ink">{email ? displayNameFromEmail(email) : fallback}</p>
    {email && <p className="type-caption break-all">{email}</p>}
  </div>;
}

function PageControls({ data, page, size, setPage, setSize, noun }) {
  return <div className="shrink-0"><Pagination page={page} pageCount={Math.max(1, Math.ceil((data?.total ?? 0) / size))}
    pageSize={size} from={page * size} to={Math.min((page + 1) * size, data?.total ?? 0)}
    total={data?.total ?? 0} onPage={setPage} onPageSize={(value) => { setSize(value); setPage(0); }} noun={noun} /></div>;
}

export default function ProjectActivity({ systemId }) {
  const [section, setSection] = useState("conversations");
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(10);
  const [selected, setSelected] = useState(null);
  const query = useGetProjectActivityQuery({ systemId, section, limit: size, offset: page * size }, {
    pollingInterval: 30000, refetchOnMountOrArgChange: true,
  });
  const data = query.currentData;
  const current = sections.find(({ id }) => id === section);
  return <div className="flex min-h-0 flex-1 flex-col">
    <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-line">
      <div role="tablist" aria-label="Project activity sections" className="flex min-w-0 gap-1 overflow-x-auto">
        {sections.map(({ id, label }) => <button key={id} type="button" role="tab" id={`activity-tab-${id}`}
          aria-selected={section === id} aria-controls="project-activity-panel" tabIndex={section === id ? 0 : -1}
          onKeyDown={(event) => {
            if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
            event.preventDefault();
            const index = sections.findIndex((item) => item.id === id);
            const next = event.key === "Home" ? 0 : event.key === "End" ? sections.length - 1
              : (index + (event.key === "ArrowRight" ? 1 : -1) + sections.length) % sections.length;
            setSection(sections[next].id);
            setPage(0);
            document.getElementById(`activity-tab-${sections[next].id}`)?.focus();
          }}
          onClick={() => { setSection(id); setPage(0); }}
          className={`shrink-0 border-b-2 px-3 py-2.5 text-ui ${section === id ? "border-primary font-semibold text-ink" : "border-transparent text-ink-2"}`}>
          {label}
        </button>)}
      </div>
      <button type="button" className="icon-btn" aria-label="Refresh project activity" title="Refresh" disabled={query.isFetching} onClick={query.refetch}>
        <ArrowPathIcon className="size-4" aria-hidden="true" />
      </button>
    </div>
    <div id="project-activity-panel" className="flex min-h-0 flex-1 flex-col" role="tabpanel" aria-labelledby={`activity-tab-${section}`}>
      <p className="type-caption shrink-0 py-3">{section === "conversations" ? "Latest human message first" : "Latest first"} · Read-only history</p>
      {query.isError && <p role="alert" className="mb-3 text-ui text-danger-700">Activity could not be loaded. <button className="link" type="button" onClick={query.refetch}>Retry</button></p>}
      {!data && !query.isError && <p role="status" className="type-subtitle py-8">Loading project activity…</p>}
      {data && (data.items.length ? <div className="flex min-h-0 flex-1 flex-col overflow-hidden border border-line">
        <div className="min-h-0 flex-1 overflow-auto">
          <NumberedTable rowOffset={page * size} aria-label={current.label} className="w-full min-w-[800px] text-left">
            <thead className="sticky top-0 z-10 border-b border-line bg-n-25"><tr>
              {["When", section === "conversations" ? "Last message by" : "Person", section === "conversations" ? "Conversation" : section === "other" ? "Activity" : "Section", section === "conversations" ? "Messages" : section === "other" ? "Details" : "Decision", "Actions"].map((label) =>
                <th scope="col" key={label} className={`eyebrow px-4 py-2.5 ${label === "Actions" ? "text-center" : ""}`}>{label}</th>)}
            </tr></thead>
            <tbody>{data.items.map((entry) => <tr key={entry.id} className="border-b border-line last:border-0 hover:bg-blue-25">
              <td className="w-44 px-4 py-3 text-ui text-ink-2"><time dateTime={entry.occurred_at}>{when(entry.occurred_at)}</time></td>
              <td className="w-56 px-4 py-3"><Person email={entry.actor_email} /></td>
              <td className="px-4 py-3">
                <p className="line-clamp-2 text-ui font-medium text-ink">{section === "other" ? actionLabel(entry) : recordName(entry)}</p>
                <p className="type-caption mt-0.5">{[section === "other" && recordName(entry), entry.section_revision && `${revisionLabel(entry)} ${entry.section_revision}`, section === "conversations" && entry.stage && sectionName(entry.stage) !== sectionName(entry.subject) && sectionName(entry.stage)].filter(Boolean).join(" · ")}</p>
              </td>
              <td className={`${section === "other" ? "max-w-sm" : "w-36"} px-4 py-3`}>
                {section === "other" ? <>
                  {entry.question && <p className="line-clamp-1 type-caption">{entry.question}</p>}
                  <p className="line-clamp-2 text-ui text-ink-2">{entry.details || (entry.action === "artifact.uploaded" ? "Uploaded to project inputs." : "Changes saved.")}</p>
                </> : section === "conversations" ? <span className="text-ui text-ink-2">{entry.message_count} messages</span>
                    : <><span className="tag" data-tone={tone(entry.status)}>{humanize(entry.status)}</span>
                      {entry.is_current === false && <p className="type-caption mt-1">No longer current</p>}</>}
              </td>
              <td className="w-24 px-4 py-3 text-center"><PreviewButton label={section === "conversations" || isReply(entry) ? "View conversation" : section === "other" ? "View activity" : "View decision"}
                name={recordName(entry)} onClick={() => setSelected(entry)} /></td>
            </tr>)}</tbody>
          </NumberedTable>
        </div>
        <PageControls data={data} page={page} size={size} setPage={setPage} setSize={setSize} noun={section === "other" ? "activities" : section} />
      </div> : <EmptyState icon={current.icon} title={current.empty} description={current.hint} size="sm" className="flex-1 justify-center" />)}
    </div>
    {selected && (selected.conversation_id || isReply(selected) ? <ConversationHistory key={`${selected.conversation_id}:${isReply(selected) ? selected.id : "chat"}`} systemId={systemId} entry={selected} onClose={() => setSelected(null)} />
      : <Dialog title={selected.action.startsWith("approval.") ? "Approval decision" : "Activity details"} description={recordName(selected)} onClose={() => setSelected(null)}>
        <dl className="space-y-4">
          {!selected.action.startsWith("approval.") && <div><dt className="type-caption">Activity</dt><dd className="text-ui mt-1">{actionLabel(selected)}</dd></div>}
          <div><dt className="type-caption">Person</dt><dd className="mt-1"><Person email={selected.actor_email} /></dd></div>
          <div><dt className="type-caption">When</dt><dd className="text-ui mt-1">{when(selected.occurred_at)}</dd></div>
          {selected.status && <div><dt className="type-caption">Status</dt><dd className="text-ui mt-1">{humanize(selected.status)}</dd></div>}
          {selected.section_revision && <div><dt className="type-caption">{revisionLabel(selected)}</dt><dd className="text-ui mt-1">{recordName(selected)} · Version {selected.section_revision}</dd></div>}
          {selected.is_current === false && <p className="type-caption">This decision was later superseded or invalidated.</p>}
          {selected.details && <div><dt className="type-caption">Recorded details</dt><dd className="mt-1 whitespace-pre-wrap break-words text-ui">{selected.details}</dd></div>}
        </dl>
      </Dialog>)}
  </div>;
}

function ConversationHistory({ systemId, entry, onClose }) {
  const [page, setPage] = useState(0);
  const [size, setSize] = useState(20);
  const answerId = isReply(entry) ? entry.id : undefined;
  const hasConversation = Boolean(entry.conversation_id);
  const query = useGetProjectActivityMessagesQuery({ systemId, conversationId: entry.conversation_id, answerId, limit: size, offset: page * size }, {
    skip: !hasConversation, pollingInterval: 30000, refetchOnMountOrArgChange: true,
  });
  const data = hasConversation ? query.currentData : { items: [{
    id: entry.id, actor_email: entry.actor_email, occurred_at: entry.occurred_at,
    sender_type: "user", message_kind: "clarification_answer", body: entry.details,
  }] };
  const showSavedQuestion = answerId && entry.question && data && !data.items.some((message) => message.message_kind === "clarification_question" || message.question);
  return <Drawer title="Conversation history"
    description={sectionName(entry.subject)} onClose={onClose} width={540}
    header={<p className="type-caption">Human messages and their replies · Read-only</p>}
    footer={hasConversation && data?.total > 0 ? <div className="w-full [&>div>div]:border-0 [&>div>div]:p-0"><PageControls data={data} page={page} size={size} setPage={setPage} setSize={setSize} noun="messages" /></div> : undefined}>
    {query.isError && <p role="alert" className="text-ui text-danger-700">Messages could not be loaded. <button className="link" type="button" onClick={query.refetch}>Retry</button></p>}
    {!data && !query.isError && <p role="status" className="type-subtitle">Loading messages…</p>}
    {data?.items.length === 0 && <p className="type-subtitle py-6">No human messages have been recorded in this conversation yet.</p>}
    {showSavedQuestion && <HistoryMessage message={{ sender_type: "agent", message_kind: "review_item", body: entry.question }} />}
    {data?.items.map((message) => <HistoryMessage key={message.id} message={answerId && message.id === entry.id
      ? { ...message, body: entry.details, message_kind: "clarification_answer" } : message} />)}
  </Drawer>;
}

function HistoryMessage({ message }) {
  const human = message.sender_type === "user";
  const clarification = message.message_kind === "clarification_question" ? "Clarification question"
    : message.message_kind === "clarification_answer" ? "Clarification answer" : null;
  return <>
    {message.question && <HistoryMessage message={{ sender_type: "agent", message_kind: "review_item", body: message.question }} />}
    <article className={`mb-5 flex min-w-0 items-start gap-2.5 last:mb-0 ${human ? "justify-end" : ""}`}>
    {!human && <ChatLogo className="mt-0.5 size-7" />}
    <div className={`min-w-0 [overflow-wrap:anywhere] ${human ? "max-w-[86%] rounded-2xl rounded-tr-md border border-blue-100 bg-blue-50 px-3.5 py-2.5" : "flex-1 pt-0.5"}`}>
      <p className="mb-0.5 text-ui font-semibold text-ink">{human ? displayNameFromEmail(message.actor_email)
        : message.message_kind === "review_item" ? "Review question" : "AIAE"}</p>
      {human && <p className="type-caption mb-2 break-all">{message.actor_email}</p>}
      {clarification && <p className="type-caption mb-1 font-medium">{clarification}</p>}
      {human ? <p className="whitespace-pre-wrap text-ui leading-6 text-ink">{message.body}</p> : <GroundedReply body={message.body} />}
      {message.occurred_at && <time className="type-caption mt-2 block" dateTime={message.occurred_at}>{when(message.occurred_at)}</time>}
    </div>
  </article></>;
}
