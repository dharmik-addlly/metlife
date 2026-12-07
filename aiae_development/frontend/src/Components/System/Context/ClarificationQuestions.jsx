import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  DocumentIcon,
  TableCellsIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
} from "@heroicons/react/24/outline";
import PageHeader from "../../Layout/PageHeader";
import { LoaderStatus } from "../../../util/Loader";
import { describeRun } from "../Lifecycle/stages";
import { isUsable } from "../../../util/intake";
import FilePreview from "../FilePreview";
import { contextProgress } from "./contextProgress";
import {
  useCreateAgentRunMutation,
  useLazyGetAgentRunQuery,
  useLazyGetConversationQuery,
  useLazyGetConversationsQuery,
} from "../../../features/context/contextApi";
import { unwrapApi } from "../../../features/auth/authUtils";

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



function safeJsonParse(value) {
  if (Array.isArray(value)) return value;
  if (typeof value !== "string" || !value.trim()) return [];
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function parseSuggestedAnswers(message) {
  const raw =
    safeJsonParse(message.suggested_answers_text).length > 0
      ? safeJsonParse(message.suggested_answers_text)
      : safeJsonParse(message.suggested_answers);
  return raw.map((item) => String(item)).filter(Boolean);
}

function parseSourceReferences(message) {
  const raw =
    safeJsonParse(message.question_source_references_text).length > 0
      ? safeJsonParse(message.question_source_references_text)
      : safeJsonParse(message.source_references);
  return raw.map((item) => String(item)).filter(Boolean);
}

function normalizeQuestion(message) {
  const mode = message.question_answer_mode ?? "free_text";
  return {
    id: message.id,
    batchId: message.question_batch_id,
    questionText: message.body,
    why: message.question_reason || "AIAE needs this to finalize the context.",
    sourceReferences: parseSourceReferences(message),
    answerMode: mode,
    suggestedAnswers: parseSuggestedAnswers(message),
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

function answerFromDraft(question, draft) {
  if (!draft) return null;
  if (draft.mode === "skip") return { question_id: question.id, not_sure: true };
  if (draft.mode === "custom") {
    const text = String(draft.text ?? "").trim();
    if (text.toLowerCase() === "not sure") return { question_id: question.id, not_sure: true };
    return text ? { question_id: question.id, custom_answer: text } : null;
  }
  if (draft.mode === "single") {
    return draft.value
      ? { question_id: question.id, selected_answers: [draft.value] }
      : null;
  }
  if (draft.mode === "multiple") {
    const values = Array.isArray(draft.values) ? draft.values.filter(Boolean) : [];
    return values.length
      ? { question_id: question.id, selected_answers: values }
      : null;
  }
  return null;
}

function isDraftComplete(question, draft) {
  if (!question.required) return true;
  return Boolean(answerFromDraft(question, draft));
}

/* The backend names evidence in text; match it to an uploaded file by name. */
const findReferencedFile = (reference, files) => {
  const wanted = reference.trim().toLowerCase();
  return (
    files.find((file) => file.name.toLowerCase() === wanted) ??
    files.find((file) => file.name.toLowerCase().includes(wanted)) ??
    null
  );
};

export default function ClarificationQuestions(props) {
  return <ClarificationQuestionsContent key={props.system?.id ?? "sys-001"} {...props} />;
}

function ClarificationQuestionsContent({
  system,
  inputFiles = [],
  filesLoading,
  filesError,
  activeContextRun,
  contextFailure,
  workflowReady,
  workflowFailed,
  onRetryWorkflow,
  understandingId,
  contextConversationId,
  contextReviewAction,
  canStart = false,
  onReopen,
  onContinue,
  onFiles,
}) {
  const systemId = system?.id ?? "sys-001";
  const [searchParams, setSearchParams] = useSearchParams();
  const [createAgentRun] = useCreateAgentRunMutation();
  const [getAgentRun] = useLazyGetAgentRunQuery();
  const [getConversations] = useLazyGetConversationsQuery();
  const [getConversation] = useLazyGetConversationQuery();

  const [runId, setRunId] = useState(() => sessionStorage.getItem(RUN_POINTER(systemId)) || "");
  const [conversationId, setConversationId] = useState(
    () => sessionStorage.getItem(CONV_POINTER(systemId)) || "",
  );
  const [batch, setBatch] = useState(null);
  const [drafts, setDrafts] = useState({});
  const [loading, setLoading] = useState(true);
  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const [previewId, setPreviewId] = useState(null);
  const [attempted, setAttempted] = useState(false);
  const pollingRef = useRef(null);
  const pollRunRef = useRef(null);
  const mountedRef = useRef(true);
  const autoStartedRef = useRef(false);
  const advanceAfterRun = useRef(false);
  const externalState = useRef({ running: Boolean(activeContextRun), understandingId });

  const creating = searchParams.get("creating") === "1";

  const files = inputFiles.filter(isUsable);
  const hasFiles = files.length > 0;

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
      if (!conv || (conv.system_version_id && conv.system_version_id !== system.workingVersionId) ||
        conv.view_key === "project-conversation" ||
        (!nextBatch && conv.stage_key !== "context" && cid !== contextConversationId)) return null;
      if (mountedRef.current) {
        setBatch(nextBatch);
        if (nextBatch?.answered) {
          contextProgress.write(systemId, (current) =>
            current.finished?.includes("clarification")
              ? current
              : { ...current, finished: [...(current.finished ?? []), "clarification"] },
          );
        }
        // initialize drafts for unanswered batch
        if (nextBatch && !nextBatch.answered) {
          setDrafts((prev) => {
            const next = { ...prev };
            for (const q of nextBatch.questions) {
              if (!(q.id in next)) next[q.id] = null;
            }
            return next;
          });
        }
      }
      return conv;
    },
    [contextConversationId, getConversation, system.workingVersionId, systemId],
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
      item.stage_key === "context" && item.view_key !== "project-conversation" &&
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
    setError("");
    try {
      const cid = await resolveConversation();
      if (!cid && !runId) {
        setBatch(null);
      }
    } catch (e) {
      if (mountedRef.current) setError(e?.data?.message || e?.message || "Could not load clarification state.");
    } finally {
      if (mountedRef.current) setLoading(false);
    }
  }, [resolveConversation, runId]);

  useEffect(() => {
    mountedRef.current = true;
    const t = setTimeout(() => {
      void refresh();
    }, 0);
    return () => {
      mountedRef.current = false;
      clearTimeout(t);
      if (pollingRef.current) clearTimeout(pollingRef.current);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [systemId]);

  useEffect(() => {
    const running = Boolean(activeContextRun);
    if (running) advanceAfterRun.current = true;
    const previous = externalState.current;
    externalState.current = { running, understandingId };
    if (!runId && ((previous.running && !running) || previous.understandingId !== understandingId)) {
      void refresh();
    }
  }, [activeContextRun, refresh, runId, understandingId]);

  useEffect(() => {
    if (understandingId && advanceAfterRun.current) {
      advanceAfterRun.current = false;
      onContinue?.();
    }
  }, [onContinue, understandingId]);

  const pollRun = useCallback(
    async (id) => {
      if (!id) return;
      try {
        const res = await getAgentRun({ systemId, runId: id }).unwrap();
        const run = unwrapApi(res) ?? res;
        if (!mountedRef.current) return;
        setProgress(run?.current_message || `Context run: ${run?.status ?? "unknown"}`);
        if (run?.conversation_id) saveConversation(run.conversation_id);

        if (TERMINAL.has(run?.status)) {
          clearRun();
          if (run?.status === "failed" || run?.status === "cancelled") {
            setError(run.current_message || `Context run ${run.status}. Run ID: ${id}.`);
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
    setProgress("Queued for analysis");
    advanceAfterRun.current = true;
    try {
      const payload = await createAgentRun({
        systemId,
        idempotencyKey: automatic ? `prepare-context-${system.workingVersionId}` : crypto.randomUUID(),
        command: {
          action: "start_context",
          view_key: "context",
          ...(!automatic && conversationId ? { conversation_id: conversationId } : {}),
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
  }, [canStart, conversationId, createAgentRun, creating, saveConversation, saveRun, setSearchParams, system.workingVersionId, systemId]);

  useEffect(() => {
    if (!workflowReady || workflowFailed || !canStart || !hasFiles || autoStartedRef.current || loading || filesLoading ||
      filesError || batch || runId || activeContextRun || understandingId || contextFailure || error) return;
    const timer = setTimeout(() => {
      autoStartedRef.current = true;
      void startContext(true);
    }, 0);
    return () => clearTimeout(timer);
  }, [activeContextRun, batch, canStart, contextFailure, error, filesError, filesLoading, hasFiles, loading, runId, startContext, understandingId, workflowFailed, workflowReady]);

  const activeQuestions = batch?.questions ?? [];
  const unanswered = activeQuestions.filter((q) => !isDraftComplete(q, drafts[q.id]));

  const setDraft = (questionId, value) => {
    setDrafts((prev) => ({ ...prev, [questionId]: value }));
    setAttempted(false);
    onReopen?.();
  };

  const submitAnswers = async () => {
    setAttempted(true);
    if (!batch || unanswered.length > 0) {
      document.getElementById(`cq-${unanswered[0]?.id}`)?.scrollIntoView({
        behavior: "smooth", block: "center",
      });
      return;
    }
    setSubmitting(true);
    advanceAfterRun.current = true;
    setError("");
    setProgress("Submitting answers...");
    try {
      const answers = activeQuestions
        .map((q) => answerFromDraft(q, drafts[q.id]))
        .filter(Boolean);

      const payload = await createAgentRun({
        systemId,
        idempotencyKey: crypto.randomUUID(),
        command: {
          action: "submit_answers",
          conversation_id: conversationId,
          question_batch_id: batch.batchId,
          answers,
        },
      }).unwrap();
      const run = unwrapApi(payload) ?? payload;

      if (run?.id) saveRun(run.id);
      if (run?.conversation_id) saveConversation(run.conversation_id);
    } catch (e) {
      setSubmitting(false);
      setError(e?.data?.message || e?.message || "Could not submit answers.");
    }
  };

  const previewFile = previewId ? files.find((f) => f.id === previewId) ?? null : null;

  if (loading) {
    return (
      <div className="card mx-auto flex h-full min-h-0 w-full min-w-0 max-w-[1500px] flex-col gap-4">
        <PageHeader localControls title="Clarification questions" subtitle="Resolve missing or unclear information before reviewing the project context." />
        <LoaderStatus title="Loading clarification questions" />
      </div>
    );
  }

  const busy = Boolean(runId || activeContextRun) || starting || submitting;
  const reviewing = Boolean(batch?.answered) || Boolean(understandingId) || Boolean(batch && !canStart);
  const showBatch = batch && !reviewing;
  const noQuestions = reviewing && !batch;
  const sourcesChanged = showBatch && files.some(
    (file) => Date.parse(file.uploadedAt) > Date.parse(activeQuestions[0]?.createdAt),
  );
  const entries = activeQuestions.map((question) => ({
    id: question.id,
    question: { ...question, question: question.questionText, reason: question.why },
  }));
  const requiredCount = activeQuestions.filter((question) => question.required).length;
  const savedAnswerIds = new Set((batch?.answers ?? []).map((answer) => answer.reply_to_message_id));
  const answeredCount = reviewing
    ? activeQuestions.filter((question) => question.required && savedAnswerIds.has(question.id)).length
    : requiredCount - unanswered.length;
  const missing = attempted && unanswered.length > 0;
  const savedDrafts = Object.fromEntries((batch?.answers ?? []).map((answer) => [
    answer.reply_to_message_id,
    answer.body === "Not sure" ? { mode: "skip" } : { mode: "custom", text: answer.body },
  ]));


  if (busy) {
    return (
      <div className="card mx-auto flex h-full w-full max-w-[1500px] flex-col">
        <PageHeader localControls title="Clarification questions" subtitle="Resolve missing or unclear information before reviewing the project context." />
        <LoaderStatus
          title={submitting ? "Preparing your Context review" : "Preparing your clarification questions"}
          subtitle={activeContextRun ? describeRun(activeContextRun) : progress || "Analyzing the project inputs."}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto flex h-full min-h-0 w-full min-w-0 max-w-[1500px] flex-col gap-4">
      {error && (
        <div role="alert" className="card flex items-start gap-3 border-danger-200 bg-danger-50 px-5 py-4 text-[13px] text-danger-700">
          <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <div className="min-w-0 flex-1">
            <p className="font-medium">Context action failed</p>
            <p className="mt-0.5 break-words">{error}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn btn--secondary" onClick={refresh}>Refresh</button>
            {showBatch && !sourcesChanged && (
              <button
                type="button"
                className="btn btn--secondary"
                disabled={filesLoading || filesError}
                onClick={() => startContext()}
              >
                Regenerate questions
              </button>
            )}
          </div>
        </div>
      )}
      {sourcesChanged && (
        <section className="card flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <p className="text-[13px] text-ink-2">New documents were uploaded. Regenerate the questions to include them.</p>
          <button type="button" className="btn btn--secondary" onClick={() => startContext()}>
            Regenerate questions
          </button>
        </section>
      )}
      <section className="card flex min-h-0 flex-1 flex-col overflow-hidden">
        <PageHeader localControls title="Clarification questions" subtitle="Resolve missing or unclear information before reviewing the project context." />

        {noQuestions ? (
          <header className="flex shrink-0 flex-wrap items-center justify-between gap-x-8 gap-y-4 border-b border-line px-5 py-5 sm:px-6">
            <div className="min-w-0">
              <p className="flex items-center gap-1.5 text-[13px] leading-5 font-medium text-ink-2"><CheckCircleIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />No clarification needed</p>
              <p className="mt-1.5 text-[13px] leading-5 text-ink-2">{contextReviewAction?.hint ?? "The Context review is available for this project."}</p>
            </div>
          </header>
        ) : batch && (
          <div className="shrink-0 border-b border-line px-5 py-4 sm:px-6">
            <p className="text-[13px] leading-5 text-ink-2">
              {reviewing ? "Your saved answers informed the Context review." : <>
                {requiredCount > 0
                  ? `Answer the ${requiredCount} required ${requiredCount === 1 ? "question" : "questions"} (*).`
                  : "All questions are optional."}{" "}
                Type “Not sure” if you don’t know an answer. You can leave optional questions blank.
              </>}
            </p>
          </div>
        )}

        <div data-lifecycle-scroll className="min-h-0 flex-1 overflow-y-auto">
        {!batch && !reviewing && canStart && (
          workflowFailed ? <div className="px-5 py-6 sm:px-6">
            <p role="alert" className="hint">Could not load project progress.</p>
            <button type="button" className="btn btn--secondary mt-3" onClick={onRetryWorkflow}>Retry status check</button>
          </div>
            : filesError ? <p role="alert" className="hint px-5 py-6">Could not load your project documents.</p>
            : error || contextFailure ? <div className="px-5 py-6 sm:px-6">
              {contextFailure && !error && <p role="alert" className="hint">{contextFailure}</p>}
              <button type="button" className="btn btn--secondary" onClick={() => startContext()}>Retry analysis</button>
            </div>
            : filesLoading || hasFiles ? <div className="p-5"><LoaderStatus title="Preparing Context" /></div>
            : <div className="px-5 py-6 sm:px-6">
              <p className="hint">Context analysis starts automatically when you add an input document.</p>
              <button type="button" className="btn btn--secondary mt-3" onClick={onFiles}>Open files</button>
            </div>
        )}
        {!batch && !reviewing && !canStart && (
          <p className="px-5 py-6 text-sm text-ink-2">Saved clarification questions could not be located.</p>
        )}
        {noQuestions && (
          <section className="flex min-h-0 flex-1 flex-col" aria-labelledby="clarification-source-title">
            <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-line bg-n-25 px-5 py-3 sm:px-6">
              <h4 id="clarification-source-title" className="text-[13px] leading-5 font-semibold text-ink">Sources and inputs</h4>
              <span className="text-[12px] leading-5 text-ink-3">{files.length} {files.length === 1 ? "document" : "documents"}</span>
            </div>
            {files.length ? <ul className="min-h-0 flex-1 divide-y divide-line overflow-y-auto" tabIndex={0} aria-label="Source documents">
              {files.map((file) => <li key={file.id}>
                <SourceReference reference={file.name} file={file} onOpen={setPreviewId} row />
              </li>)}
            </ul> : <p className="px-5 py-5 text-[13px] leading-5 text-ink-3 sm:px-6">No documents have been added.</p>}
          </section>

        )}

        <div>
          <div className="min-w-0">
            <ol className="m-0 list-none p-0">
              {entries.map(({question: item}, index) => {
                const id = `cq-${item.id}`;

                return (
                  <li
                    key={item.id}
                    id={id}
                    className="scroll-mt-20 border-b border-line px-5 py-5 last:border-b-0 sm:px-6 md:scroll-mt-24"
                  >
                    <div className="grid grid-cols-[auto_minmax(0,1fr)] gap-3">
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-n-100 text-[12px] leading-none font-semibold text-ink-2 tabular-nums">
                        {index + 1}
                      </span>

                      <div className="min-w-0">
                        <h3 id={`${id}-title`} className="text-[15px] leading-6 font-semibold text-ink">
                          {item.question}
                          {item.required && <span className="ml-1 text-danger-600" aria-hidden="true">*</span>}
                        </h3>

                        {item.sourceReferences?.length ? (
                          <details className="mt-2 text-[12px] leading-5 text-ink-3">
                            <summary className="cursor-pointer">References ({item.sourceReferences.length})</summary>
                            <div className="mt-1 flex flex-wrap gap-3">
                            {item.sourceReferences.map((reference) => (
                              <SourceReference
                                key={reference}
                                reference={reference}
                                file={findReferencedFile(reference, files)}
                                onOpen={setPreviewId}
                              />
                            ))}
                            </div>
                          </details>
                        ) : null}

                        <AnswerControl
                          name={item.id}
                          question={item}
                          labelledBy={`${id}-title`}
                          draft={reviewing ? savedDrafts[item.id] : drafts[item.id]}
                          onChange={(value) => setDraft(item.id, value)}
                          error={missing && !isDraftComplete(item, drafts[item.id]) ? "Enter an answer or type “Not sure”." : null}
                          reviewing={reviewing}
                        />
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

          </div>
        </div>
        </div>
        {(batch || reviewing) && !noQuestions && (
          <footer className="shrink-0 z-10 flex flex-wrap items-center justify-between gap-3 rounded-b-card border-t border-line bg-surface px-5 py-4 shadow-[0_-4px_16px_rgba(12,31,57,0.06)] sm:px-6">
            <p aria-live="polite" className="flex flex-wrap items-center gap-3 text-[13px] text-ink-2">
              {reviewing && batch && <span className="inline-flex items-center gap-1.5">
                <CheckCircleIcon className="h-4 w-4 text-success-600" aria-hidden="true" {...ICON} />
                Answers saved
              </span>}
              {batch && <span>{answeredCount} of {requiredCount} required answered</span>}
            </p>
            {reviewing ? (
              <button type="button" className="btn btn--primary" disabled={contextReviewAction?.disabled} onClick={onContinue}>
                {contextReviewAction?.label ?? "Review Understanding"} <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
              </button>
            ) : (
              <button type="button" className="btn btn--primary" disabled={sourcesChanged} onClick={submitAnswers}>
                Save answers
              </button>
            )}
          </footer>
        )}
        {noQuestions && <footer className="z-10 flex shrink-0 justify-end rounded-b-card border-t border-line bg-surface px-5 py-4 shadow-[0_-4px_16px_rgba(12,31,57,0.06)] sm:px-6">
          <button type="button" className="btn btn--primary" disabled={contextReviewAction?.disabled} onClick={onContinue}>
            {contextReviewAction?.label ?? "Review Understanding"} <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
          </button>
        </footer>}
      </section>

      {previewFile && (
        <FilePreview file={previewFile} onClose={() => setPreviewId(null)} />
      )}
    </div>
  );
}

function AnswerControl({ name, question, labelledBy, draft, onChange, error, reviewing }) {
  const detail = draft?.mode === "skip" ? "Not sure" : draft?.text ?? "";
  const errorId = `cq-${name}-error`;
  const hint = question.answerHint || question.reason;
  const hintId = `cq-${name}-hint`;
  const describedBy = [hint && hintId, error && errorId].filter(Boolean).join(" ");
  return (
    <div className="mt-2">
      {hint && <p id={hintId} className="hint mb-2">{hint}</p>}
      {reviewing ? (
        <p className="rounded-ctl border border-line bg-n-25 px-3 py-2.5 text-[14px] leading-6 whitespace-pre-wrap text-ink">
          {detail || "Left blank"}
        </p>
      ) : <textarea
        id={`cq-${name}-detail`}
        rows={3}
        className="field min-h-[80px] w-full resize-y"
        placeholder="Enter your answer"
        value={detail}
        onChange={(event) => onChange({ mode: "custom", text: event.target.value })}
        aria-labelledby={labelledBy}
        aria-required={question.required}
        aria-invalid={!!error}
        aria-describedby={describedBy || undefined}
      />}
      {error && <ErrorLine id={errorId}>{error}</ErrorLine>}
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

/* Evidence a question was drawn from: quiet text, never an answer. A name that
   matches an uploaded file opens that file's details. */
function SourceReference({ reference, file, onOpen, row = false }) {
  const { Icon } = FILE_KINDS[file?.type] ?? FILE_KINDS.DOCX;
  const previewable = Boolean(file && file.guardrail !== undefined);
  const label = row ? (
    <>
      <span className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl border border-line bg-n-25 text-ink-3" aria-hidden="true">
        <Icon className="h-4 w-4" {...ICON} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-[13px] leading-5 font-medium text-ink [overflow-wrap:anywhere]">{file?.name ?? reference}</span>
        <span className="mt-0.5 block text-[12px] leading-5 text-ink-3">{[file?.sourceType, file?.type, file?.size].filter(Boolean).join(" · ")}</span>
      </span>
      {previewable && <ArrowRightIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />}
    </>
  ) : (
    <>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0 truncate">{file?.name ?? reference}</span>
    </>
  );
  const rowClass = "flex w-full items-center gap-3 px-5 py-3.5 text-left sm:px-6";

  if (!previewable) {
    return <span className={row ? rowClass : "inline-flex max-w-[320px] items-center gap-1.5"}>{label}</span>;
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(file.id)}
      title={`Open details for ${file.name}`}
      aria-label={`Open details for ${file.name}`}
      className={row
        ? `${rowClass} hover:bg-n-25 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary`
        : "inline-flex max-w-[320px] items-center gap-1.5 underline decoration-line-strong underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-ink-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"}
    >
      {label}
    </button>
  );
}
