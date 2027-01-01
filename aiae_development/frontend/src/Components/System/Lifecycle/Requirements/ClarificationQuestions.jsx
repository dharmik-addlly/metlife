import { useCallback, useEffect, useEffectEvent, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useSelector } from "react-redux";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  ClockIcon,
  DocumentIcon,
  TableCellsIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../../Layout/PageHeader.jsx";
import EmptyState from "../../../../util/EmptyState.jsx";
import { ContentLoadingSkeleton } from "../../../../util/ContentLoader.jsx";
import { createUuid } from "../../../../util/createUuid.js";
import { sourceEvidenceFailure } from "../Shared/state/runProgress.js";
import { canReadCitation, isUsable } from "../../../../util/intake.js";
import { isContextReviewRun } from "../Shared/stages.js";
import FilePreview from "../../Files/FilePreview.jsx";
import { finishContextView } from "./contextProgress.js";
import { answerFromDraft, answerOptions, clarificationSourceFiles, readClarificationList, editableDraft, fillRecommendations, toggleChoiceDraft, updatedAnswer } from "./clarificationFields.js";
import { clarificationSubmissionKey } from "../Shared/state/submissionKeys.js";
import { useCreateAgentRunMutation, useLazyGetAgentRunQuery, useLazyGetConversationQuery, useLazyGetConversationsQuery } from "../Shared/state/contextApi.js";
import { isProjectConversation } from "../../conversation/projectConversation.js";
import { unwrapApi } from "../../../../features/auth/authUtils.js";
import { selectAuthUser } from "../../../../features/auth/authSlice.js";

const ICON = { strokeWidth: 1.75 };
const FILE_KINDS = {
  DOCX: { Icon: DocumentIcon, box: "bg-ai-50 accent-ink" },
  PDF: { Icon: DocumentIcon, box: "bg-danger-50 text-danger-600" },
  XLSX: { Icon: TableCellsIcon, box: "bg-success-50 text-success-600" },
  CSV: { Icon: TableCellsIcon, box: "bg-ai-50 text-ai-600" },
};

const TERMINAL = new Set(["waiting_human", "completed", "failed", "cancelled"]);
const RUN_POINTER = (systemId) => `aiae-context-run:${systemId}`;
const CONV_POINTER = (systemId) => `aiae-context-conversation:${systemId}`;

function normalizeQuestion(message) {
  return {
    id: message.id,
    question: message.body,
    topic: message.question_topic?.trim(),
    reason: message.question_reason,
    ...answerOptions(message),
    sourceReferences: readClarificationList(message.question_source_references_text, message.source_references),
    required: message.is_required !== false,
    sequenceNo: message.sequence_no ?? 0,
    createdAt: message.created_at,
  };
}

function findLatestQuestionBatch(messages = []) {
  const questions = messages.filter(
    (m) =>
      m.message_kind === "clarification_question" &&
      m.question_batch_id,
  );
  if (!questions.length) return null;

  const byBatch = new Map();
  for (const q of questions) {
    const key = q.question_batch_id;
    const list = byBatch.get(key) ?? [];
    list.push(q);
    byBatch.set(key, list);
  }

  // pick the batch with highest latest sequence_no (latest asked)
  let selected = null;
  let selectedSeq = -1;
  for (const [batchId, list] of byBatch.entries()) {
    const maxSeq = Math.max(...list.map((m) => m.sequence_no ?? 0));
    if (maxSeq > selectedSeq) {
      selectedSeq = maxSeq;
      selected = { batchId, messages: list };
    }
  }
  if (!selected) return null;

  const normalized = selected.messages
    .map(normalizeQuestion)
    .sort((a, b) => a.sequenceNo - b.sequenceNo);

  const answers = messages.filter(
    (m) =>
      m.message_kind === "clarification_answer" &&
      m.question_batch_id === selected.batchId,
  );
  const answeredQuestionIds = new Set(
    answers
      .map((a) => a.reply_to_message_id || a.question_id)
      .filter(Boolean),
  );
  const answered = normalized.every((question) => (
    !question.required || answeredQuestionIds.has(question.id)
  )) && (answers.length > 0 || messages.some((message) => (
    message.message_kind === "understanding" && message.sequence_no > selectedSeq
  )));

  return { batchId: selected.batchId, questions: normalized, answered, answers };
}

function clarificationGuidance({ reviewing, editing, answered, checking, requiredCount }) {
  if (reviewing) {
    if (!answered) return "Required answers are still pending.";
    return checking ? "AIAE is checking your saved answers." : "Your answers have been saved.";
  }
  if (editing) return "Change only the answers you need to update. Saving creates a new Context Package for approval. To withdraw an answer, write “Not sure”.";
  const instruction = requiredCount > 0
    ? `Answer the ${requiredCount} required ${requiredCount === 1 ? "question" : "questions"} (*).`
    : "All questions are optional.";
  return `${instruction} If you’re unsure, write “Not sure”. You can leave optional questions blank.`;
}

export default function ClarificationQuestions(props) {
  return <ClarificationQuestionsContent key={props.system?.id ?? "sys-001"} {...props} />;
}

function PendingContext({ contextFailure, sourceFailure, workflowFailed, filesError, error, hasFiles,
  canStart, onInputs, onRetry, onRetryWorkflow }) {
  const failed = contextFailure || error || workflowFailed || filesError;
  const retry = <button type="button" className="btn btn--primary" onClick={onRetry}>Retry analysis</button>;
  let action;
  if (workflowFailed) {
    action = { label: "Retry status check", onClick: onRetryWorkflow };
  } else if (sourceFailure) {
    action = <div className="flex flex-wrap justify-center gap-2">
      <button type="button" className="btn btn--secondary" onClick={onInputs}>Review Inputs</button>
      {canStart && retry}
    </div>;
  } else if (canStart && (contextFailure || error)) {
    action = retry;
  } else if (canStart && !hasFiles) {
    action = { label: "Open Inputs", onClick: onInputs };
  }
  return <div className="flex min-h-full items-center justify-center px-4 py-6">
    <EmptyState icon={failed ? ExclamationTriangleIcon : ClockIcon} size="sm" className="w-full max-w-xl"
      title={contextFailure ? "Context analysis could not be completed" : failed ? "Context progress could not be loaded" : "Context Package is pending"}
      description={contextFailure || error || (workflowFailed ? "Project progress could not be loaded. Refresh its status to try again."
        : filesError ? "Project documents could not be loaded. Refresh to try again."
          : hasFiles ? "AIAE will open the review when it starts preparing the package." : "Add project documents in Inputs to prepare the Context Package.")}
      action={action} />
  </div>;
}

function ClarificationQuestionsContent({
  system,
  inputFiles = [],
  filesLoading,
  filesError,
  activeContextRun,
  contextFailure,
  failedContextRun,
  workflowReady,
  workflowFailed,
  onRetryWorkflow,
  contextDraftId,
  awaitingAnswers,
  contextConversationId,
  canEditAnswers,
  editable = false,
  answerEditFailure,
  contextReviewAction,
  canStart = false,
  onReopen,
  onContinue,
  onInputs,
}) {
  const systemId = system?.id ?? "sys-001";
  const [searchParams, setSearchParams] = useSearchParams();
  const authUser = useSelector(selectAuthUser);
  const [createAgentRun] = useCreateAgentRunMutation();
  const [getAgentRun] = useLazyGetAgentRunQuery();
  const [getConversations] = useLazyGetConversationsQuery();
  const [getConversation] = useLazyGetConversationQuery();

  const [runId, setRunId] = useState(() => sessionStorage.getItem(RUN_POINTER(systemId)) || "");
  const [conversationId, setConversationId] = useState(
    () => sessionStorage.getItem(CONV_POINTER(systemId)) || "",
  );
  const [batch, setBatch] = useState(null);
  const [conversationAuthor, setConversationAuthor] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [editingBatch, setEditingBatch] = useState(null);
  const editing = editingBatch !== null && editingBatch === batch?.batchId;
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const pollingRef = useRef(null);
  const pollRunRef = useRef(null);
  const mountedRef = useRef(true);
  const autoStartedRef = useRef(false);
  const advanceAfterRun = useRef(undefined);
  const externalState = useRef({ running: Boolean(activeContextRun), contextDraftId, awaitingAnswers });

  const creating = searchParams.get("creating") === "1";

  const files = inputFiles.filter(canReadCitation);
  const hasFiles = files.some(isUsable);

  const clearRun = useCallback(() => {
    sessionStorage.removeItem(RUN_POINTER(systemId));
    setRunId("");
  }, [systemId]);

  const saveRun = useCallback(
    (id) => {
      if (id) sessionStorage.setItem(RUN_POINTER(systemId), id);
      else sessionStorage.removeItem(RUN_POINTER(systemId));
      setRunId(id || "");
    },
    [systemId],
  );

  const saveConversation = useCallback(
    (id) => {
      if (id) sessionStorage.setItem(CONV_POINTER(systemId), id);
      else sessionStorage.removeItem(CONV_POINTER(systemId));
      setConversationId(id || "");
    },
    [systemId],
  );

  const loadConversation = useCallback(
    async (cid) => {
      if (!cid) return null;
      const res = await getConversation({ systemId, conversationId: cid }).unwrap();
      const conv = unwrapApi(res) ?? res;
      const messages = conv?.messages?.items ?? [];
      const nextBatch = findLatestQuestionBatch(messages);
      // A pending draft can predate a required follow-up in this same thread.
      if (nextBatch && contextDraftId && cid === contextConversationId && !awaitingAnswers) nextBatch.answered = true;
      if (!conv || (conv.system_version_id && conv.system_version_id !== system.workingVersionId) ||
        isProjectConversation(conv.view_key) ||
        (!nextBatch && conv.stage_key !== "context" && cid !== contextConversationId)) return null;
      if (mountedRef.current) {
        setBatch(nextBatch);
        setConversationAuthor(conv.created_by_id);
        if (contextDraftId && nextBatch?.answered) {
          finishContextView(systemId, "clarification");
        }
      }
      return conv;
    },
    [awaitingAnswers, contextConversationId, contextDraftId, getConversation, system.workingVersionId, systemId],
  );

  const resolveConversation = useCallback(async () => {
    const candidates = new Set([contextConversationId, conversationId].filter(Boolean));
    for (const id of candidates) {
      try {
        if (await loadConversation(id)) {
          saveConversation(id);
          return id;
        }
      } catch (requestError) {
        if (id === contextConversationId) throw requestError;
      }
    }
    if (!canStart) return "";
    const res = await getConversations({ systemId, stageKey: "context" }).unwrap();
    const list = unwrapApi(res);
    const items = Array.isArray(list) ? list : list?.items ?? [];
    const found = items.find((item) =>
      item.stage_key === "context" && !isProjectConversation(item.view_key) &&
      (!item.system_version_id || item.system_version_id === system.workingVersionId),
    );
    if (found?.id) {
      saveConversation(found.id);
      await loadConversation(found.id);
      return found.id;
    }
    return "";
  }, [canStart, contextConversationId, conversationId, getConversations, loadConversation, saveConversation, systemId, system.workingVersionId]);

  const refresh = useCallback(async () => {
    setLoading(true);
    setLoadError(false);
    setError("");
    try {
      const cid = await resolveConversation();
      if (!cid && !runId) {
        setBatch(null);
      }
    } catch (e) {
      if (mountedRef.current) {
        setLoadError(true);
        setError(e?.status === "NETWORK_ERROR"
          ? "The request for saved clarification answers failed. Refresh to try again."
          : e?.data?.message || e?.message || "Could not load clarification state.");
      }
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [resolveConversation, runId]);

  const refreshOnEntry = useEffectEvent(() => {
    void refresh();
  });
  useEffect(() => {
    mountedRef.current = true;
    const t = setTimeout(() => refreshOnEntry(), 0);
    return () => {
      mountedRef.current = false;
      clearTimeout(t);
      if (pollingRef.current) clearTimeout(pollingRef.current);
    };
  }, [systemId]);

  useEffect(() => {
    const running = Boolean(activeContextRun);
    const previous = externalState.current;
    if (running && !previous.running && advanceAfterRun.current === undefined) {
      advanceAfterRun.current = previous.contextDraftId ?? null;
    }
    externalState.current = { running, contextDraftId, awaitingAnswers };
    if (!runId && ((previous.running && !running) || previous.contextDraftId !== contextDraftId ||
      (awaitingAnswers && !previous.awaitingAnswers))) {
      void refresh();
    }
  }, [activeContextRun, awaitingAnswers, refresh, runId, contextDraftId]);

  const preparingPackage = isContextReviewRun(activeContextRun);
  useEffect(() => {
    if (advanceAfterRun.current !== undefined && (preparingPackage ||
      (contextDraftId && contextDraftId !== advanceAfterRun.current))) {
      advanceAfterRun.current = undefined;
      onContinue?.();
    }
  }, [onContinue, contextDraftId, preparingPackage]);

  const pollRun = useCallback(
    async (id) => {
      if (!id) return;
      try {
        const res = await getAgentRun({ systemId, runId: id }).unwrap();
        const run = unwrapApi(res) ?? res;
        if (!mountedRef.current) return;
        if (run?.conversation_id) saveConversation(run.conversation_id);

        if (TERMINAL.has(run?.status)) {
          clearRun();
          if (run?.status === "failed" || run?.status === "cancelled") {
            advanceAfterRun.current = undefined;
            setError(sourceEvidenceFailure(run) || run.current_message || `Context run ${run.status}. Run ID: ${id}.`);
          }
          const cid = run?.conversation_id || conversationId;
          if (cid) {
            saveConversation(cid);
            await loadConversation(cid);
          } else {
            await resolveConversation();
          }
          setStarting(false);
          setSubmitting(false);
          return;
        }

        pollingRef.current = setTimeout(() => pollRunRef.current?.(id), 2000);
      } catch (e) {
        if (!mountedRef.current) return;
        setError(e?.data?.message || e?.message || "Could not check context run.");
        pollingRef.current = setTimeout(() => pollRunRef.current?.(id), 4000);
      }
    },
    [clearRun, conversationId, getAgentRun, loadConversation, resolveConversation, saveConversation, systemId],
  );
  useEffect(() => {
    pollRunRef.current = pollRun;
  }, [pollRun]);

  useEffect(() => {
    if (!runId) return undefined;
    const t = setTimeout(() => {
      void pollRunRef.current?.(runId);
    }, 0);
    return () => {
      clearTimeout(t);
      if (pollingRef.current) clearTimeout(pollingRef.current);
    };
  }, [runId, pollRun]);

  const startContext = useCallback(async (automatic = false) => {
    if (!canStart) return;
    setError("");
    setStarting(true);
    advanceAfterRun.current = contextDraftId ?? null;
    try {
      const payload = await createAgentRun({
        systemId,
        toastContext: automatic ? false : { intentional: true },
        idempotencyKey: automatic ? `prepare-context-${system.workingVersionId}` : createUuid(),
        command: {
          ...(!automatic && failedContextRun?.conversation_id ? {action: "retry_current_step", conversation_id: failedContextRun.conversation_id} : {
            action: "start_context", view_key: "context",
            ...(!automatic && conversationId ? { conversation_id: conversationId } : {}),
          }),
        },
      }).unwrap();
      const run = unwrapApi(payload) ?? payload;
      if (run?.id) saveRun(run.id);
      if (run?.conversation_id) saveConversation(run.conversation_id);
      if (creating) setSearchParams({}, { replace: true });
    } catch (e) {
      setStarting(false);
      setError(e?.data?.message || e?.message || "Could not start context analysis.");
    }
  }, [canStart, contextDraftId, conversationId, failedContextRun, createAgentRun, creating, saveConversation, saveRun, setSearchParams, system.workingVersionId, systemId]);

  useEffect(() => {
    if (!workflowReady || workflowFailed || !canStart || !hasFiles || autoStartedRef.current || loading || filesLoading ||
      filesError || batch || runId || activeContextRun || contextDraftId || contextFailure || error) return;
    const timer = setTimeout(() => {
      autoStartedRef.current = true;
      void startContext(true);
    }, 0);
    return () => clearTimeout(timer);
  }, [activeContextRun, batch, canStart, contextFailure, error, filesError, filesLoading, hasFiles, loading, runId, startContext, contextDraftId, workflowFailed, workflowReady]);

  const activeQuestions = batch?.questions ?? [];
  const savedDrafts = Object.fromEntries([...(batch?.answers ?? [])]
    .sort((a, b) => (a.sequence_no ?? 0) - (b.sequence_no ?? 0))
    .map((answer) => [answer.reply_to_message_id || answer.question_id, answer.body]));
  const canFill = activeQuestions.some((q) => q.recommended && !answerFromDraft(q, drafts[q.id]));
  const unanswered = activeQuestions.filter((q) =>
    (q.required || (editing && savedDrafts[q.id])) && !answerFromDraft(q, drafts[q.id]));
  const edits = editing ? activeQuestions.map((q) => updatedAnswer(q, drafts[q.id], savedDrafts[q.id])).filter(Boolean) : [];
  const canEdit = editable && canEditAnswers && batch?.answered && contextDraftId &&
    conversationId === contextConversationId && Boolean(authUser?.user_id && authUser.user_id === conversationAuthor);

  const startEditing = () => {
    setDrafts(Object.fromEntries(activeQuestions.map((q) => [q.id, editableDraft(q, savedDrafts[q.id])])));
    setAttempted(false);
    setError("");
    setEditingBatch(batch.batchId);
  };

  const setDraft = (questionId, value) => {
    setDrafts((prev) => ({ ...prev, [questionId]: value }));
    setAttempted(false);
    if (!editing) onReopen?.();
  };

  const submitAnswers = async (retry = false) => {
    if (!editable) return;
    setAttempted(true);
    if (Object.values(drafts).some((answer) => typeof answer === "string" && answer.length > 2000)) {
      setError("Each answer must be 2,000 characters or fewer.");
      return;
    }
    if (!retry && (!batch || unanswered.length > 0)) {
      document.getElementById(`cq-${unanswered[0]?.id}`)?.scrollIntoView({
        behavior: "smooth", block: "center",
      });
      return;
    }
    if ((editing || retry) && !canEdit) return;
    if (editing && !retry && edits.length === 0) return;
    setSubmitting(true);
    setError("");
    advanceAfterRun.current = contextDraftId ?? null;
    try {
      const command = retry ? { action: "retry_current_step", conversation_id: conversationId } : {
        action: "submit_answers",
        conversation_id: conversationId,
        question_batch_id: batch.batchId,
        answers: editing ? edits : activeQuestions.map((q) => answerFromDraft(q, drafts[q.id])).filter(Boolean),
        ...(editing ? { replaces_package_id: contextDraftId } : {}),
      };
      const idempotencyKey = await clarificationSubmissionKey(command, failedContextRun);
      const payload = await createAgentRun({
        systemId, command, idempotencyKey, toastContext: { intentional: true },
      }).unwrap();
      const run = unwrapApi(payload) ?? payload;

      if (!mountedRef.current) return;
      if (run?.conversation_id) saveConversation(run.conversation_id);
      if (run?.id) saveRun(run.id);
    } catch (e) {
      advanceAfterRun.current = undefined;
      setSubmitting(false);
      setError(e?.data?.message || e?.message || "Could not submit answers.");
    }
  };

  const previewId = searchParams.get("source");
  const previewFile = previewId && files.find((file) => file.artifactId === previewId);
  const sourceLink = (file) => {
    if (!file?.artifactId) return undefined;
    const next = new URLSearchParams(searchParams);
    next.set("source", file.artifactId);
    return `?${next}`;
  };
  const closePreview = () => setSearchParams((current) => {
    const next = new URLSearchParams(current);
    next.delete("source");
    return next;
  }, { replace: true });

  const busy = Boolean(runId || activeContextRun) || starting || submitting;
  const reviewing = !editable || !editing && (batch ? batch.answered || !canStart : Boolean(contextDraftId));
  const showBatch = batch && !reviewing;
  const sourceFailure = failedContextRun?.status === "failed" && sourceEvidenceFailure(failedContextRun);
  const noQuestions = reviewing && Boolean(contextDraftId) && !batch && !loading && !error && !contextFailure;
  const sourcesChanged = showBatch && files.some(
    (file) => isUsable(file) && Date.parse(file.uploadedAt) > Date.parse(activeQuestions[0]?.createdAt),
  );
  const requiredCount = activeQuestions.filter((question) => question.required).length;
  const answeredCount = activeQuestions.filter((q) => q.required && (
    reviewing ? savedDrafts[q.id] : answerFromDraft(q, drafts[q.id])
  )).length;
  const missing = attempted && unanswered.length > 0;
  const preparingContext = !batch && !reviewing && canStart && !workflowFailed && !filesError &&
    !error && !contextFailure && (filesLoading || hasFiles);

  return (
    <div className="mx-auto flex h-full min-h-0 w-full min-w-0 max-w-[1500px] flex-col gap-4">
      {((error && (batch || !sourceFailure)) || (canEdit && answerEditFailure) || (batch && sourceFailure)) && (
        <div role="alert" className="card flex items-start gap-3 border-danger-200 bg-danger-50 px-5 py-4 text-[13px] text-danger-700">
          <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <div className="min-w-0 flex-1">
            <p className="font-medium">{loadError ? "Could not load Context progress" : answerEditFailure ? "Could not update the Context Package" : sourceFailure ? "Source review paused" : "Context action failed"}</p>
            <p className="mt-0.5 break-words">{error || answerEditFailure || sourceFailure}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {sourceFailure ? <button type="button" className="btn btn--secondary" onClick={onInputs}>Review Inputs</button>
              : <button type="button" className="btn btn--secondary" onClick={refresh}>Refresh</button>}
            {canEdit && answerEditFailure && <button type="button" className="btn btn--secondary" onClick={() => submitAnswers(true)}>Retry update</button>}
            {canStart && failedContextRun?.conversation_id && batch?.answered && !contextDraftId && (
              <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => startContext()}>
                Retry clarification
              </button>
            )}
            {editable && showBatch && !editing && !sourcesChanged && (
              <button
                type="button"
                className="btn btn--secondary"
                disabled={filesLoading || filesError}
                onClick={() => startContext()}
              >
                Prepare Context again
              </button>
            )}
          </div>
        </div>
      )}
      {sourcesChanged && (
        <SourcesChangedNotice editing={editing} editable={editable} onPrepare={() => startContext()} />
      )}
      <section className={`flex min-h-0 flex-1 flex-col overflow-hidden ${noQuestions ? "bg-canvas" : "bg-surface"}`}>
        <PageHeader compact localControls title={batch ? "Clarification questions" : "Prepare Context"}
          subtitle={batch ? "AIAE checks your answers and asks about any remaining gaps." : "AIAE reviews your documents for gaps before preparing the Context Package."} />

        {!noQuestions && batch && (
          <div className="shrink-0 border-b border-line bg-panel px-4 py-3">
            <p className="type-subtitle">
              {clarificationGuidance({ reviewing, editing, answered: batch.answered, checking: busy && !contextDraftId, requiredCount })}
            </p>
          </div>
        )}

        <div data-lifecycle-scroll className={`min-h-0 flex-1 overflow-y-auto ${noQuestions ? "flex flex-col" : ""}`}>
        {loading && !batch && <div className="p-5"><ContentLoadingSkeleton /></div>}
        {!batch && !noQuestions && !loading && !busy && !preparingContext && (
          <PendingContext contextFailure={contextFailure} sourceFailure={sourceFailure} workflowFailed={workflowFailed}
            filesError={filesError} error={error} hasFiles={hasFiles} canStart={canStart}
            onInputs={onInputs} onRetry={() => startContext()} onRetryWorkflow={onRetryWorkflow} />
        )}
        {noQuestions && (
          <div className="flex grow items-center justify-center px-4 py-6">
            <EmptyState icon={CheckCircleIcon} tone="positive" size="sm" className="w-full max-w-xl"
              title="No clarification needed"
              description="Your project inputs provide enough information to prepare the context review. No additional answers are needed." />
          </div>
        )}

        <div>
          <div className="min-w-0">
            <ol aria-label="Clarification questions" className={`m-0 list-none ${activeQuestions.length ? "flex flex-col gap-3 px-4 py-3" : "p-0"}`}>
              {activeQuestions.map((item, index) => {
                const id = `cq-${item.id}`;
                const citedFiles = clarificationSourceFiles(item.sourceReferences, files, item.createdAt);

                return (
                  <li
                    key={item.id}
                    id={id}
                    aria-labelledby={`${id}-title`}
                    className="scroll-mt-3 border border-line bg-panel p-4"
                  >
                    <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-3">
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-ctl bg-ai-50 text-[12px] font-semibold accent-ink tabular-nums" aria-hidden="true">
                        {index + 1}
                      </span>

                      <div className="min-w-0">
                        {(item.topic || !item.required) && <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                          {item.topic && <p className="type-caption font-medium">{item.topic}</p>}
                          {!item.required && <span className="type-caption">Optional</span>}
                        </div>}
                        <h3 id={`${id}-title`} className="type-section-title">
                          {item.question}
                          {item.required && <span className="ml-1 text-danger-600" aria-hidden="true">*</span>}
                        </h3>

                        <AnswerControl
                          name={item.id}
                          question={item}
                          labelledBy={`${id}-title`}
                          draft={reviewing ? savedDrafts[item.id] : drafts[item.id]}
                          onChange={(value) => setDraft(item.id, value)}
                          invalid={missing && unanswered.includes(item)}
                          reviewing={reviewing}
                          disabled={busy}
                        />
                        {(item.reason || citedFiles.length > 0) && (
                          <details className="mt-3 border-t border-line pt-3 text-ui text-ink-2">
                            <summary className="cursor-pointer font-medium">Why we’re asking</summary>
                            {item.reason && <p className="type-paragraph mt-2 max-w-[90ch]">{item.reason}</p>}
                            {citedFiles.length > 0 && <div className="mt-2 flex flex-wrap gap-2">
                              {citedFiles.map((file) => <SourceReference key={file.artifactId} reference={file.name} file={file} href={sourceLink(file)} />)}
                            </div>}
                          </details>
                        )}
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

          </div>
        </div>
        </div>
        {noQuestions && (
          <footer className="z-10 flex shrink-0 flex-wrap items-center justify-end gap-3 border-t border-line bg-surface px-4 py-3">
            <button type="button" className="btn btn--primary" disabled={contextReviewAction?.disabled} onClick={onContinue}>
              {contextReviewAction?.label ?? "Review Context"} <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
            </button>
          </footer>
        )}
        {(batch || reviewing) && !noQuestions && (
          <footer className="shrink-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-b-card border-t border-line bg-surface px-4 py-3">
            <p aria-live="polite" className="flex flex-wrap items-center gap-3 text-[13px] text-ink-2">
              {reviewing && batch?.answered && <span className="inline-flex items-center gap-1.5">
                <CheckCircleIcon className="h-4 w-4 text-success-600" aria-hidden="true" {...ICON} />
                Answers saved
              </span>}
              {batch && <span>{answeredCount} of {requiredCount} required answered</span>}
            </p>
            <div className="flex flex-wrap gap-2">
              {reviewing ? <>
                {canEdit && <button type="button" className="btn btn--secondary" disabled={busy} onClick={startEditing}>Edit answers</button>}
                <button type="button" className="btn btn--primary" disabled={busy || awaitingAnswers || contextReviewAction?.disabled || Boolean(canEdit && answerEditFailure)} onClick={onContinue}>
                  {contextReviewAction?.label ?? "Review Context"} <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
                </button>
              </> : <>
                {!editing && canFill && (
                  <button type="button" className="btn btn--secondary" disabled={busy || sourcesChanged}
                    onClick={() => {
                      setDrafts((prev) => fillRecommendations(activeQuestions, prev));
                      setAttempted(false);
                      setError("");
                    }}>
                    Use recommended answers
                  </button>
                )}
                {editing && <button type="button" className="btn btn--secondary" disabled={busy} onClick={() => { setEditingBatch(null); setError(""); }}>Cancel</button>}
                <button type="button" className="btn btn--primary" disabled={busy || sourcesChanged || (editing && (!canEdit || (!edits.length && !unanswered.length)))} onClick={() => submitAnswers()}>
                  {submitting ? "Checking answers…" : editing ? "Save and update Context" : "Submit answers"}
                </button>
              </>}
            </div>
          </footer>
        )}

      </section>

      {previewFile && (
        <FilePreview key={previewId} file={previewFile} onClose={closePreview} />
      )}
    </div>
  );
}

function SourcesChangedNotice({ editing, editable, onPrepare }) {
  return (
    <section className="card flex flex-wrap items-center justify-between gap-3 px-5 py-4">
      <p className="text-[13px] text-ink-2">{editing
        ? "New documents were uploaded after these questions. Request changes from the Context review to include them."
        : "New documents were uploaded. Prepare an updated Context Package to include them."}</p>
      {editable && !editing && <button type="button" className="btn btn--secondary" onClick={onPrepare}>
        Prepare updated Context
      </button>}
    </section>
  );
}

function AnswerOptions({ question, labelledBy, draft, onChange, disabled }) {
  if (!question.options.length) return null;
  const selected = draft?.choices ?? [];
  return (
    <fieldset disabled={disabled} className="mb-2 min-w-0" aria-labelledby={labelledBy}>
      <legend className="mb-2 text-ui text-ink-2">
        {question.multiple ? "Choose one or more" : "Choose one"} or write your own answer.
      </legend>
      <div className="flex flex-wrap gap-2">
        {question.options.map((option) => (
          <button
            key={option}
            type="button"
            aria-pressed={selected.includes(option)}
            onClick={() => onChange(toggleChoiceDraft(question, draft, option))}
            className="flex max-w-full items-center gap-2 rounded-ctl border border-line bg-surface px-3 py-2 text-left text-ui text-ink hover:border-ai-600 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600 aria-pressed:border-ai-600 aria-pressed:bg-ai-50 aria-pressed:text-ai-700"
          >
            {selected.includes(option) && <CheckCircleIcon aria-hidden="true" className="h-4 w-4 shrink-0" />}
            <span className="min-w-0 wrap-anywhere">
              {option}
              {option === question.recommended && <span className="ml-2 type-caption">Recommended</span>}
            </span>
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function AnswerControl({ name, question, labelledBy, draft, onChange, invalid, reviewing, disabled }) {
  const errorId = `cq-${name}-error`;
  const hasSelection = Boolean(draft?.choices?.length);
  return (
    <div className="mt-3">
      {!reviewing && !question.options.length && question.recommended && (
        <button type="button" disabled={disabled} className="mb-2 text-left text-ui text-ai-700"
          onClick={() => onChange(question.recommended)}>
          Recommended · {question.recommended}
        </button>
      )}
      {!reviewing && <AnswerOptions question={question} labelledBy={labelledBy} draft={draft} onChange={onChange} disabled={disabled} />}
      {reviewing ? (
        <p className="type-paragraph rounded-ctl border border-line bg-surface px-3 py-2.5 whitespace-pre-wrap text-ink">
          {draft || "Left blank"}
        </p>
      ) : hasSelection ? (
        <label className="block text-ui text-ink-2">
          <span id={`cq-${name}-condition-label`}>Condition (optional)</span>
          <textarea maxLength={2000} rows={2} className="field mt-1 w-full resize-y"
            aria-labelledby={`${labelledBy} cq-${name}-condition-label`}
            value={draft.condition} disabled={disabled}
            onChange={(event) => onChange({ ...draft, condition: event.target.value })} />
        </label>
      ) : (
        <textarea maxLength={2000}
          id={`cq-${name}-detail`}
          rows={2}
          className="field w-full resize-y"
          placeholder="Enter your answer"
          value={draft ?? ""}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value)}
          aria-labelledby={labelledBy}
          aria-required={question.required}
          aria-invalid={invalid}
          aria-describedby={invalid ? errorId : undefined}
        />
      )}
      {!reviewing && draft?.length > 2000 && <p role="status" className="mt-1 text-ui text-danger-700">Answer must be 2,000 characters or fewer.</p>}
      {invalid && <ErrorLine id={errorId}>Enter an answer or write “Not sure”.</ErrorLine>}
    </div>
  );
}

function ErrorLine({ id, children }) {
  return (
    <p
      id={id}
      role="alert"
      className="mt-2 flex items-center gap-1.5 text-[13px] leading-5 text-danger-600"
    >
      <XCircleIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      {children}
    </p>
  );
}

/* Resolved citations are shareable links to the stored document. */
function SourceReference({ reference, file, href, row = false }) {
  const { Icon } = FILE_KINDS[file?.type] ?? FILE_KINDS.DOCX;
  const label = row ? (
    <>
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl border border-line bg-n-25 text-ink-3" aria-hidden="true">
        <Icon className="h-4 w-4" {...ICON} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[13px] leading-5 font-medium text-ink [overflow-wrap:anywhere]">{file?.name ?? reference}</span>
        <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{file?.type ? `${file.type} file` : "Document"}</span>
      </span>
    </>
  ) : (
    <>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0 [overflow-wrap:anywhere]">{reference}</span>
    </>
  );
  const rowClass = "flex w-full items-center gap-3 px-4 py-2.5 text-left";

  if (!href) {
    return <span className={row ? rowClass : "inline-flex max-w-[320px] items-center gap-1.5"}>{label}</span>;
  }

  return (
    <Link
      to={href}
      title={`Open ${file.name}`}
      className={row
        ? `${rowClass} hover:bg-n-25 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary`
        : "inline-flex max-w-full items-center gap-1.5 text-primary-ink underline underline-offset-2 hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"}
    >
      {label}
    </Link>
  );
}
