import { requestKey, requestLabel } from "../../util/reviewWorkspace";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRightIcon,
  ArrowUpIcon,
  StopIcon,
  ClockIcon,
  DocumentTextIcon,
  PaperClipIcon,
  PlusIcon,
  ShieldCheckIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import axiosClient from "../../app/api/axiosClient";
import { createUuid } from "../../util/createUuid";
import { getErrorMessage } from "../../features/auth/authUtils";
import {
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useGetAgentRunQuery,
  useGetConversationQuery,
  useGetArtifactChangeRequestsQuery,
  useRequestArtifactChangesMutation,
  useApplyRequirementChangeMutation,
  useGetRequirementWorkingDraftQuery,
  useGetBuildDecisionsQuery,
  useAnswerBuildDecisionMutation,
} from "../../features/context/contextApi";
import { useExit } from "../../util/useExit";
import PaneSwitcher from "../../util/PaneSwitcher";
import { getDockSnapshot, registerDockConversation, setDockChatLabel, showDockPane } from "../../util/dockedPanels";
import ChatLogo from "../../util/ChatLogo";
import { Spinner } from "../../util/Loader";
import { GroundedReply } from "./Lifecycle/ReviewDocument";
import { describeRun, isApproved } from "./Lifecycle/stages";
import ProjectFileUpload from "./ProjectFileUpload";
import ConversationReviewNotes, { ReviewNoteAttachments } from "./ConversationReviewNotes";
import { reviewNoteTitles, supportsReviewNotes } from "./Lifecycle/reviewNotes";
import { reviewNoteContext } from "./Lifecycle/requirementNotes";

const ICON = { strokeWidth: 1.75 };
const TERMINAL = new Set(["completed", "waiting_human", "failed", "cancelled"]);

function readPointer(key) {
  try {
    return JSON.parse(sessionStorage.getItem(key)) ?? {};
  } catch {
    return {};
  }
}

function writePointer(key, pointer) {
  try {
    sessionStorage.setItem(key, JSON.stringify(pointer));
  } catch {
    // The server still retains the conversation and its messages.
  }
}

export default function ConversationPanel({
  system,
  stageKey,
  moduleName,
  stageIndex,
  stageTotal,
  files,
  initialConversationId,
  startNew = false,
  ask = "",
  request,
  workflowState,
  reviewNotesSource,
  reviewNotesTarget,
  linkedContext,
  onClearRequest,
  onRequirementProposal,
  onClose: close,
  onOpenHistory,
  onOpenFile,
}) {
  const systemId = system.id;
  const attachmentKey = request?.attachments?.map(requestKey).join("|") ?? "";
  const clearRequest = (key) => {
    setDismissedContext(contextKey);
    onClearRequest(key);
  };
  const [dismissedContext, setDismissedContext] = useState(null);
  const contextKey = linkedContext?.href ?? linkedContext?.title;
  const pointerKey = `aiae-project-conversation:${systemId}:${system.workingVersionId}:${stageKey}`;
  const [initial] = useState(() => initialConversationId || startNew
    ? { conversationId: initialConversationId }
    : readPointer(pointerKey));
  const [conversationId, setConversationId] = useState(initial.conversationId);
  const [runId, setRunId] = useState(initial.runId);
  const [streamingRunId, setStreamingRunId] = useState(null);
  const [draft, setDraft] = useState(ask || request?.draft || "");
  useEffect(() => {
    if (!request?.draft) return;
    const timer = setTimeout(() => setDraft(request.draft), 0);
    return () => clearTimeout(timer);
  }, [request?.draft]);
  const [queuedText, setQueuedText] = useState("");
  const [reply, setReply] = useState("");
  const [messageId, setMessageId] = useState(null);
  const [replyId, setReplyId] = useState(null);
  const [stopped, setStopped] = useState(false);
  const [attached, setAttached] = useState([]);
  const [attachedNotes, setAttachedNotes] = useState([]);
  const [noteError, setNoteError] = useState("");
  const [requestNotesLocked, setRequestNotesLocked] = useState(false);
  const requestedNotesArtifact = supportsReviewNotes(request?.kind)
    ? { artifact_id: request.artifactId, revision: request.revision, kind: request.kind, title: reviewNoteTitles[request.kind] } : null;
  const displayedNotes = reviewNotesSource && (!requestedNotesArtifact ||
    (requestedNotesArtifact.artifact_id === reviewNotesSource.artifact_id && requestedNotesArtifact.revision === reviewNotesSource.revision))
    ? reviewNotesSource : null;
  const notesArtifact = displayedNotes ?? requestedNotesArtifact ?? (stageKey === "requirements" && workflowState?.artifacts.requirement_baseline
    ? { ...workflowState.artifacts.requirement_baseline, kind: "requirement_baseline", title: "Requirements" } : null);
  const selectedNotes = attachedNotes.filter((note) => note.artifactId === notesArtifact?.artifact_id &&
    note.revision === notesArtifact?.revision && Boolean(note.draft) === Boolean(notesArtifact?.draft) &&
    (!notesArtifact?.groups || notesArtifact.groups.some((group) => group.notes.some((item) => item.id === note.id && item.text === note.text))));
  const noteContext = reviewNoteContext(selectedNotes);
  const [error, setError] = useState("");
  const [decisionId, setDecisionId] = useState(null);
  const [answerSaved, setAnswerSaved] = useState(false);
  const inBuild = stageKey === "build" && workflowState?.current_stage === "build" && !request;
  const buildDecisions = useGetBuildDecisionsQuery(systemId, {
    skip: !inBuild || !isApproved(workflowState?.artifacts.implementation_plan),
  });
  const [answerDecision, savingAnswer] = useAnswerBuildDecisionMutation();
  const decisions = buildDecisions.currentData?.decisions ?? [];
  const decision = decisions.find((item) => item.id === decisionId);
  const [submit, mutation] = useCreateAgentRunMutation();
  const [cancel, stopping] = useCancelAgentRunMutation();
  const [closing, onClose] = useExit(close, 0);
  const paneRef = useRef(null);
  const paneIsRequest = useRef(Boolean(request));
  useLayoutEffect(() => setDockChatLabel(Boolean(attachmentKey)), [attachmentKey]);
  const paneClose = useRef(onClose);
  useLayoutEffect(() => { paneClose.current = onClose; });
  useLayoutEffect(() => registerDockConversation(paneRef.current, () => paneClose.current(), paneIsRequest.current), []);
  useEffect(() => {
    const onKey = (event) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      const dock = getDockSnapshot();
      if (dock.hasDetails && dock.front !== "chat") return;
      const blocking = [...document.querySelectorAll('[role="menu"], [aria-modal="true"]')]
        .some((element) => element.getClientRects().length);
      if (!blocking) {
        event.preventDefault();
        paneClose.current();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);
  const threadRef = useRef(null);
  const followTail = useRef(true);
  const inputRef = useRef(null);
  const pickerRef = useRef(null);
  const { currentData: run, isError: runError, refetch: refetchRun } = useGetAgentRunQuery(
    { systemId, runId },
    { skip: !runId, pollingInterval: runId === streamingRunId ? 10000 : 1800 },
  );
  const threadId = run?.conversation_id || conversationId;
  const { currentData: thread, isError: threadError, refetch } = useGetConversationQuery(
    { systemId, conversationId: threadId },
    { skip: !threadId },
  );
  const messages = thread?.messages.items;
  const lastMessage = messages?.at(-1);
  const replySaved = messages?.some((message) =>
    (replyId && message.id === replyId) || (messageId && message.reply_to_message_id === messageId)
  );
  const promptSaved = messageId ? messages?.some((message) => message.id === messageId)
    : lastMessage?.sender_type === "user" && lastMessage.body === queuedText;
  const busy = mutation.isLoading || Boolean(runId);
  const loadingThread = Boolean(threadId && !thread);
  const readOnly = Boolean(thread) && (
    thread.status !== "open" ||
    thread.system_version_id !== system.workingVersionId ||
    thread.view_key !== "project-conversation"
  );
  const stageLabel = `${moduleName} · Stage ${stageIndex} of ${stageTotal}`;

  useEffect(() => {
    if (!runId) return;
    const base = axiosClient.defaults.baseURL?.replace(/\/$/, "") ?? "";
    const stream = new EventSource(`${base}/systems/${systemId}/agent-runs/${runId}/events/stream`, {
      withCredentials: true,
    });
    stream.onopen = () => setStreamingRunId(runId);
    stream.onerror = () => setStreamingRunId(null);
    stream.addEventListener("message_accepted", (event) => {
      const { message_id, conversation_id } = JSON.parse(event.data).payload;
      setMessageId(message_id);
      setConversationId(conversation_id);
      writePointer(pointerKey, { conversationId: conversation_id, runId });
    });
    stream.addEventListener("chat_delta", (event) => {
      const { text } = JSON.parse(event.data).payload;
      if (typeof text === "string") setReply((current) => current + text);
    });
    stream.addEventListener("chat_completed", (event) => {
      setReplyId(JSON.parse(event.data).payload.chat_message_id);
    });
    for (const outcome of ["agent_run_completed", "agent_run_waiting", "workflow_failed", "agent_run_cancelled"]) {
      stream.addEventListener(outcome, () => {
        stream.close();
        setStreamingRunId(null);
        void refetchRun();
      });
    }
    return () => stream.close();
  }, [pointerKey, refetchRun, runId, systemId]);

  useEffect(() => {
    if (!run || !TERMINAL.has(run.status)) return;
    let active = true;
    const finish = async () => {
      if (threadId) await refetch();
      if (!active) return;
      const savedId = run.conversation_id ?? conversationId;
      writePointer(pointerKey, { conversationId: savedId });
      setConversationId(savedId);
      setRunId(null);
      setQueuedText("");
      setReply("");
      setReplyId(null);
      setMessageId(null);
      setStopped(run.status === "cancelled");
      if (run.status === "failed") {
        setError(run.current_message || "AIAE could not finish this reply. You can ask again.");
      }
    };
    void finish();
    return () => { active = false; };
  }, [run, conversationId, pointerKey, refetch, threadId]);

  useLayoutEffect(() => {
    const node = threadRef.current;
    if (node && followTail.current && (lastMessage || queuedText || reply || busy)) {
      node.scrollTop = node.scrollHeight;
    }
  }, [lastMessage, queuedText, reply, busy]);

  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const node = inputRef.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(node.scrollHeight, 120)}px`;
  }, [draft]);

  const removeNote = (id) => {
    setAttachedNotes((items) => items.filter((note) => note.id !== id));
    setNoteError("");
  };
  const toggleNote = (note) => {
    if (requestNotesLocked) return;
    if (selectedNotes.some((item) => item.id === note.id)) { removeNote(note.id); return; }
    const next = [...selectedNotes, note];
    if (reviewNoteContext(next).length > (request ? 3000 : 8000)) {
      setNoteError("Attach fewer items so there is room for your answer.");
      return;
    }
    setAttachedNotes(next);
    setNoteError("");
    (request ? document.getElementById("change-request-note") : inputRef.current)?.focus();
  };

  const reset = () => {
    setConversationId(null);
    setRunId(null);
    setDraft("");
    setQueuedText("");
    setReply("");
    setReplyId(null);
    setMessageId(null);
    setStopped(false);
    followTail.current = true;
    setAttached([]);
    setAttachedNotes([]);
    setNoteError("");
    setError("");
    setDecisionId(null);
    setAnswerSaved(false);
    writePointer(pointerKey, {});
    inputRef.current?.focus();
  };

  const selectDecision = (id) => {
    setDecisionId(id);
    setDraft("");
    setAnswerSaved(false);
    setError("");
    inputRef.current?.focus();
  };

  const send = async (text) => {
    const message = text.trim();
    if (decisionId) {
      if (!message || !decision || savingAnswer.isLoading || !buildDecisions.currentData?.can_answer) return;
      setError("");
      try {
        await answerDecision({
          systemId,
          scopeKey: buildDecisions.currentData.scope_key,
          decisionId: decision.id,
          answer: message,
        }).unwrap();
        selectDecision(null);
        setAnswerSaved(true);
      } catch (requestError) {
        setError(getErrorMessage(requestError, "Could not save your answer."));
      }
      return;
    }
    if (!message || request || busy || readOnly || loadingThread) return;
    followTail.current = true;
    setError("");
    setStopped(false);
    setQueuedText(noteContext + message);
    try {
      const result = await submit({
        systemId,
        idempotencyKey: createUuid(),
        command: {
          action: "chat",
          message: noteContext + message,
          ...(threadId ? { conversation_id: threadId } : { view_key: "project-conversation", stage_key: stageKey }),
          ...(attached.length > 0 && { artifact_ids: attached.map((file) => file.id) }),
        },
      }).unwrap();
      setRunId(result.id);
      writePointer(pointerKey, { conversationId: threadId, runId: result.id });
      setDraft("");
      setAttached([]);
      setAttachedNotes([]);
      setNoteError("");
    } catch (requestError) {
      setQueuedText("");
      setError(getErrorMessage(requestError, "Could not send your message."));
    }
  };

  const stop = async () => {
    try {
      await cancel({ systemId, runId }).unwrap();
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not stop the response."));
    }
  };

  return (
    <aside
      ref={paneRef}
      role="complementary"
      aria-label={`Conversation about ${system.name}`}
      data-closing={closing || undefined}
      className="conversation-panel fixed top-14 right-0 bottom-0 z-20 flex w-full flex-col overflow-hidden border-l border-line bg-surface shadow-lg lg:w-[420px]"
    >
      <header className="relative flex shrink-0 items-center gap-3 border-b border-line px-4 py-4">
        <ChatLogo className="h-9 w-9" />
        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-5 font-semibold text-ink">Conversation</p>
          <p className="mt-0.5 flex items-center text-[12px] leading-4 text-ink-3">
            <span className="truncate" title={stageLabel}>{stageLabel}</span>
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-0.5">
          <button type="button" className="icon-btn" disabled={busy && !runError}
            onClick={request ? () => { clearRequest(); setDraft(""); setAttachedNotes([]); } : reset} aria-label="Start a new conversation" title="New conversation">
            <PlusIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
          <button type="button" className="icon-btn" onClick={() => onOpenHistory(threadId)}
            aria-label="Conversation history" title="Conversation history">
            <ClockIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
          <span aria-hidden="true" className="mx-1 h-5 w-px bg-line" />
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close conversation">
            <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
        </div>
      </header>
      <PaneSwitcher />
      {notesArtifact && <ConversationReviewNotes systemId={systemId} artifact={notesArtifact}
        selected={selectedNotes} onToggle={toggleNote} openTarget={reviewNotesTarget} watching={busy} refreshKey={lastMessage?.id ?? messageId}
        disabled={busy || readOnly || requestNotesLocked || Boolean(request?.readOnly)} />}
      {noteError && <p role="alert" className="shrink-0 px-4 py-2 text-[12px] text-danger-700">{noteError}</p>}

      <div ref={threadRef} onScroll={(event) => {
        const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
        followTail.current = scrollHeight - scrollTop - clientHeight < 48;
      }} className="relative min-h-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain px-4 py-5">
        {!request && !messages?.length && !queuedText && !reply && !loadingThread && !threadError && !busy && !decisions.length && (
          <p className="py-12 text-center text-[13px] text-ink-3">No messages yet</p>
        )}
        {inBuild && decisions.length > 0 && <details open={decisionId ? true : undefined}
          className="mt-4 rounded-ctl border border-line px-3 py-2.5 text-[13px]">
          <summary className="cursor-pointer font-semibold">Build decisions · {decisions.filter((item) => !item.answer).length} unanswered</summary>
          <ul className="mt-1 divide-y divide-line">
            {decisions.map((item) => <li key={item.id} className="space-y-1 py-2">
              <p className="leading-5">{item.question}</p>
              {item.answer && <p className="whitespace-pre-wrap break-words text-ink-2"><strong>Saved answer</strong> · {item.answer}</p>}
              {buildDecisions.currentData.can_answer && <button type="button" className="link"
                disabled={savingAnswer.isLoading || busy} onClick={() => selectDecision(item.id)}>
                {item.answer ? "Update answer" : "Answer question"}
              </button>}
            </li>)}
          </ul>
        </details>}
        {inBuild && buildDecisions.isError && <p role="alert" className="hint mt-4">
          Could not load Build decisions. <button type="button" className="link" onClick={buildDecisions.refetch}>Retry</button>
        </p>}

        <div>
          {threadId && !thread && !threadError && <p className="hint mt-4">Loading messages…</p>}
          {threadError && <p className="hint mt-4" role="alert">Could not load this conversation. <button className="link" type="button" onClick={refetch}>Retry</button></p>}
          {messages?.map((message) => (
            <Message key={message.id} own={message.sender_type === "user"}
              latestReply={message === lastMessage && message.sender_type === "agent"}>
              {message.sender_type === "user" ? (
                <div>
                  {thread?.view_key?.startsWith("build-decisions-") && message.question_reason &&
                    <p className="mb-1 text-xs font-semibold">{message.question_reason}</p>}
                  <p className="whitespace-pre-wrap break-words">{message.body}</p>
                </div>
              ) : <GroundedReply body={message.body} files={files} onOpenFile={onOpenFile} />}
              {!request && message.requirement_change && (
                <RequirementProposal proposal={message.requirement_change}
                  current={message.requirement_change.artifact_id === workflowState?.artifacts.requirement_baseline?.artifact_id}
                  onOpen={() => onRequirementProposal(message.requirement_change, threadId)} />
              )}
              {(message.artifact_ids ?? []).map((id) => {
                const file = files.find((item) => item.id === id);
                return file ? <button key={id} type="button" className="link mt-2 block max-w-full text-left [overflow-wrap:anywhere]" onClick={() => onOpenFile(file)}>{file.name}</button> : null;
              })}
            </Message>
          ))}
          {queuedText && !promptSaved && !replySaved && <Message own>{queuedText}</Message>}
          {reply && !replySaved && <Message>
            <div data-streaming-reply aria-live="off">
              <GroundedReply body={reply} files={files} onOpenFile={onOpenFile} />
              <span className="mt-1 inline-block h-2 w-2 animate-pulse rounded-full bg-ai-600" aria-hidden="true" />
            </div>
          </Message>}
          {busy && !reply && !replySaved && !runError && <p className="hint mt-4 flex items-center gap-2" role="status">
            <Spinner size={14} /> {run?.status === "queued" ? "Waiting for AIAE…" : "AIAE is preparing a response…"}
          </p>}
          {stopped && <p role="status" className="hint mt-3">Response stopped.</p>}
        </div>
        <ProjectFileUpload systemId={systemId} pickerRef={pickerRef}
          onUploaded={(file) => setAttached((items) => [...items, { id: file.id, name: file.original_filename }])} />
      </div>

      {request && <LinkedChangeRequest key={attachmentKey} systemId={systemId} request={request} workflowState={workflowState}
        draft={draft} setDraft={setDraft} notes={selectedNotes} onRemoveNote={removeNote} onLockNotes={setRequestNotesLocked}
        onView={() => showDockPane("details")} onClear={clearRequest} />}

      {!request && <div className="relative shrink-0 border-t border-line bg-n-25 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        {runError && <p role="alert" className="hint mb-2">
          Could not check the reply. <button type="button" className="link" onClick={refetchRun}>Retry</button>
        </p>}
        {error && <p role="alert" className="mb-2 text-[13px] text-danger-700">{error}</p>}
        {answerSaved && <p role="status" className="hint mb-2">Answer saved. Build will read it when the next run starts.</p>}
        {decisionId && <div className="mb-2 flex items-start justify-between gap-2 rounded-ctl bg-ai-50 px-3 py-2.5 text-[13px]">
          <div><p className="text-xs text-ink-3">Answering a Build decision</p>
            <p className="mt-1 font-semibold">{decision?.question ??
              (buildDecisions.isFetching ? "Loading question…" : "This question is unavailable.")}</p></div>
          <button type="button" className="icon-btn" disabled={savingAnswer.isLoading}
            aria-label="Dismiss Build decision" onClick={() => selectDecision(null)}>
            <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
        </div>}
        {!decisionId && linkedContext && dismissedContext !== contextKey && <div className="mb-2">
          <ConversationLinkCard {...linkedContext} label="Discussing" onView={onClose}>
            <button type="button" className="icon-btn" aria-label="Dismiss discussion card" title="Dismiss discussion card"
              onClick={() => setDismissedContext(contextKey)}>
              <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </button>
          </ConversationLinkCard>
        </div>}
        {readOnly && !decisionId ? (
          <button type="button" className="btn btn--secondary w-full" onClick={reset}>Start a new conversation</button>
        ) : (
          <>
            <ReviewNoteAttachments notes={selectedNotes} onRemove={removeNote} disabled={busy} />
            {!decisionId && attached.length > 0 && <ul className="mb-2 flex flex-wrap gap-2">
              {attached.map((file) => (
                <li key={file.id} className="tag">
                  {file.name}
                  <button type="button" onClick={() => setAttached((items) => items.filter((item) => item.id !== file.id))}
                    aria-label={`Remove ${file.name} from this message`}>
                    <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
                  </button>
                </li>
              ))}
            </ul>}
            <div className="flex items-end gap-1.5 rounded-xl border border-line-strong bg-surface p-1.5 shadow-xs transition-[border-color,box-shadow] duration-200 focus-within:border-blue-600 focus-within:ring-2 focus-within:ring-blue-100">
              {!decisionId && <button type="button" className="icon-btn shrink-0" aria-label="Attach a file" title="Attach a file"
                onClick={() => pickerRef.current?.click()}>
                <PaperClipIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              </button>}
              <textarea ref={inputRef} rows={1} maxLength={decisionId ? 2000 : Math.max(0, 10000 - noteContext.length)}
                className="max-h-[120px] min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2.5 text-[14px] leading-5 text-ink outline-none placeholder:text-ink-3"
                placeholder={decisionId ? "Type your answer…" : selectedNotes.length ? "Answer the attached items…" : "Message AIAE…"} value={draft}
                disabled={savingAnswer.isLoading} onChange={(event) => { setDraft(event.target.value); setAnswerSaved(false); }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    void send(draft);
                  }
                }} aria-label={decisionId ? "Answer the Build decision" : "Ask AIAE about this system"} />
              {runId && !decisionId ? <button type="button" onClick={stop} disabled={stopping.isLoading || Boolean(run?.cancel_requested_at)}
                aria-label="Stop responding" title="Stop responding"
                className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-ink text-surface disabled:opacity-40">
                <StopIcon className="h-5 w-5" aria-hidden="true" fill="currentColor" />
              </button> : <button type="button" onClick={() => send(draft)} disabled={!draft.trim() || (decisionId
                ? !decision || savingAnswer.isLoading || !buildDecisions.currentData?.can_answer : busy || loadingThread)}
                aria-label={decisionId ? "Save answer" : "Send"} title={decisionId ? "Save answer" : "Send"}
                className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-primary text-white shadow-xs enabled:hover:bg-primary-hover disabled:opacity-35">
                <ArrowUpIcon className="h-5 w-5" aria-hidden="true" strokeWidth={2.25} />
              </button>}
            </div>
          </>
        )}
        <p className="mt-2.5 flex items-start justify-center gap-1.5 text-center text-[11px] leading-4 text-ink-3">
          <ShieldCheckIcon className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
          AIAE answers from this system’s documents and decisions. Approvals stay with the assigned reviewers.
        </p>
      </div>}
    </aside>
  );
}

function RequirementProposal({ proposal, current, onOpen }) {
  return (
    <div className="mt-3 space-y-2 border-t border-line pt-3">
      <p className="text-xs font-medium text-ink-3">{proposal.requirement_id} · Version {proposal.revision}</p>
      <p className="text-sm text-ink">{proposal.change}</p>
      {current ? <button type="button" className="btn btn--secondary btn--sm" onClick={onOpen}>
        Use as change request
      </button> : <p className="hint">This proposal applies to an earlier version.</p>}
    </div>
  );
}

function LinkedChangeRequest({ systemId, request, workflowState, onView, onClear, draft, setDraft, notes = [], onRemoveNote, onLockNotes }) {
  const { artifactId, command, href, revision, item, task, revisionCommand } = request;
  useEffect(() => () => onLockNotes(false), [onLockNotes]);
  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState(null);
  const [submittedId, setSubmittedId] = useState(null);
  const [runId, setRunId] = useState(null);
  const [revisionRunId, setRevisionRunId] = useState(null);
  const [startingRevision, setStartingRevision] = useState(false);
  const key = useRef(null);
  const [submit, submitting] = useCreateAgentRunMutation();
  const [save, saving] = useRequestArtifactChangesMutation();
  const [applyRequirement, applying] = useApplyRequirementChangeMutation();
  const [appliedId, setAppliedId] = useState(null);
  const previous = useGetArtifactChangeRequestsQuery({ systemId, artifactId }, { skip: Boolean(command) || request.readOnly });
  const [finished, setFinished] = useState(null);
  const status = useGetAgentRunQuery({ systemId, runId }, { skip: !runId || Boolean(finished), pollingInterval: 1800 });
  useEffect(() => {
    if (!TERMINAL.has(status.currentData?.status)) return;
    const timer = setTimeout(() => setFinished(status.currentData), 0);
    return () => clearTimeout(timer);
  }, [status.currentData]);
  const run = finished ?? status.currentData;
  const failed = run?.status === "failed" || run?.status === "cancelled";
  const waiting = runId && !TERMINAL.has(run?.status);
  const sent = submitted && (!runId || run?.status === "waiting_human" || run?.status === "completed");
  const itemId = item?.id ?? task?.task_id;
  const noteContext = reviewNoteContext(notes);
  const prefix = request.attachmentPrefix ?? (itemId ? `${itemId} · ` : request.section ? `${request.section} · ` : "");
  const history = (request.readOnly ? request.comments : previous.currentData ?? [])
    .filter((entry) => !prefix || entry.comment.startsWith(prefix));
  const followUpSaved = !command && (sent || history.length > 0);
  const selectedRequestId = submittedId ?? request.feedbackId;
  const savedFollowUp = selectedRequestId
    ? history.find((entry) => entry.id === selectedRequestId)
    : history[0];
  const draftRequestId = submittedId ?? savedFollowUp?.id;
  const trackedRunId = revisionRunId ?? savedFollowUp?.draft_run_id;
  const latestArtifact = workflowState?.artifacts[request.kind];
  const currentVersion = latestArtifact?.artifact_id === artifactId;
  const { currentData: workingDraft } = useGetRequirementWorkingDraftQuery({ systemId, artifactId }, {
    skip: !request.canDraftRequirement || !currentVersion,
  });
  const applied = Boolean(draftRequestId && (appliedId === draftRequestId || workingDraft?.changes.some(
    (change) => change.feedback_id === draftRequestId,
  )));
  const draftPath = request.revisionHref ?? `/systems/${systemId}/requirements/review`;
  const workingDraftHref = `${draftPath}${draftPath.includes("?") ? "&" : "?"}draft=${artifactId}`;
  const runs = workflowState?.runs ?? [];
  const decisionIndex = runs.findIndex((candidate) => runId
    ? candidate.id === runId
    : candidate.action === command?.action && candidate.conversation_id === command?.conversation_id);
  const revisionRun = trackedRunId
    ? runs.find((candidate) => candidate.id === trackedRunId)
    : runs.slice(0, decisionIndex < 0 ? 0 : decisionIndex).find((candidate) =>
      candidate.action === revisionCommand?.action &&
      (!revisionCommand.conversation_id || candidate.conversation_id === revisionCommand.conversation_id));
  const revisionStatus = revisionRun?.status ?? savedFollowUp?.draft_run_status;
  const revisionRunning = startingRevision || Boolean(trackedRunId && !revisionStatus) ||
    ["queued", "running"].includes(revisionStatus);
  const revisionFailed = ["failed", "cancelled"].includes(revisionStatus);
  const revised = Boolean((command || trackedRunId) && !currentVersion && latestArtifact?.revision > revision &&
    (!revisionRun?.conversation_id || latestArtifact.conversation_id === revisionRun.conversation_id));
  const readyToRevise = Boolean(command && (sent || request.readOnly) && currentVersion &&
    revisionCommand && workflowState?.current_stage === request.stage);
  const canApply = Boolean(request.canDraftRequirement && followUpSaved && currentVersion && draftRequestId && !applied);
  const hasActiveRun = runs.some(({ status }) => ["queued", "running"].includes(status));
  const revisionComplete = ["completed", "waiting_human"].includes(revisionStatus);
  const disabled = submitting.isLoading || saving.isLoading || Boolean(waiting || sent);

  const generateRevision = async () => {
    if (!readyToRevise || revisionRunning || revisionComplete || hasActiveRun) return;
    setError("");
    setStartingRevision(true);
    try {
      const result = await submit({
        systemId,
        command: revisionCommand,
        idempotencyKey: `revision-${artifactId}-${revisionRun?.id ?? "initial"}`,
      }).unwrap();
      setRevisionRunId(result.id);
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not start the revision."));
    } finally {
      setStartingRevision(false);
    }
  };

  const applyChange = async () => {
    if (!canApply || applying.isLoading) return;
    setError("");
    try {
      await applyRequirement({ systemId, artifactId, requestId: draftRequestId }).unwrap();
      setAppliedId(draftRequestId);
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not apply the change to the working draft."));
    }
  };

  const send = async (event) => {
    event.preventDefault();
    const message = draft.trim();
    if (!message || disabled) return;
    const comment = prefix + noteContext + message;
    onLockNotes(true);
    if (key.current?.comment !== comment || failed) key.current = { comment, id: createUuid() };
    setError("");
    try {
      if (command) {
        const result = await submit({ systemId, idempotencyKey: key.current.id,
          command: { ...command, comment } }).unwrap();
        setFinished(null);
        setRunId(result.id);
      } else {
        const saved = await save({ systemId, artifactId, id: key.current.id, comment }).unwrap();
        setSubmittedId(saved.id);
      }
      setSubmitted(comment);
      setDraft("");
    } catch (cause) {
      onLockNotes(false);
      setError(getErrorMessage(cause, "Could not send the change request."));
    }
  };

  return (
    <section aria-label="Linked change request" className="shrink-0 border-t border-line px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
      <ReviewNoteAttachments notes={notes} onRemove={onRemoveNote} disabled={disabled} />
      <div aria-label="Attached review items" className="max-h-48 space-y-2 overflow-y-auto">
        {(request.attachments ?? [request]).map((attachment) => <ConversationLinkCard key={requestKey(attachment)}
          title={requestLabel(attachment)} label={request.readOnly || sent ? "Change request" : "Requesting changes"}
          revision={attachment.revision} href={attachment.href} onView={(event) => {
            if (attachment.onView) { event.preventDefault(); attachment.onView(); }
            onView();
          }}>
          <button type="button" className="icon-btn" aria-label={`Remove ${requestLabel(attachment)} attachment`}
            title="Remove attachment" onClick={() => onClear(requestKey(attachment))}
            disabled={submitting.isLoading || saving.isLoading || Boolean(waiting)}>
            <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
        </ConversationLinkCard>)}
      </div>
      <div aria-live="polite" className="max-h-48 overflow-y-auto">
        {previous.isError && <p className="hint mt-2" role="alert">
          Could not load previous requests. <button className="link" type="button" onClick={previous.refetch}>Retry</button>
        </p>}
        {[...history].reverse().filter((item) => item.comment !== submitted).map((item) =>
          <Message own key={item.id}><p className="whitespace-pre-wrap break-words">{item.comment}</p></Message>
        )}
        {submitted && !failed && <Message own><p className="whitespace-pre-wrap break-words">{submitted}</p></Message>}
        {waiting && !status.isError && <p role="status" className="hint mt-2 flex gap-2">
          <Spinner size={15} /> Recording feedback…
        </p>}
      </div>
      {(followUpSaved || readyToRevise || revised || revisionRunning) && (
        <div className="mt-3 rounded-ctl border border-line bg-n-25 p-3">
          {followUpSaved && !revisionRunning && !revised && <>
            <p role="status" className="text-sm font-semibold">
              {applied && currentVersion ? "Applied to the working draft" : "Feedback saved"}
            </p>
            <p className="hint mt-1">
              {(canApply || applied) && currentVersion
                ? "Submit the working draft when the changes are ready for review."
                : `This request is linked to Version ${revision}.`}
            </p>
            {applied && currentVersion && <Link to={workingDraftHref} onClick={onView} className="link mt-2 inline-flex text-sm font-medium">
              View working draft
            </Link>}
            {request.requirementsHref && (
              <Link to={request.requirementsHref} onClick={onView} className="link mt-2 inline-flex text-sm font-medium">
                Review approved requirements
              </Link>
            )}
          </>}
          {revisionRunning && (
            <p className="flex items-start gap-2 text-sm font-medium" role="status">
              <Spinner size={15} /> {describeRun(revisionRun) || "Starting revision…"}
            </p>
          )}
          {revised && !revisionRunning && <>
            <p role="status" className="text-sm font-semibold text-success-700">
              Version {latestArtifact.revision} is {isApproved(latestArtifact) ? "approved" : "ready for review"}.
            </p>
            <Link to={request.revisionHref ?? href} onClick={onView} className="link mt-2 inline-flex text-sm font-medium">
              Open version {latestArtifact.revision}
            </Link>
          </>}
          {readyToRevise && revisionComplete && !revisionRunning && !revised && (
            <p role="status" className="hint">The revision run finished. This view still shows Version {revision}.</p>
          )}
          {canApply && !revisionRunning && !revisionComplete && (
            <>
              {error && <p role="alert" className="mt-2 text-sm text-danger-700">{error}</p>}
              <button type="button" className="btn btn--primary btn--sm mt-2"
                onClick={applyChange} disabled={applying.isLoading}>
                {applying.isLoading ? "Applying change…" : "Apply change"}
              </button>
            </>
          )}
          {readyToRevise && !revisionRunning && !revisionComplete && (
            <>
              <p className="text-sm font-semibold">{revisionFailed ? "Revision did not finish" : "Feedback recorded"}</p>
              <p className="hint mt-1">{revisionFailed
                ? "Your feedback is saved. You can retry the draft or edit the requirement directly."
                : `Use this feedback to create Version ${revision + 1} for review.`}</p>
              {error && <p role="alert" className="mt-2 text-sm text-danger-700">{error}</p>}
              <button type="button" className="btn btn--primary btn--sm mt-2"
                onClick={generateRevision} disabled={hasActiveRun}>
                {revisionFailed ? "Retry revision" : "Generate revised version"}
              </button>
            </>
          )}
        </div>
      )}
      {!request.readOnly && !sent && <form onSubmit={send} className="mt-3">
        {(error || failed) && <p role="alert" className="mb-2 text-sm text-danger-700">{error || run.current_message || "Could not save the request."}</p>}
        {status.isError && <p role="alert" className="hint mb-2">Could not check the request. <button className="link" type="button" onClick={status.refetch}>Retry</button></p>}
        <label className="sr-only" htmlFor="change-request-note">Describe the requested changes</label>
        <div className="flex items-end gap-1.5 rounded-3xl border border-line-strong bg-surface p-1.5 pl-3 shadow-md focus-within:border-ai-500">
          <textarea id="change-request-note" rows={2} autoFocus
            className="max-h-28 min-w-0 flex-1 resize-y bg-transparent py-2 text-sm leading-5 text-ink outline-none placeholder:text-ink-3"
            value={draft} maxLength={Math.max(0, 4000 - prefix.length - noteContext.length)} disabled={disabled} onChange={(event) => setDraft(event.target.value)}
            placeholder={notes.length ? "Answer the attached items…" : "What should change?"} />
          <button type="submit" disabled={disabled || !draft.trim()} aria-label="Send request" title="Send request"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-primary text-white shadow-sm enabled:hover:bg-primary-hover disabled:opacity-35">
            <ArrowUpIcon className="h-5 w-5" aria-hidden="true" strokeWidth={2.25} />
          </button>
        </div>
        <p className="mt-2 text-center text-xs text-ink-3">This message is saved as a change request for the linked version.</p>
      </form>}
    </section>
  );
}

function ConversationLinkCard({ title, label, revision, href, onView, children }) {
  const caption = (
    <>
      <span className="block text-[11px] text-ink-3">{label}{revision != null && ` · Version ${revision}`}</span>
      <span className="block break-words text-sm font-semibold text-ink">{title}</span>
    </>
  );
  return (
    <div className="flex items-center gap-2 rounded-lg border border-line bg-surface px-3 py-2">
      <DocumentTextIcon className="h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" {...ICON} />
      {href ? (
        <Link to={href} onClick={onView} className="flex min-w-0 flex-1 items-center gap-2 hover:underline">
          <span className="min-w-0 flex-1">{caption}</span>
          {(!children || label === "Discussing") && <ArrowRightIcon className="h-4 w-4 shrink-0 text-blue-700" aria-hidden="true" {...ICON} />}
        </Link>
      ) : <span className="min-w-0 flex-1">{caption}</span>}
      {children}
    </div>
  );
}

function Message({ own, latestReply, children }) {
  return (
    <div data-latest-reply={latestReply || undefined} className={`mb-5 flex w-full min-w-0 items-start gap-2.5 last:mb-0 ${own ? "justify-end" : ""}`}>
      {!own && <ChatLogo className="mt-0.5 h-7 w-7" />}
      <div className={`min-w-0 text-[14px] leading-6 text-ink [overflow-wrap:anywhere] ${own ? "max-w-[86%] rounded-2xl rounded-tr-md border border-blue-100 bg-blue-50 px-3.5 py-2.5" : "flex-1 pt-0.5"}`}>
        {!own && <p className="mb-1 text-[12px] leading-5 font-semibold text-ink">AIAE</p>}
        {children}
      </div>
    </div>
  );
}
