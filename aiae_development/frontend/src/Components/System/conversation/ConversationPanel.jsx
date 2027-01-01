import { runInterval } from "../Lifecycle/Shared/state/streamHealth.js";
import useConnectedRun from "../Lifecycle/Shared/state/useConnectedRun.js";
import { canEditSection } from "../Lifecycle/Shared/state/reviewAuthority.js";
import { useSelector } from "react-redux";
import { requestKey, requestLabel, selectedRevision } from "../../../util/reviewWorkspace.js";
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useDispatch } from "react-redux";
import {
  ArrowRightIcon,
  ArrowUpIcon,
  ArrowsPointingInIcon,
  ArrowsPointingOutIcon,
  StopIcon,
  ClockIcon,
  DocumentTextIcon,
  PaperClipIcon,
  PlusIcon,
  ShieldCheckIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import axiosClient from "../../../app/api/axiosClient.js";
import { createUuid } from "../../../util/createUuid.js";
import { selectAuthUser } from "../../../features/auth/authSlice.js";
import { getErrorMessage } from "../../../features/auth/authUtils.js";
import {
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useGetAgentRunQuery,
  useGetAgentRunEventsQuery,
  useGetConversationQuery,
  useGetConversationsQuery,
  useGetReviewVersionsQuery,
  useRequestArtifactChangesMutation,
  useGetRevisionImpactQuery,
  useGetBuildDecisionsQuery,
  useAnswerBuildDecisionMutation,
  contextApi,
} from "../Lifecycle/Shared/state/contextApi.js";
import { isProjectConversation, isProjectWideConversation, projectConversation, separateConversation } from "./projectConversation.js";
import { useExit } from "../../../util/useExit.js";
import PaneSwitcher from "../../../util/PaneSwitcher.jsx";
import { getDockSnapshot, registerDockConversation, setDockChatLabel, showDockPane } from "../../../util/dockedPanels.js";
import { canApproveReview, namedReviewerIds } from "../Lifecycle/Shared/state/reviewAuthority.js";
import { mapSystemMember } from "../../../features/systems/systemMappers.js";
import ChatLogo from "../../../util/ChatLogo.jsx";
import { Spinner } from "../../../util/Loader.jsx";
import { GroundedReply } from "../Lifecycle/Shared/ReviewDocument.jsx";
import { isTechnicalBuildPause } from "../Lifecycle/Build/buildPresentation.js";
import { dataDesignRunStep, isActiveRun, isApproved, isBuildExecution, lifecycleViews, needsRecheck } from "../Lifecycle/Shared/stages.js";
import ProjectFileUpload from "../Files/ProjectFileUpload.jsx";
import ConversationReviewNotes, { ReviewNoteAttachments } from "./ConversationReviewNotes.jsx";
import { reviewNoteTitles, supportsReviewNotes } from "../Lifecycle/Shared/reviewNotes.js";
import { useReviewQuestions } from "./useReviewQuestions.js";
import { savedSuggestions, useReviewRuns } from "./useReviewRuns.js";
import { composeReviewReply, reviewChatItems, reviewChatTurn, reviewCounts } from "../Lifecycle/Shared/reviewNoteAnswers.js";
import { reviewNoteContext } from "../Lifecycle/Requirements/requirementNotes.js";
import ApprovalAction from "../Lifecycle/Shared/ApprovalAction.jsx";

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

function waitingForChat(chatRunId, loadingThread, threadError, busy, threadId, mode) {
  // A new separate thread needs its server ID before another turn can join it.
  return Boolean(chatRunId || (loadingThread && !threadError) || (busy && !threadId && mode === "separate"));
}

export default function ConversationPanel({
  system,
  stageKey,
  moduleName,
  stageIndex,
  stageTotal,
  files,
  initialConversationId,
  answerTarget,
  onViewAnswer,
  startNew = false,
  ask = "",
  request,
  workflowState,
  reviewNotesSource,
  reviewNotesTarget,
  linkedContext,
  onClearRequest,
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
  const pointerKey = `aiae-project-conversation:${systemId}:${system.workingVersionId}`;
  const [mode, setMode] = useState(initialConversationId ? "history" : startNew ? "separate" : "project");
  const [initial] = useState(() => initialConversationId || startNew
    ? { conversationId: initialConversationId }
    : readPointer(pointerKey));
  const [conversationId, setConversationId] = useState(initial.conversationId);
  const [chatRunId, setRunId] = useState(initial.runId);
  const [streamingRunId, setStreamingRunId] = useState(null);
  const [draft, setDraft] = useState(ask || request?.draft || "");
  useEffect(() => {
    if (!request?.draft) return;
    const timer = setTimeout(() => setDraft(request.draft), 0);
    return () => clearTimeout(timer);
  }, [request?.draft]);
  const [chatText, setQueuedText] = useState("");
  const replyCursor = useRef(null);
  const [reply, setReply] = useState("");
  const [messageId, setMessageId] = useState(null);
  const [replyId, setReplyId] = useState(null);
  const [stopped, setStopped] = useState(false);
  const [attached, setAttached] = useState([]);
  const [attachmentQueue, setAttachmentQueue] = useState({ pending: 0, uploading: false });
  const reportAttachmentQueue = useCallback((pending, uploading) => setAttachmentQueue({ pending, uploading }), []);
  const [attachedNotes, setAttachedNotes] = useState([]);
  const [noteError, setNoteError] = useState("");
  const [requestNotesLocked, setRequestNotesLocked] = useState(false);
  const requestedNotesArtifact = supportsReviewNotes(request?.kind)
    ? { artifact_id: request.artifactId, revision: request.revision, kind: request.kind, title: reviewNoteTitles[request.kind] } : null;
  const displayedNotes = reviewNotesSource && (!requestedNotesArtifact ||
    (requestedNotesArtifact.artifact_id === reviewNotesSource.artifact_id && requestedNotesArtifact.revision === reviewNotesSource.revision))
    ? reviewNotesSource : null;
  const notesArtifact = displayedNotes ?? requestedNotesArtifact ?? (stageKey === "requirements" && workflowState?.artifacts.requirement_baseline
    ? { ...workflowState.artifacts.requirement_baseline, kind: "requirement_baseline", title: "Business requirements" } : null);
  const review = useReviewQuestions(systemId, notesArtifact);
  const [surface, setSurface] = useState(reviewNotesTarget ? "questions" : "chat");
  const { active, scoped, submit: submitReview, finish: finishReview, clear: clearReviews } = useReviewRuns(notesArtifact);
  const reviewResult = chatRunId ? null : active;
  const runId = chatRunId ?? reviewResult?.runId;
  const queuedText = reviewResult?.bodySent ?? chatText;
  const usingQuestions = Boolean(notesArtifact && surface === "questions");
  const change = scoped.findLast((job) => job.changeRunId);
  const openQuestionCount = review.error || review.loading ? 0 : reviewCounts(review.groups).open;
  const reviewTab = notesArtifact?.kind === "context_package" ? "Decisions" : "Questions";
  useEffect(() => {
    if (!reviewNotesTarget) return;
    const frame = requestAnimationFrame(() => setSurface("questions"));
    return () => cancelAnimationFrame(frame);
  }, [reviewNotesTarget]);
  useEffect(() => {
    if (!attachmentKey) return;
    const frame = requestAnimationFrame(() => setSurface("chat"));
    return () => cancelAnimationFrame(frame);
  }, [attachmentKey]);
  const selectedNotes = attachedNotes.filter((note) => note.artifactId === notesArtifact?.artifact_id &&
    note.revision === notesArtifact?.revision && Boolean(note.draft) === Boolean(notesArtifact?.draft) &&
    (!notesArtifact?.groups || notesArtifact.groups.some((group) => group.notes.some((item) => item.id === note.id && item.text === note.text))));
  const noteContext = reviewNoteContext(selectedNotes);
  const [error, setError] = useState("");
  const [decisionId, setDecisionId] = useState(null);
  const [answerSaved, setAnswerSaved] = useState(false);
  const { inBuild, buildDecisions, answerDecision, savingAnswer, blockingIds, decisions, decision } =
    useBuildDecisions(systemId, stageKey, workflowState, request, decisionId);
  const [submit, mutation] = useCreateAgentRunMutation();
  const [cancel, stopping] = useCancelAgentRunMutation();
  // Match the sidebar exit duration in theme.css before unmounting the chat.
  const [closing, closeConversation] = useExit(close, 440);
  const onClose = useCallback(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) close();
    else closeConversation();
  }, [close, closeConversation]);
  const paneRef = useRef(null);
  const [expanded, setExpanded] = useState(false);
  const paneIsRequest = useRef(Boolean(request));
  useLayoutEffect(() => setDockChatLabel(false), []);
  const paneClose = useRef(onClose);
  useLayoutEffect(() => { paneClose.current = onClose; });
  useEffect(() => {
    const onKey = (event) => {
      if (event.key !== "Escape" || event.defaultPrevented) return;
      const dock = getDockSnapshot();
      if (dock.hasDetails && (document.body.dataset.dockSplit === "true"
        ? !paneRef.current?.contains(document.activeElement) : dock.front !== "chat")) return;
      const blocking = [...document.querySelectorAll('[role="menu"], [aria-modal="true"]')]
        .some((element) => element.getClientRects().length);
      if (!blocking) {
        event.preventDefault();
        if (expanded && paneRef.current?.querySelector("[data-chat-expand]")?.getClientRects().length) {
          setExpanded(false);
        } else {
          paneClose.current();
        }
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [expanded]);
  const threadRef = useRef(null);
  const followTail = useRef(true);
  const inputRef = useRef(null);
  const pickerRef = useRef(null);
  const { currentData: run, isError: runError, refetch: refetchRun } = useGetAgentRunQuery(
    { systemId, runId },
    { skip: !runId, pollingInterval: runId === streamingRunId ? 10000 : 1800 },
  );
  const projectThreads = useGetConversationsQuery({
    systemId, versionId: system.workingVersionId, viewKey: projectConversation, status: "open",
  }, { skip: mode !== "project" || !system.workingVersionId });
  const defaultThread = projectThreads.currentData?.items?.findLast((item) =>
    item.view_key === projectConversation && item.system_version_id === system.workingVersionId && item.status === "open");
  const threadId = run?.conversation_id || conversationId || (mode === "project" ? defaultThread?.id : undefined);
  const { currentData: thread, isError: threadError, refetch } = useGetConversationQuery(
    { systemId, conversationId: threadId },
    { skip: !threadId, refetchOnFocus: usingQuestions, refetchOnMountOrArgChange: true },
  );
  const messages = thread?.messages.items;
  const lastMessage = messages?.at(-1);
  const proposalKind = lastMessage?.stage_change?.kind ?? "requirement_baseline";
  const proposal = lastMessage?.requirement_change ?? lastMessage?.stage_change;
  const proposalArtifact = workflowState?.artifacts[proposalKind];
  const replySaved = messages?.some((message) =>
    (replyId && message.id === replyId) || (messageId && message.reply_to_message_id === messageId)
  );
  const promptSaved = messageId ? messages?.some((message) => message.id === messageId)
    : lastMessage?.sender_type === "user" && lastMessage.body === queuedText;
  const busy = mutation.isLoading || Boolean(chatRunId || active);
  const aiWorkActive = Boolean(workflowState?.runs?.some((item) => item.action !== "chat" && ["queued", "running"].includes(item.status)));
  const loadingThread = Boolean(threadId && !thread);
  const authPerson = useSelector(selectAuthUser);
  const stageKinds = { context: "context_package", requirements: "requirement_baseline", data_design: "data_mapping_feasibility", solution_design: "architecture_design", test_cases: "test_case_baseline", interactive_prototype: "html_prototype", synthetic_data: "synthetic_dataset", planning: "implementation_plan", build: "build_candidate", test: "final_test_report" };
  const threadSection = isProjectConversation(thread?.view_key) && !isProjectWideConversation(thread.view_key)
    ? thread.view_key.slice("project-conversation:".length) : undefined;
  const sectionKind = threadSection ?? linkedContext?.kind ?? stageKinds[stageKey];
  const sideBySideReview = ["requirement_baseline", "test_case_baseline", "implementation_plan", "build_candidate"].includes(sectionKind);
  const closeIfOverlay = !sideBySideReview ? onClose : undefined;
  useLayoutEffect(() => registerDockConversation(paneRef.current, paneIsRequest.current, sideBySideReview), [sideBySideReview]);
  const requestReadOnly = request && !canEditSection(system, authPerson, request.kind);
  const sectionReadOnly = !canEditSection(system, authPerson, sectionKind);
  const notesReadOnly = !canEditSection(system, authPerson, notesArtifact?.kind);
  const canUpload = canEditSection(system, authPerson, "context_package");
  const readOnly = threadError || Boolean(thread) && (
    thread.status !== "open" ||
    thread.system_version_id !== system.workingVersionId ||
    !isProjectConversation(thread.view_key)
  );
  const dispatch = useDispatch();
  const activeProposal = !readOnly && !request && !lastMessage?.change_run_id && proposal?.artifact_id &&
    proposal.artifact_id === proposalArtifact?.artifact_id;
  const stageLabel = `${moduleName} · Stage ${stageIndex} of ${stageTotal}`;

  useEffect(() => {
    if (!runId) return;
    const base = axiosClient.defaults.baseURL?.replace(/\/$/, "") ?? "";
    const stream = new EventSource(`${base}/systems/${systemId}/agent-runs/${runId}/events/stream`, {
      withCredentials: true,
    });
    let disposed = false;
    stream.onopen = () => { if (!disposed) setStreamingRunId(runId); };
    stream.onerror = () => { if (!disposed) setStreamingRunId(null); };
    stream.addEventListener("message_accepted", (event) => {
      const { message_id, conversation_id } = JSON.parse(event.data).payload;
      setMessageId(message_id);
      setConversationId(conversation_id);
      if (mode === "project") writePointer(pointerKey, { conversationId: conversation_id, runId });
    });
    stream.addEventListener("chat_delta", (event) => {
      if (disposed) return;
      const { payload: { text }, sequence } = JSON.parse(event.data);
      if (typeof text !== "string") return;
      if (Number.isSafeInteger(sequence)) {
        if (replyCursor.current?.runId === runId && replyCursor.current.sequence >= sequence) return;
        replyCursor.current = { runId, sequence };
      }
      setReply((current) => current + text);
    });
    stream.addEventListener("chat_completed", (event) => {
      const { chat_message_id, updated_display_artifact_id } = JSON.parse(event.data).payload;
      setReplyId(chat_message_id);
      if (updated_display_artifact_id) {
        dispatch(contextApi.util.invalidateTags([{ type: "Artifact", id: updated_display_artifact_id }]));
      }
    });
    for (const outcome of ["agent_run_completed", "agent_run_waiting", "workflow_failed", "agent_run_cancelled"]) {
      stream.addEventListener(outcome, () => {
        disposed = true;
        stream.close();
        setStreamingRunId(null);
        void refetchRun();
      });
    }
    return () => { disposed = true; stream.close(); };
  }, [dispatch, mode, pointerKey, refetchRun, runId, systemId]);

  useEffect(() => {
    if (!run || !TERMINAL.has(run.status)) return;
    let active = true;
    const finish = async () => {
      const refreshed = threadId ? await refetch() : null;
      if (!active) return;
      if (run.status === "completed" && reviewResult?.intent !== "suggest") {
        dispatch(contextApi.util.invalidateTags([
          { type: "Artifact", id: `review-answers-project:${systemId}` },
          { type: "Lifecycle", id: systemId },
          ...(reviewResult?.intent === "answer" ? [
            { type: "AgentRun", id: "LIST:" + systemId },
            { type: "Conversation", id: "LIST:" + systemId },
          ] : []),
        ]));
      }
      if (reviewResult) {
        finishReview(reviewResult, run, refreshed?.data?.messages?.items ?? [], messageId, replyId);
      }
      const savedId = run.conversation_id ?? conversationId;
      if (mode === "project") writePointer(pointerKey, { conversationId: savedId });
      setConversationId(savedId);
      setRunId(null);
      setQueuedText("");
      replyCursor.current = null;
      setReply("");
      setReplyId(null);
      setMessageId(null);
      setStopped(run.status === "cancelled");
      if (run.status === "failed" && !reviewResult) {
        setError(run.current_message || "AIAE could not finish this reply. You can ask again.");
      }
    };
    void finish();
    return () => { active = false; };
  }, [run, conversationId, dispatch, mode, pointerKey, refetch, systemId, threadId, reviewResult, finishReview, messageId, replyId]);

  useLayoutEffect(() => {
    const node = threadRef.current;
    if (node && followTail.current && (lastMessage || queuedText || reply || busy)) {
      node.scrollTop = node.scrollHeight;
    }
  }, [lastMessage, queuedText, reply, busy]);

  useLayoutEffect(() => {
    if (!answerTarget) return;
    const target = document.getElementById(`conversation-message-${answerTarget.id}`);
    if (!target || !threadRef.current?.contains(target)) return;
    followTail.current = false;
    target.scrollIntoView({ block: "center" });
    target.focus({ preventScroll: true });
  }, [answerTarget, messages]);

  useEffect(() => {
    if (!usingQuestions && !answerTarget && window.matchMedia("(pointer: fine)").matches) inputRef.current?.focus();
  }, [answerTarget, usingQuestions]);

  const removeNote = (id) => {
    setAttachedNotes((items) => items.filter((note) => note.id !== id));
    setNoteError("");
  };
  const toggleNote = (note) => {
    if (requestNotesLocked) return;
    if (selectedNotes.some((item) => item.id === note.id)) { removeNote(note.id); return; }
    const next = request ? [...selectedNotes, note] : [note];
    if (reviewNoteContext(next).length > (request ? 3000 : 8000)) {
      setNoteError("Attach fewer items so there is room for your answer.");
      return;
    }
    setAttachedNotes(next);
    setNoteError("");
    setSurface("chat");
  };

  const switchThread = (nextMode) => {
    const saved = nextMode === "project" ? readPointer(pointerKey) : {};
    setMode(nextMode);
    setConversationId(saved.conversationId ?? null);
    setRunId(saved.runId ?? null);
    setDraft("");
    setQueuedText("");
    replyCursor.current = null;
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
    clearReviews();
    setSurface("chat");
    inputRef.current?.focus();
  };

  const selectDecision = (id) => {
    setDecisionId(id);
    setDraft("");
    setAnswerSaved(false);
    setError("");
    inputRef.current?.focus();
  };

  const startChat = async (body, reviewIntent, reviewArtifactId, targetKind = sectionKind, documents = [], selection, retryKey) => {
    const existing = threadId && !readOnly && (!threadSection || threadSection === targetKind || isProjectWideConversation(thread?.view_key));
    const nextMode = existing || mode === "separate" ? mode : "project";
    const stage = Object.values(lifecycleViews).find((view) => view.kind === targetKind)?.stage ?? stageKey;
    const result = await submit({
      systemId,
      idempotencyKey: retryKey ?? createUuid(),
      command: {
        action: "chat",
        section_kind: targetKind,
        stage_key: stage,
        message: body,
        ...(existing ? { conversation_id: threadId } : {
          view_key: nextMode === "separate" ? separateConversation : projectConversation,
        }),
        ...(reviewIntent ? { review_intent: reviewIntent } : documents.length > 0 ? { artifact_ids: documents.map((file) => file.id) } : {}),
        ...(reviewArtifactId ? { review_artifact_id: reviewArtifactId } : {}),
        ...selection,
      },
    }).unwrap();
    setMode(nextMode);
    if (!existing) setConversationId(result.conversation_id ?? null);
    if (!reviewIntent) setRunId(result.id);
    if (nextMode === "project") {
      writePointer(pointerKey, { conversationId: result.conversation_id ?? (existing ? threadId : undefined), runId: result.id });
    }
    return result;
  };

  const sendReviewAnswer = (entries, intent) => {
    // Answers carry their own artifact/question context. A change-request
    // attachment must not lock questions raised while that request is open.
    if (notesReadOnly || !entries.length) return;
    setError("");
    setStopped(false);
    return submitReview(entries, intent, startChat);
  };

  const sendDecision = async (text) => {
    if (text.length > 2000) { setError("Use 2,000 characters or fewer."); return; }
    if (!text.trim() || !decision || !buildDecisions.currentData?.can_answer) return;
    setError("");
    try {
      const result = await answerDecision({
        systemId,
        scopeKey: buildDecisions.currentData.scope_key,
        decisionId: decision.id,
        answer: text.trim(),
      }).unwrap();
      selectDecision(null);
      setAnswerSaved(result.resumed ? "Answer saved. Build is queued to continue." : "Answer saved.");
    } catch (requestError) {
      setError(getErrorMessage(requestError, "Could not save your answer."));
    }
  };

  const send = async (text, targetKind, documents = attached, selection, retryKey) => {
    if (savingAnswer.isLoading) return;
    if (decisionId && !targetKind) return sendDecision(text);
    const message = text.trim();
    if ((targetKind ? !canEditSection(system, authPerson, targetKind) : sectionReadOnly)
      || !message || busy || (loadingThread && !threadError) || (!targetKind && (readOnly || attachmentQueue.pending))) return false;
    followTail.current = true;
    setError("");
    setAnswerSaved(false);
    setStopped(false);
    const body = targetKind ? message : composeReviewReply(noteContext, message);
    const reviewArtifactId = !targetKind && !noteContext && notesArtifact && !notesArtifact.draft
      && (openQuestionCount > 0 || review.loading)
      && notesArtifact.kind === sectionKind
      && notesArtifact.artifact_id === workflowState?.artifacts[sectionKind]?.artifact_id
      ? notesArtifact.artifact_id : undefined;
    setNoteError("");
    try {
      // Only short replies fit the separate Build decision endpoint.
      if (!targetKind && inBuild && message.length <= 2000 && decisions.length && buildDecisions.currentData?.can_answer && !noteContext && !documents.length
        && (/^(?:\*\*)?\d{1,3}\\?[.)]\s/.test(message)
          || /^(use|adopt|allow|set|keep|choose|only|no|enable|disable|enforce|require|we (will|need|want|require))\b/i.test(message))) {
        const result = await answerDecision({ systemId, scopeKey: buildDecisions.currentData.scope_key, message }).unwrap();
        if (result.handled) {
          const count = result.matched_count;
          const remaining = result.unsaved_parts ?? [];
          setDraft(remaining.join("\n\n"));
          const saved = count ? `${count} Build ${count === 1 ? "answer" : "answers"} saved.` : "";
          const resumed = result.resumed ? " Build is queued to continue." : "";
          const needsReview = remaining.length ? " Unmatched items are still in your draft. Use a decision number to answer, or send change requests separately." : "";
          setAnswerSaved(`${saved}${resumed}${needsReview}`.trim());
          return;
        }
      }
      setQueuedText(body);
      await startChat(body, undefined, reviewArtifactId, targetKind, documents, selection, retryKey);
      setAttachedNotes([]);
      setDraft("");
      if (!targetKind) setAttached([]);
      setNoteError("");
      return true;
    } catch (requestError) {
      setQueuedText("");
      if (targetKind) throw requestError;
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
      data-expanded={expanded || undefined}
      className="conversation-panel fixed top-14 right-0 bottom-0 z-20 flex flex-col overflow-hidden border-l border-line bg-surface shadow-lg"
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
          <button type="button" className="icon-btn" disabled={(busy && !runError) || attachmentQueue.pending > 0}
            onClick={() => {
              if (request) clearRequest();
              switchThread("separate");
            }} aria-label="Start a new conversation" title="New conversation">
            <PlusIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
          <button type="button" className="icon-btn" onClick={() => onOpenHistory(threadId)}
            aria-label="Conversation history" title="Conversation history">
            <ClockIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
          <button type="button" data-chat-expand className="icon-btn max-lg:hidden!"
            onClick={() => setExpanded((value) => !value)}
            aria-label={expanded ? "Restore conversation width" : "Expand conversation"}
            title={expanded ? "Restore conversation width" : "Expand conversation"}>
            {expanded ? <ArrowsPointingInIcon className="size-5" aria-hidden="true" {...ICON} />
              : <ArrowsPointingOutIcon className="size-5" aria-hidden="true" {...ICON} />}
          </button>
          <span aria-hidden="true" className="mx-1 h-5 w-px bg-line" />
          <button type="button" className="icon-btn" onClick={onClose} aria-label="Close conversation">
            <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
        </div>
      </header>
      <PaneSwitcher />
      {notesArtifact && <div role="group" aria-label="Conversation view" className="flex shrink-0 items-center gap-5 border-b border-line px-4">
        {[["chat", "Chat"], ["questions", openQuestionCount ? `${reviewTab} (${openQuestionCount})` : reviewTab]].map(([key, label]) =>
          <button key={key} type="button" aria-pressed={surface === key} onClick={() => setSurface(key)}
            className={`min-h-10 border-b-2 px-0.5 text-ui font-medium transition-colors focus-visible:outline-2 focus-visible:outline-primary ${surface === key ? "border-primary text-primary" : "border-transparent text-ink-2 hover:text-ink"}`}>{label}</button>
        )}
      </div>}
      {notesArtifact && <div className={usingQuestions ? "flex min-h-0 flex-1 flex-col" : "hidden"}>
        <ConversationReviewNotes key={`${notesArtifact.artifact_id}:${notesArtifact.revision}:${notesArtifact.draft}`}
          systemId={systemId} artifact={notesArtifact} review={review} visible={usingQuestions}
          openTarget={reviewNotesTarget?.artifactId === notesArtifact.artifact_id ? reviewNotesTarget : undefined}
          busy={waitingForChat(chatRunId, loadingThread, threadError, busy, threadId, mode)}
          disabled={notesReadOnly} selectedNotes={selectedNotes}
          onToggleNote={requestNotesLocked || request?.readOnly || notesReadOnly ? null : toggleNote}
          onViewAnswer={(answer) => { setSurface("chat"); onViewAnswer?.(answer); }}
          onSubmit={sendReviewAnswer} jobs={[...scoped, ...savedSuggestions(notesArtifact, review.groups, messages, scoped)]} active={reviewResult}
          changeStatus={usingQuestions && change &&
            <ChatChangeStatus system={system} runId={change.changeRunId} state={workflowState} requirement={change.requirement} />} />
      </div>}
      <div className={usingQuestions ? "hidden" : "flex min-h-0 flex-1 flex-col"}>
      <ContextSyncStatus system={system} state={workflowState} trackedMessages={messages} />
      {noteError && <p role="alert" className="shrink-0 px-4 py-2 text-[12px] text-danger-700">{noteError}</p>}

      <div ref={threadRef} onScroll={(event) => {
        const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
        followTail.current = scrollHeight - scrollTop - clientHeight < 48;
      }} className="relative min-h-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain px-4 py-5">
        <div className="conversation-reading-column">
        {(mode === "project" || thread?.view_key === projectConversation &&
          thread.system_version_id === system.workingVersionId) &&
          <ProjectActivity system={system} state={workflowState} onView={onClose} />}
        {!request && !messages?.length && !queuedText && !reply && !loadingThread && !threadError && !busy && !decisions.length && (
          <div className="mx-auto max-w-64 py-12 text-center">
            <p className="text-sm font-medium text-ink">No messages yet</p>
            <p className="mt-1 text-xs leading-5 text-ink-2">
              {openQuestionCount ? "Ask about this stage or answer an open question." : "Ask about this stage or request a change."}
            </p>
          </div>
        )}
        {inBuild && <BuildDecisionList decisions={decisions} decisionId={decisionId}
          blockingIds={blockingIds} buildDecisions={buildDecisions} disabled={savingAnswer.isLoading || busy}
          selectDecision={selectDecision} />}

        <div>
          {threadId && !thread && !threadError && <p className="hint mt-4">Loading messages…</p>}
          {threadError && <p className="hint mt-4" role="alert">Could not load this conversation. <button className="link" type="button" onClick={refetch}>Retry</button></p>}
          {messages?.map((message) => (
            <Message key={message.id} own={message.sender_type === "user"}
              targetId={answerTarget?.id === message.id ? `conversation-message-${message.id}` : undefined}
              latestReply={message === lastMessage && message.sender_type === "agent"}>
              {message.sender_type === "user" ? (
                <div>
                  {thread?.view_key?.startsWith("build-decisions-") && message.question_reason &&
                    <p className="mb-1 text-xs font-semibold">{message.question_reason}</p>}
                  <HumanReply body={message.body} />
                </div>
              ) : activeProposal && message === lastMessage
                ? <ChangeProposal key={message.id} systemId={systemId} kind={proposalKind}
                  proposal={proposal} artifact={proposalArtifact} body={message.body} files={files} onOpenFile={onOpenFile} onNavigate={closeIfOverlay} />
                : <SavedReply message={message} system={system} versionId={thread?.system_version_id}
                  files={files} onOpenFile={onOpenFile} />}
              {message.change_run_id && <ChatChangeStatus system={system} runId={message.change_run_id} state={workflowState} requirement={message.requirement_change} onNavigate={closeIfOverlay} />}
              {(message.artifact_ids ?? []).map((id) => {
                const file = files.find((item) => item.id === id);
                return file ? <button key={id} type="button" className="link mt-2 block max-w-full text-left [overflow-wrap:anywhere]" onClick={() => onOpenFile(file)}>{file.name}</button> : null;
              })}
            </Message>
          ))}
          {queuedText && !promptSaved && !replySaved && <Message own><HumanReply body={queuedText} /></Message>}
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
        <ProjectFileUpload systemId={systemId} pickerRef={pickerRef} onQueueChange={reportAttachmentQueue}
          onUploaded={(file) => setAttached((items) => [...items, { id: file.id, name: file.original_filename }])} />
        </div>
      </div>

      {request && <LinkedChangeRequest key={attachmentKey} system={system} systemId={systemId} request={requestReadOnly ? { ...request, readOnly: true } : request} workflowState={workflowState}
        draft={draft} setDraft={setDraft} notes={selectedNotes} onRemoveNote={removeNote} onLockNotes={setRequestNotesLocked}
        onView={() => showDockPane("details")} onClear={clearRequest}
        canUpload={canUpload} chatBusy={busy || (loadingThread && !threadError) || savingAnswer.isLoading}
        onAssess={async (comment, documents, selection, retryKey, question) => {
          const selected = question ? { review_artifact_id: request.artifactId }
            : selection.target_id ? { ...selection, change_artifact_id: request.artifactId } : undefined;
          const body = question ? comment : "Request changes to " + request.title + ": " + comment;
          const sent = await send(body, request.kind, documents, selected, retryKey);
          if (sent) {
            onClearRequest();
            setSurface("chat");
          }
        }} />}

      {!request && <div className="relative shrink-0 border-t border-line bg-n-25 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="conversation-reading-column">
        {runError && <p role="alert" className="hint mb-2">
          Could not check the reply. <button type="button" className="link" onClick={refetchRun}>Retry</button>
        </p>}
        {error && <p role="alert" className="mb-2 text-[13px] text-danger-700">{error}</p>}
        {answerSaved && <p role="status" className="hint mb-2">{answerSaved}</p>}
        {decisionId && <div className="mb-2 flex items-start justify-between gap-2 rounded-ctl bg-ai-50 px-3 py-2.5 text-[13px]">
          <div><p className="text-xs text-ink-3">Answering a Build decision</p>
            <p className="mt-1 font-semibold">{decision?.question ??
              (buildDecisions.isFetching ? "Loading question…" : "This question is unavailable.")}</p></div>
          <button type="button" className="icon-btn" disabled={savingAnswer.isLoading}
            aria-label="Dismiss Build decision" onClick={() => selectDecision(null)}>
            <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
        </div>}
        {!decisionId && linkedContext && dismissedContext !== contextKey &&
          !activeProposal && !lastMessage?.change_run_id && <div className="mb-2">
          <ConversationLinkCard {...linkedContext} label="Discussing" onView={onClose}>
            <button type="button" className="icon-btn" aria-label="Dismiss discussion card" title="Dismiss discussion card"
              onClick={() => setDismissedContext(contextKey)}>
              <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
            </button>
          </ConversationLinkCard>
        </div>}
        {sectionReadOnly ? <p className="text-ui text-ink-2">Read-only. Only the assigned section reviewer can send messages or make changes.</p> : readOnly && !decisionId ? (
          <button type="button" className="btn btn--secondary w-full" onClick={() => switchThread("project")}>Continue project conversation</button>
        ) : (
          <>
            <ReviewNoteAttachments notes={selectedNotes} onRemove={removeNote} disabled={busy} />
            {!decisionId && <AttachedFiles files={attached} setFiles={setAttached} />}
            <MessageComposer inputRef={inputRef} pickerRef={!decisionId && canUpload ? pickerRef : null}
              attachDisabled={attachmentQueue.uploading || busy || aiWorkActive} value={draft} maxLength={decisionId ? 2000 : undefined}
              placeholder={decisionId ? "Type your answer…" : selectedNotes.length ? "Ask about the notes…"
                : inBuild && decisions.length ? "Ask about Build or reply…"
                  : openQuestionCount ? "Ask or answer a question…" : "Ask or request a change…"}
              disabled={savingAnswer.isLoading} onChange={(event) => { setDraft(event.target.value); setAnswerSaved(false); }}
              onEnter={() => send(draft)} aria-label={decisionId ? "Answer the Build decision" : "Ask AIAE about this system"}>
              {runId && !decisionId ? <button type="button" onClick={stop} disabled={stopping.isLoading || Boolean(run?.cancel_requested_at)}
                aria-label="Stop responding" title="Stop responding"
                className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-ink text-surface disabled:opacity-40">
                <StopIcon className="h-5 w-5" aria-hidden="true" fill="currentColor" />
              </button> : <button type="button" onClick={() => send(draft)} disabled={!draft.trim() || (decisionId
                ? !decision || savingAnswer.isLoading || !buildDecisions.currentData?.can_answer : busy || savingAnswer.isLoading || loadingThread || attachmentQueue.pending > 0)}
                aria-label={decisionId ? "Save answer" : "Send"} title={decisionId ? "Save answer" : "Send"}
                className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-primary text-white shadow-xs enabled:hover:bg-primary-hover disabled:opacity-35">
                <ArrowUpIcon className="h-5 w-5" aria-hidden="true" strokeWidth={2.25} />
              </button>}
            </MessageComposer>
          </>
        )}
        <p className="mt-2.5 flex items-start justify-center gap-1.5 text-center text-[11px] leading-4 text-ink-3">
          <ShieldCheckIcon className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
          Changes follow this project’s review settings.
        </p>
        </div>
      </div>}
      </div>
    </aside>
  );
}

function useBuildDecisions(systemId, stageKey, workflowState, request, decisionId) {
  const inBuild = stageKey === "build" && workflowState?.current_stage === "build" && !request;
  const latestBuildRun = workflowState?.runs?.find(isBuildExecution);
  const waitingBuildRun = latestBuildRun?.error_code === "build_decision_required" ? latestBuildRun : null;
  const buildDecisions = useGetBuildDecisionsQuery({
    systemId, waitingRun: waitingBuildRun?.id,
  }, {
    refetchOnMountOrArgChange: true,
    skip: !inBuild || !isApproved(workflowState?.artifacts.implementation_plan),
  });
  const [answerDecision, savingAnswer] = useAnswerBuildDecisionMutation();
  const technicalPause = isTechnicalBuildPause(latestBuildRun);
  const blockingIds = technicalPause ? [] : buildDecisions.currentData?.blocking_decision_ids ?? [];
  const canReviewDraftDecisions = !waitingBuildRun && !technicalPause && !workflowState?.artifacts?.build_candidate &&
    (!latestBuildRun || ["failed", "cancelled"].includes(latestBuildRun.status));
  const decisions = (buildDecisions.currentData?.decisions ?? [])
    .map((item, index) => ({ ...item, number: index + 1 }))
    .filter((item) => blockingIds.length ? blockingIds.includes(item.id) : canReviewDraftDecisions || Boolean(item.answer));
  const decision = decisions.find((item) => item.id === decisionId);
  return { inBuild, buildDecisions, answerDecision, savingAnswer, blockingIds, decisions, decision };
}

function BuildDecisionList({ decisions, decisionId, blockingIds, buildDecisions, disabled, selectDecision }) {
  return <>
    {decisions.length > 0 && <details open={decisionId || blockingIds.length ? true : undefined}
      className="mt-4 rounded-ctl border border-line px-3 py-2.5 text-[13px]">
      <summary className="cursor-pointer font-semibold">{blockingIds.length ? `Waiting for an answer · ${blockingIds.length}` : "Build decisions"}</summary>
      {buildDecisions.currentData.can_answer && <p className="mt-2 text-ink-2">Reply here with one or more answers. Use the decision names or the numbers below.</p>}
      <ul className="mt-1 divide-y divide-line">
        {decisions.map((item) => <li key={item.id} className="space-y-1 py-2">
          <p className="leading-5"><span className="mr-1 font-semibold">{item.number}.</span> {item.question}</p>
          {item.answer && <p className="whitespace-pre-wrap break-words text-ink-2"><strong>Saved answer</strong> · {item.answer}</p>}
          {buildDecisions.currentData.can_answer && <button type="button" className="link"
            disabled={disabled} onClick={() => selectDecision(item.id)}>
            {item.answer ? "Update answer" : "Answer question"}
          </button>}
        </li>)}
      </ul>
    </details>}
    {buildDecisions.isError && <p role="alert" className="hint mt-4">
      Could not load Build decisions. <button type="button" className="link" onClick={buildDecisions.refetch}>Retry</button>
    </p>}
  </>;
}

function HumanReply({ body }) {
  return reviewChatItems(body).map((item, index) => <div key={index} className="not-first:mt-3">
    <HumanReviewReply body={item} />
  </div>);
}

function HumanReviewReply({ body }) {
  const review = reviewChatTurn(body);
  return <>
    {review && <details className="mb-1.5 text-xs leading-5 text-primary-ink">
      <summary className="w-fit cursor-pointer font-medium">{review.heading}</summary>
      <p className="mt-1 whitespace-pre-wrap text-ink-2">{review.question}</p>
    </details>}
    <p className="whitespace-pre-wrap break-words">{review?.text ?? body}</p>
  </>;
}

function SavedReply({ message, system, versionId, files, onOpenFile }) {
  const output = message.output;
  const target = output && Object.entries(lifecycleViews).find(([, view]) =>
    (view.stage === "data_design" || ["context_package", "requirement_baseline"].includes(view.kind)) && view.kind === output.kind);
  if (target) {
    const [path, { title }] = target;
    const file = {
      name: `${title} · Version ${output.revision}`,
      href: `/systems/${system.id}/${path}?${new URLSearchParams({ version: output.revision })}`,
    };
    if (versionId === system.workingVersionId) {
      return <button type="button" onClick={() => onOpenFile(file)}
        className="group flex w-full min-w-0 items-center gap-2.5 rounded-ctl border border-line bg-n-25 px-3 py-2.5 text-left hover:border-blue-200 hover:bg-blue-25 motion-safe:transition-colors"
        aria-label={`Open ${title}, version ${output.revision}`}>
        <DocumentTextIcon className="size-4 shrink-0 text-primary-ink" aria-hidden="true" {...ICON} />
        <span className="min-w-0 flex-1">
          <span className="block text-sm leading-5 font-semibold text-ink">{title}</span>
          <span className="type-caption block">Version {output.revision}</span>
        </span>
        <ArrowRightIcon className="size-4 shrink-0 text-primary-ink" aria-hidden="true" {...ICON} />
      </button>;
    }
    return <details className="rounded-ctl border border-line px-3 py-2.5">
      <summary className="cursor-pointer text-sm font-semibold text-ink">{file.name}</summary>
      <div className="mt-2"><GroundedReply body={message.body} files={files} onOpenFile={onOpenFile} /></div>
    </details>;
  }
  return <GroundedReply body={message.body} files={files} onOpenFile={onOpenFile} />;
}

function ChangeProposal({ systemId, kind, proposal, artifact, body, files, onOpenFile, onNavigate }) {
  const [path, view] = Object.entries(lifecycleViews).find(([, item]) => item.kind === kind && item.action);
  const params = new URLSearchParams({ version: artifact.revision });
  const existingId = proposal.requirement_id !== "NEW" ? proposal.requirement_id : null;
  if (existingId) params.set("requirement", existingId);
  return <div className="min-w-0 space-y-2">
    <GroundedReply body={body} summary={proposal.change} primarySourceId={proposal.artifact_id} files={files} onOpenFile={onOpenFile} />
    <p className="text-sm text-ink-2">Reply <strong className="font-semibold text-ink">“do it”</strong> to make this change.</p>
    <div className="flex flex-wrap items-baseline gap-x-4 border-t border-line pt-1 text-xs">
      <Link className="link inline-flex min-h-8 items-center" to={`/systems/${systemId}/${path}?${params}`} onClick={onNavigate}>
        {existingId ?? view.title} · v{artifact.revision}
      </Link>
      <ImpactPreview systemId={systemId} artifactId={proposal.artifact_id} target={existingId} />
    </div>
  </div>;
}

function ImpactPreview({ systemId, artifactId, target }) {
  const [enabled, setEnabled] = useState(false);
  const impact = useGetRevisionImpactQuery({ systemId, artifactId, target }, { skip: !enabled });
  return <details onToggle={(event) => { if (event.currentTarget.open) setEnabled(true); }} className="min-w-0 text-xs text-ink-2 open:basis-full">
    <summary className="w-fit cursor-pointer rounded-ctl py-2 font-medium focus-visible:outline-2 focus-visible:outline-primary">
      Affected stages{impact.currentData?.length ? ` (${impact.currentData.length})` : ""}
    </summary>
    <div className="max-h-32 overflow-y-auto overscroll-contain rounded-ctl bg-n-25 px-2.5" aria-live="polite">
      {impact.isFetching ? <p className="hint">Checking linked reviews…</p>
        : impact.isError ? <p className="hint">Could not check linked reviews. <button type="button" className="link" onClick={impact.refetch}>Retry</button></p>
          : impact.currentData?.length ? <ul className="divide-y divide-line">
            {impact.currentData.map(({ kind, revision, verification_scope, item_ids }) => <li key={kind} className="flex items-baseline justify-between gap-2 py-1.5">
              <span>{Object.values(lifecycleViews).find((view) => view.kind === kind)?.title ?? kind.replaceAll("_", " ")}
                {verification_scope === "linked_items" && <span className="block text-ink-3">{item_ids.join(", ")}</span>}
                {verification_scope === "whole_stage" && <span className="block text-ink-3">Full stage review required</span>}
              </span>
              <span className="shrink-0 text-ink-3">v{revision}</span>
            </li>)}
          </ul> : <p className="hint">No current downstream reviews depend on this version yet.</p>}
    </div>
  </details>;
}

function retrySourceChange(refresh) {
  if (refresh.removes_artifact_id) return { removes_artifact_id: refresh.removes_artifact_id };
  if (!refresh.source_artifact_id) return null;
  return {
    source_artifact_id: refresh.source_artifact_id,
    ...(refresh.replaces_artifact_id && { replaces_artifact_id: refresh.replaces_artifact_id }),
  };
}

function ContextSyncStatus({ system, state, trackedMessages }) {
  const user = useSelector(selectAuthUser);
  const artifact = state?.artifacts.context_package;
  const runs = state?.runs ?? [];
  const refresh = runs.find((item) => item.action === "refresh_context" && !item.deferred);
  const deferred = runs.some((item) => item.action === "refresh_context" && item.deferred);
  const pending = state?.current_stage === "context" && artifact?.based_on_artifact_id &&
    artifact.approvals.some(({ status }) => status === "pending");
  const [submit, submitting] = useCreateAgentRunMutation();
  const [attempt, setAttempt] = useState(null);
  const [error, setError] = useState("");
  const approvalRun = runs.find((item) => item.id === attempt);
  const active = runs.some(isActiveRun);
  const failed = refresh?.status === "failed" || refresh?.status === "cancelled";
  const unchanged = refresh?.status === "completed" && refresh.current_step === "source_already_covered";
  const retryChange = failed && retrySourceChange(refresh);
  const approving = Boolean(attempt && !TERMINAL.has(approvalRun?.status));
  if (trackedMessages?.some((message) => message.change_run_id && message.change_run_id === refresh?.id)) return null;
  if (!pending && !deferred && !failed && !unchanged && !isActiveRun(refresh ?? {})) return null;

  const run = async (command, key) => {
    setError("");
    try {
      const result = await submit({ systemId: system.id, command, idempotencyKey: key, toastContext: { intentional: true } }).unwrap();
      if (command.action === "decide_context_package") setAttempt(result.id);
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not start the Context action."));
    }
  };

  return <section aria-label="Context sync" className="shrink-0 space-y-1.5 border-b border-line bg-n-25 px-4 py-2.5">
    <p role="status" className="text-sm font-semibold">{pending ? `Context v${artifact.revision} is ready for review`
      : failed ? "Context sync did not finish" : unchanged ? "Context unchanged" : isActiveRun(refresh ?? {}) ? "Updating Context" : "Context sync queued"}</p>
    {pending && <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <Link className="link text-sm" to={`/systems/${system.id}/context/package?version=${artifact.revision}`}>Read this version</Link>
      {artifact.approvals.some((approval) =>
        approval.status === "pending" && canApproveReview(approval, user, system.currentUserRoles)) && <ApprovalAction
        artifact={artifact} kind="context_package" systemId={system.id} fetchDocument
        className="btn btn--secondary btn--sm" busy={active || approving || submitting.isLoading}
        onApprove={() => run({ action: "decide_context_package",
          conversation_id: artifact.conversation_id, package_artifact_id: artifact.artifact_id, decision: "approve" },
        `context-approve-${artifact.artifact_id}-${attempt ?? "initial"}`)}>{approving ? "Approving…" : "Approve Context"}</ApprovalAction>}
    </div>}
    {!pending && failed && <p className="hint">{refresh.message || "The last approved Context has not changed."}</p>}
    {!pending && unchanged && <p className="hint">{refresh.message || "The approved Context already covers this change."}</p>}
    {!pending && retryChange && <button type="button" className="link text-sm" disabled={active || submitting.isLoading}
      onClick={() => run({ action: "refresh_context", ...retryChange }, `context-retry-${refresh.id}`)}>
      {retryChange.removes_artifact_id ? "Retry document removal" : "Retry upload sync"}
    </button>}
    {deferred && <p className="hint">Queued changes wait until the current Context review finishes.</p>}
    {(error || approvalRun?.status === "failed") && <p role="alert" className="text-sm text-danger-700">
      {error || approvalRun.message || "Could not approve this version."}
    </p>}
  </section>;
}

const revisionEvents = {
  context_package: ["context_package_completed", "context_package_artifact_id"],
  requirement_baseline: ["requirements_completed", "requirement_baseline_artifact_id"],
  architecture_design: ["architecture_completed", "architecture_artifact_id"],
  test_case_baseline: ["test_cases_completed", "test_case_baseline_artifact_id"],
  html_prototype: ["prototype_completed", "prototype_artifact_id"],
  synthetic_dataset: ["synthetic_data_completed", "synthetic_data_artifact_id"],
  implementation_plan: ["planning_completed", "implementation_plan_artifact_id"],
  build_candidate: ["build_completed", "build_artifact_id"],
  final_test_report: ["final_tests_completed", "final_tests_artifact_id"],
};

function reviewHold(artifact, kind) {
  if (artifact?.requires_er_answers) return "ER answers required before approval";
  if (artifact?.requires_architecture_answers) return "Architecture answers required before approval";
  if (needsRecheck(artifact)) return "Draft saved · Approval on hold";
  if (!artifact || artifact.approvals.length) return null;
  if (kind === "build_candidate") return "Build checks failed";
  if (kind === "final_test_report") return "Application tests did not pass";
  return null;
}

function ChatChangeStatus({ system, runId, state, requirement, onNavigate }) {
  const user = useSelector(selectAuthUser);
  const dispatch = useDispatch();
  const connectedId = useConnectedRun(system.id);
  const pendingRun = state?.runs.find((item) => item.id === runId);
  const [settled, setSettled] = useState(null);
  const query = useGetAgentRunQuery({ systemId: system.id, runId }, {
    skip: Boolean(settled || TERMINAL.has(pendingRun?.status)),
    pollingInterval: runInterval(connectedId, { id: runId }, 1800),
  });
  useEffect(() => {
    if (TERMINAL.has(pendingRun?.status) || !TERMINAL.has(query.currentData?.status)) return;
    const timer = setTimeout(() => {
      setSettled(query.currentData);
      dispatch(contextApi.util.invalidateTags([{ type: "Lifecycle", id: system.id }]));
    }, 0);
    return () => clearTimeout(timer);
  }, [dispatch, pendingRun?.status, query.currentData, system.id]);
  const run = pendingRun && TERMINAL.has(pendingRun.status) ? pendingRun : settled ?? query.currentData ?? pendingRun;
  const [approve, approving] = useCreateAgentRunMutation();
  const [approvalId, setApprovalId] = useState(null);
  const [approvalError, setApprovalError] = useState("");
  const approvalRun = state?.runs.find((item) => item.id === approvalId);
  const dataStep = run?.data_design_step ?? pendingRun?.data_design_step ?? dataDesignRunStep(run);
  const action = run?.action;
  const target = dataStep && ["decide_data_design", "revise_data_design"].includes(action) ? `data/${dataStep}`
    : action === "refresh_context" ? "context/package"
      : Object.entries(lifecycleViews).find(([, item]) => item.action && !item.step &&
        [item.start, `decide_${item.action}`, `revise_${item.action}`].includes(action))?.[0];
  const view = lifecycleViews[target];
  const failed = ["failed", "cancelled"].includes(run?.status);
  const done = TERMINAL.has(run?.status);
  const unchanged = run?.current_step === "source_already_covered";
  const events = useGetAgentRunEventsQuery({ systemId: system.id, runId }, {
    skip: !view || !done || failed || unchanged,
  });
  const [eventName, artifactField] = revisionEvents[view?.kind] ?? [`data_${dataStep}_completed`, "data_design_artifact_id"];
  const resultId = events.currentData?.findLast(({ event_type }) => event_type === eventName)?.payload[artifactField];
  const latest = view && state?.artifacts[view.kind];
  const latestMatches = Boolean(resultId && latest?.artifact_id === resultId);
  const versions = useGetReviewVersionsQuery({ systemId: system.id, kind: view?.kind }, { skip: !resultId || latestMatches });
  const artifact = latestMatches ? latest : versions.currentData?.find(({ artifact_id }) => artifact_id === resultId);
  const approved = isApproved(artifact);
  const superseded = artifact && latest && artifact.revision < latest.revision;
  const failedChecks = reviewHold(artifact, view?.kind);
  const current = view && state?.current_stage === view.stage;
  const canApprove = current && !failed && !failedChecks && latestMatches && artifact.approvals.some((approval) =>
    approval.status === "pending" && canApproveReview(approval, user, system.currentUserRoles));
  const reviewers = artifact ? pendingReviewers(artifact, system) : null;
  const approvingNow = approving.isLoading || Boolean(approvalId && !TERMINAL.has(approvalRun?.status));
  const confirmReview = async () => {
    setApprovalError("");
    try {
      const result = await approve({
        systemId: system.id,
        command: { action: `decide_${view.action}`, conversation_id: artifact.conversation_id,
          [view.idKey ?? "artifact_id"]: artifact.artifact_id, decision: "approve",
          ...(view.step && { step: view.step }) },
        idempotencyKey: `chat-approval-${artifact.artifact_id}-${approvalId ?? "initial"}`,
      }).unwrap();
      setApprovalId(result.id);
    } catch (error) {
      setApprovalError(getErrorMessage(error, "Could not approve this version."));
    }
  };
  return <div className="mt-2 space-y-1 border-t border-line pt-2 text-sm">
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
      <span role="status" className="inline-flex items-center gap-1.5 font-medium">
        {!done && !query.isError && <Spinner size={13} />}
        {query.isError && !run ? "Could not check the change" : failed ? "Change did not finish"
          : unchanged ? "No changes needed" : superseded ? "Replaced by a newer version" : failedChecks ? failedChecks
            : approved ? (artifact.approvals.some(({ review_waived }) => review_waived) ? "Updated · Review not required" : "Approved")
            : done ? (run.status === "waiting_human" ? (reviewers ? `Waiting for ${reviewers}` : "Ready for review") : "Change completed")
              : run?.deferred ? "Waiting for the current review" : run?.status === "queued" ? "Change queued" : "Updating…"}
      </span>
      {artifact && done && !failed && !unchanged &&
        <Link className="link" to={`/systems/${system.id}/${target}?version=${artifact.revision}`} onClick={onNavigate}>View version {artifact.revision}</Link>}
      {canApprove && <ApprovalAction artifact={artifact} kind={view.kind} systemId={system.id} fetchDocument
        className="btn btn--secondary btn--sm" busy={approvingNow || state.runs.some(isActiveRun)} onApprove={confirmReview}>
        {approvingNow ? "Approving…" : "Approve"}
      </ApprovalAction>}
    </div>
    {requirement?.affected_kinds?.length > 0 && !failed && !superseded && <>
      {approved && latestMatches && <RequirementSyncStatus system={system} state={state} kinds={requirement.affected_kinds} />}
      <details className="text-xs text-ink-2">
        <summary className="w-fit cursor-pointer py-1">Affected stages ({requirement.affected_kinds.length})</summary>
        <ul className="leading-5">
          {requirement.affected_kinds.map((kind) => {
            const stage = Object.values(lifecycleViews).find((view) => view.kind === kind);
            return stage && <li key={kind}>{stage.title}</li>;
          })}
        </ul>
      </details>
    </>}
    {query.isError && !done && <button type="button" className="link" onClick={query.refetch}>Check again</button>}
    {(events.isError || versions.isError) && <button type="button" className="link" onClick={events.isError ? events.refetch : versions.refetch}>Reload version link</button>}
    {failed && <p className="hint">{run.current_message ?? run.message ?? "The current version is unchanged."}</p>}
    {(approvalError || approvalRun?.status === "failed") && <p role="alert" className="text-danger-700">
      {approvalError || approvalRun.message || "Could not approve this version."}
    </p>}
  </div>;
}

function pendingReviewers(artifact, system) {
  const ids = [...new Set((artifact?.approvals ?? [])
    .filter(({ status }) => status === "pending").flatMap(namedReviewerIds))];
  return ids.map((id) => {
    const member = system.raw?.owners?.find(({ user_id }) => user_id === id);
    return member && mapSystemMember(member).name;
  }).filter(Boolean).join(" or ");
}

function RequirementSyncStatus({ system, state, kinds }) {
  if (!state) return null;
  const affected = Object.entries(lifecycleViews).filter(([, view]) => view.action && kinds.includes(view.kind));
  if (affected.every(([, view]) => isApproved(state.artifacts[view.kind]))) {
    return <p className="hint" role="status">Affected stages are up to date.</p>;
  }
  const current = affected.filter(([, view]) => view.stage === state.current_stage);
  const waiting = current.find(([, view]) => state.artifacts[view.kind]?.approvals.some(({ status }) => status === "pending"));
  const next = waiting ?? current.find(([, view]) => !isApproved(state.artifacts[view.kind]));
  if (!next) return null;
  const [path, view] = next;
  const busy = state.runs.some((run) => run.action !== "chat" && isActiveRun(run));
  const reviewer = waiting && pendingReviewers(state.artifacts[view.kind], system);
  const status = busy ? "Updating" : waiting ? reviewer ? `Waiting for ${reviewer}` : "Needs approval" : "Check progress";
  return <p className="hint" role="status">
    {status} · <Link className="link" to={`/systems/${system.id}/${path}`}>{view.title}</Link>
  </p>;
}

function MessageComposer({ inputRef, pickerRef, attachDisabled, value, onEnter, children, ...inputProps }) {
  useLayoutEffect(() => {
    const node = inputRef.current;
    node.style.height = "auto";
    if (value) node.style.height = `${node.scrollHeight}px`;
  }, [inputRef, value]);

  return <div className="flex items-end gap-1.5 rounded-xl border border-line-strong bg-surface p-1.5 shadow-xs transition-[border-color,box-shadow] duration-200 focus-within:border-blue-600 focus-within:ring-2 focus-within:ring-blue-100">
    {pickerRef && <button type="button" className="icon-btn h-10 shrink-0" aria-label="Attach a file" title="Attach a file"
      disabled={attachDisabled} onClick={() => pickerRef.current?.click()}>
      <PaperClipIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
    </button>}
    <textarea {...inputProps} ref={inputRef} rows={1} value={value}
      className="max-h-[120px] min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2.5 text-base leading-5 text-ink outline-none placeholder:text-sm placeholder:text-ink-3 sm:text-sm"
      onKeyDown={(event) => {
        if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
          event.preventDefault();
          void onEnter(event);
        }
      }} />
    {children}
  </div>;
}

function AttachedFiles({ files, setFiles, disabled }) {
  if (!files.length) return null;
  return <ul className="mb-2 flex max-h-28 flex-wrap gap-2 overflow-y-auto">
    {files.map((file) => (
      <li key={file.id} className="tag max-w-full">
        <span className="truncate" title={file.name}>{file.name}</span>
        <button type="button" className="shrink-0" disabled={disabled}
          onClick={() => setFiles((items) => items.filter((item) => item.id !== file.id))}
          aria-label={`Remove ${file.name} from this message`}>
          <XMarkIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />
        </button>
      </li>
    ))}
  </ul>;
}

function LinkedChangeRequest({ system, systemId, request, workflowState, onView, onClear, onAssess, canUpload, chatBusy, draft, setDraft, notes = [], onRemoveNote, onLockNotes }) {
  const { artifactId, command, reviseAfterRequest } = request;
  useEffect(() => () => onLockNotes(false), [onLockNotes]);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [assessing, setAssessing] = useState(false);
  // Keep files scoped to this request, separate from the normal chat draft.
  const inputRef = useRef(null);
  const pickerRef = useRef(null);
  const [documents, setDocuments] = useState([]);
  const [queue, setQueue] = useState({ pending: 0, uploading: false });
  const reportQueue = useCallback((pending, uploading) => setQueue({ pending, uploading }), []);
  // Direct approval and feedback APIs only accept text. The chat API binds files to the request.
  const selection = selectedRevision(request, notes, documents);
  const scopedDecision = Boolean(command && reviseAfterRequest && selection.target_id);
  const planQuestion = ["implementation_plan", "build_candidate", "requirement_baseline", "test_case_baseline", "data_mapping_feasibility", "final_test_report"].includes(request.kind) && !documents.length && !notes.length &&
    /^(?:where|what|why|who|how|when|is|are|does|show|find|locate|(?:i )?(?:can['’]?t|cannot|cnt) (?:see|find))\b/i.test(draft.trim());
  const assess = planQuestion || documents.length > 0 || !scopedDecision && ["context_package", "architecture_design", "data_flow_design",
    "synthetic_dataset", "entity_relationship_design", "html_prototype", "build_candidate"].includes(request.kind);
  const key = useRef(null);
  const [submit, submitting] = useCreateAgentRunMutation();
  const [save, saving] = useRequestArtifactChangesMutation();

  const sending = submitting.isLoading || saving.isLoading || assessing;
  const disabled = sending || Boolean(result);
  const sendDisabled = disabled || queue.pending > 0 || queue.uploading || (assess && chatBusy);
  const itemId = request.item?.id ?? request.task?.task_id;
  const prefix = request.attachmentPrefix ?? (itemId ? `${itemId} · ` : request.section ? `${request.section} · ` : "");
  const noteContext = reviewNoteContext(notes);
  const send = async (event) => {
    event.preventDefault();
    const message = draft.trim();
    if (draft.length > 2000) { setError("Use 2,000 characters or fewer."); return; }
    if (!message || sendDisabled) return;
    const comment = prefix + (request.revisionMode === "appearance_only" ? "Appearance only. " : "") + noteContext + message;
    const identity = JSON.stringify([artifactId, command, reviseAfterRequest, request.canDraftRequirement,
      selection, documents.map((file) => file.id), comment]);
    if (key.current?.identity !== identity) key.current = { identity, id: createUuid() };
    if (assess) {
      setError("");
      setAssessing(true);
      try {
        await onAssess(planQuestion ? message : comment, documents, selection, key.current.id, planQuestion);
      } catch (cause) {
        setError(getErrorMessage(cause, "Could not send your change request."));
      } finally {
        setAssessing(false);
      }
      return;
    }
    onLockNotes(true);
    setError("");
    try {
      if (command) {
        const response = await submit({ systemId, idempotencyKey: key.current.id, command: {
          ...command, comment, ...selection,
          ...(reviseAfterRequest && { revise_after_request: true }),
        } }).unwrap();
        setResult({ message, runId: response.id });
      } else {
        const response = await save({ systemId, artifactId, id: key.current.id, comment, selection, startRevision: request.canDraftRequirement }).unwrap();
        setResult({ message, runId: response.draft_run_id });
      }
      setDraft("");
    } catch (cause) {
      onLockNotes(false);
      setError(getErrorMessage(cause, "Could not start the change request."));
    }
  };
  return <section aria-label="Linked change request" className="shrink-0 space-y-2 border-t border-line px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
    <ReviewNoteAttachments notes={notes} onRemove={onRemoveNote} disabled={disabled} />
    <div aria-label="Attached review items" className="max-h-36 space-y-2 overflow-y-auto">
      {(request.attachments ?? [request]).map((attachment) => <ConversationLinkCard key={requestKey(attachment)}
        title={requestLabel(attachment)} label={request.readOnly ? "Change request" : "Changing"}
        revision={attachment.revision} href={attachment.href} onView={(event) => {
          if (attachment.onView) { event.preventDefault(); attachment.onView(); }
          onView();
        }}>
        <button type="button" className="icon-btn" aria-label={`Remove ${requestLabel(attachment)} attachment`}
          onClick={() => onClear(requestKey(attachment))} disabled={sending || queue.uploading}>
          <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
        </button>
      </ConversationLinkCard>)}
    </div>
    {request.readOnly && <div className="max-h-36 overflow-y-auto">
      {(request.comments ?? []).map((entry) => <Message own key={entry.id}><p className="whitespace-pre-wrap break-words">{entry.comment}</p></Message>)}
    </div>}
    {result && <div className="max-h-44 overflow-y-auto">
      <Message own><p className="whitespace-pre-wrap break-words">{result.message}</p></Message>
      {result.runId ? <ChatChangeStatus system={system} runId={result.runId} state={workflowState} />
        : <p className="hint" role="status">Request recorded. No new version was created.</p>}
    </div>}
    {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
    {!request.readOnly && !result && <form onSubmit={send}>
      {canUpload && <div className="max-h-32 overflow-y-auto">
        <ProjectFileUpload systemId={systemId} systemVersionId={system.workingVersionId}
          pickerRef={pickerRef} onQueueChange={reportQueue}
          onUploaded={(file) => setDocuments((items) => [...items, { id: file.id, name: file.original_filename }])} />
      </div>}
      <AttachedFiles files={documents} setFiles={setDocuments} disabled={disabled} />
      <label className="sr-only" htmlFor="change-request-note">Describe the requested changes</label>
      <MessageComposer inputRef={inputRef} pickerRef={pickerRef} attachDisabled={!canUpload || disabled || queue.uploading}
        id="change-request-note" autoFocus value={draft} disabled={disabled} onEnter={send}
        maxLength={Math.min(2000, Math.max(0, 4000 - prefix.length - noteContext.length))}
        onChange={(event) => setDraft(event.target.value)} placeholder={request.kind === "implementation_plan" ? "Ask about the plan or describe a change…" : "Describe the change…"}>
        <button type="submit" disabled={sendDisabled || !draft.trim()} aria-label={planQuestion ? "Ask about the plan" : "Send change request"}
          className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-primary text-white shadow-xs enabled:hover:bg-primary-hover disabled:opacity-35">
          <ArrowUpIcon className="h-5 w-5" aria-hidden="true" strokeWidth={2.25} />
        </button>
      </MessageComposer>
      <p className="mt-1 text-xs text-ink-3">{!canUpload ? "Only assigned Context reviewers can upload files."
        : documents.length ? "AIAE will review the attached files. Removing a file here keeps it in project documents."
        : "Uploads are saved to project documents and may refresh Context."}</p>
    </form>}
  </section>;
}

function ProjectActivity({ system, state, onView }) {
  const artifacts = Object.entries(lifecycleViews).flatMap(([path, view]) => {
    const artifact = state?.artifacts?.[view.kind];
    return artifact && (view.action || view.kind === "data_source_catalog")
      ? [{ path, title: view.title, artifact }] : [];
  });
  const active = state?.runs?.find(isActiveRun);
  const clarification = state?.clarification;
  if (!artifacts.length && !active?.message && !clarification) return null;
  return (
    <details className="mb-4 rounded-lg border border-line px-3 py-2">
      <summary className="cursor-pointer text-sm font-semibold">Project activity</summary>
      {active?.message && <p role="status" className="mt-2 text-sm text-ink-2">{active.message}</p>}
      <div className="mt-2 space-y-2">
        {clarification && <ConversationLinkCard title="Clarification questions"
          label={`${clarification.answered} of ${clarification.required} required answers saved`}
          href={`/systems/${system.id}/context/clarification`} onView={onView} />}
        {artifacts.map(({ path, title, artifact }) => (
          <ConversationLinkCard key={artifact.artifact_id} title={title}
            label={isApproved(artifact) ? "Approved" : "Saved"}
            revision={artifact.revision}
            href={`/systems/${system.id}/${path}?version=${artifact.revision}`}
            onView={onView} />
        ))}
      </div>
    </details>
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

function Message({ own, latestReply, targetId, children }) {
  return (
    <div id={targetId} tabIndex={targetId ? -1 : undefined} data-latest-reply={latestReply || undefined} className={`mb-5 flex w-full min-w-0 items-start gap-2.5 last:mb-0 ${own ? "justify-end" : ""}`}>
      {!own && <ChatLogo className="mt-0.5 h-7 w-7" />}
      <div className={`min-w-0 text-[14px] leading-6 text-ink [overflow-wrap:anywhere] ${own ? "max-w-[86%] rounded-2xl rounded-tr-md border border-blue-100 bg-blue-50 px-3.5 py-2.5" : "flex-1 pt-0.5"}`}>
        {!own && <p className="mb-1 text-[12px] leading-5 font-semibold text-ink">AIAE</p>}
        {children}
      </div>
    </div>
  );
}
