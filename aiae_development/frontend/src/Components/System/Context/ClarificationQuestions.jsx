import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useSearchParams } from "react-router-dom";
import {
  ArrowRightIcon,
  CheckCircleIcon,
  ChevronDownIcon,
  DocumentIcon,
  FolderIcon,
  TableCellsIcon,
  XCircleIcon,
  ExclamationTriangleIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import InfoButton from "../../../util/InfoButton";
import Loader from "../../../util/Loader";
import { asSource, isUsable, uniqueSources } from "../../../util/intake";
import { intakeProgress } from "../Intake/intakeProgress";
import FilePreview from "../FilePreview";
import PageHeader from "../../Layout/PageHeader";
import { contextProgress } from "./contextProgress";
import {
  useCreateAgentRunMutation,
  useLazyGetAgentRunQuery,
  useLazyGetConversationQuery,
  useLazyGetConversationsQuery,
} from "../../../features/context/contextApi";
import { unwrapApi } from "../../../features/auth/authUtils";
import { documentGroups, referenceDocuments } from "../../../data/mockData";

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



const referenceSources = () =>
  documentGroups.flatMap((group) =>
    (referenceDocuments[group.id] ?? []).map((file) => ({
      ...asSource(file),
      group,
    })),
  );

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

  // Check if answered: any clarification_answer with same batch exists for each question?
  // Simpler: if there are clarification_answer messages with this batch id, treat batch as answered
  // when every question has an answer. But backend can have partial; use answer count heuristic.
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
  // Fallback: if we can't map reliably, consider answered when answer count >= question count.
  const answered =
    normalized.length > 0 &&
    (normalized.every((q) => answeredQuestionIds.has(q.id)) ||
      answers.length >= normalized.length);

  return { batchId: selected.batchId, questions: normalized, answered, answers };
}

function answerFromDraft(question, draft) {
  if (!draft) return null;
  if (draft.mode === "skip") return { question_id: question.id, not_sure: true };
  if (draft.mode === "custom") {
    const text = String(draft.text ?? "").trim();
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
  onReopen,
  onContinue,
}) {
  const systemId = system?.id ?? "sys-001";
  const [searchParams, setSearchParams] = useSearchParams();
  const location = useLocation();
  const intake = intakeProgress.use(systemId);
  const [createAgentRun, createState] = useCreateAgentRunMutation();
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

  const creating = searchParams.get("creating") === "1";

  const files = useMemo(
    () =>
      uniqueSources([...referenceSources(), ...(intake.sources || [])]).filter(
        isUsable,
      ),
    [intake.sources],
  );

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
      if (mountedRef.current) {
        setBatch(nextBatch);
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
    [getConversation, systemId],
  );

  const resolveConversation = useCallback(async () => {
    // Try stored conversation, then list context conversations.
    if (conversationId) {
      try {
        await loadConversation(conversationId);
        return conversationId;
      } catch {
        // fall through
      }
    }
    const res = await getConversations({ systemId, stageKey: "context" }).unwrap();
    const list = unwrapApi(res);
    const items = Array.isArray(list) ? list : list?.items ?? [];
    const sorted = [...items].sort((a, b) =>
      String(b.created_at ?? "").localeCompare(String(a.created_at ?? "")),
    );
    const found = sorted[0];
    if (found?.id) {
      saveConversation(found.id);
      await loadConversation(found.id);
      return found.id;
    }
    return "";
  }, [conversationId, getConversations, loadConversation, saveConversation, systemId]);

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
            setError(`Context run ${run.status}${run.error_code ? `: ${run.error_code}` : ""}. Run ID: ${id}.`);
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

  const startContext = useCallback(async () => {
    setError("");
    setStarting(true);
    setProgress("Queued — waiting for the agent worker");
    try {
      const payload = await createAgentRun({
        systemId,
        idempotencyKey: crypto.randomUUID(),
        command: {
          action: "start_context",
          view_key: "context",
          ...(conversationId ? { conversation_id: conversationId } : {}),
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
  }, [conversationId, createAgentRun, creating, saveConversation, saveRun, setSearchParams, systemId]);

  useEffect(() => {
    if (autoStartedRef.current || loading) return;
    const shouldAutoStart = creating || location.state?.startContext;
    const hasActiveBatch = batch && !batch.answered;
    if (shouldAutoStart && !runId && !hasActiveBatch) {
      autoStartedRef.current = true;
      setTimeout(() => {
        void startContext();
      }, 0);
    }
  }, [batch, creating, loading, location.state, runId, startContext]);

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

      contextProgress.write(systemId, (current) => ({
        ...current,
        finished: [...new Set([...(current.finished ?? []), "clarification"])],
      }));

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
      <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
        <div className="card px-6 py-8 text-[13px] text-ink-2">Loading clarification questions...</div>
      </div>
    );
  }

  const busy = Boolean(runId) || starting || submitting;
  const showBatch = batch && !batch.answered;
  const reviewing = Boolean(batch?.answered);
  const entries = activeQuestions.map((question) => ({
    id: question.id,
    question: { ...question, question: question.questionText, reason: question.why },
  }));
  const answeredCount = reviewing ? entries.length : entries.length - unanswered.length;
  const remainingCount = reviewing ? 0 : unanswered.length;
  const missing = attempted && unanswered.length > 0;
  const savedDrafts = Object.fromEntries((batch?.answers ?? []).map((answer) => [
    answer.reply_to_message_id,
    answer.body === "Not sure" ? { mode: "skip" } : { mode: "custom", text: answer.body },
  ]));
  const questionSources = [...new Set(activeQuestions.flatMap((question) => question.sourceReferences))]
    .map((reference) => findReferencedFile(reference, files))
    .filter(Boolean)
    .filter((file, index, all) => all.findIndex((item) => item.id === file.id) === index);

  if (busy) {
    return (
      <div className="flex justify-center py-10">
        <Loader
          title={submitting ? "Analysing your files" : "Creating your lead nurturing system"}
          subtitle={progress || "AIAE is preparing your clarification questions."}
          lines={files.map((file) => ({ id: file.id, label: `Reading ${file.name}` }))}
          agent={{
            title: "Discovery agent",
            icon: SparklesIcon,
            desc: "Reads each file and pulls out the answers AIAE still needs from you",
          }}
        />
      </div>
    );
  }

  return (
    <div className="mx-auto flex w-full min-w-0 max-w-[1500px] flex-col gap-4">
      {reviewing && (
        <section className="card flex flex-wrap items-center gap-3 border-success-200 bg-success-50 px-5 py-4">
          <CheckCircleIcon
            className="h-6 w-6 shrink-0 text-success-600"
            aria-hidden="true"
            {...ICON}
          />

          <div className="min-w-0 flex-1">
            <p className="text-[15px] leading-5 font-semibold text-ink">
              {answeredCount} answers saved
            </p>
            <p className="mt-0.5 text-[13px] leading-5 text-ink-2">
              Review the selected options before AIAE uses them in Understanding.
            </p>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <button type="button" className="btn btn--primary" onClick={onContinue}>
              Review Understanding
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          </div>
        </section>
      )}

      {error && (
        <div role="alert" className="card flex items-start gap-3 border-danger-200 bg-danger-50 px-5 py-4 text-[13px] text-danger-700">
          <ExclamationTriangleIcon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <div className="min-w-0 flex-1">
            <p className="font-medium">Context action failed</p>
            <p className="mt-0.5 break-words">{error}</p>
          </div>
          <button type="button" className="btn btn--secondary" onClick={refresh}>Refresh</button>
        </div>
      )}
      <section className="card">
        <PageHeader
          eyebrow="Context · Clarification"
          title="Confirm the starting details"
          subtitle={`Answer these ${entries.length} questions about your current process. Use Skip for anything not known.`}
          stats={[
            { label: "Questions", value: entries.length },
            { label: "Answered", value: answeredCount },
            { label: "Remaining", value: remainingCount, tone: remainingCount > 0 ? "warning" : "approved" },
          ]}
        />
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-line bg-n-25 px-5 py-3 sm:px-6">
          <div className="min-w-0 flex-1 max-w-[360px]">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-3" aria-live="polite">
              <span className="font-medium text-ink">{answeredCount} of {entries.length} responses</span>
              <span>{reviewing ? "Saved" : "Not saved yet"}</span>
            </div>
            <div className="mt-2 h-1 overflow-hidden rounded-full bg-n-100" role="progressbar" aria-label="Clarification responses" aria-valuemin={0} aria-valuemax={entries.length || 1} aria-valuenow={answeredCount}>
              <div className="h-full rounded-full bg-primary transition-[width] duration-300" style={{ width: `${entries.length ? answeredCount / entries.length * 100 : 0}%` }} />
            </div>
          </div>
          {!reviewing && showBatch && <button type="button" className="btn btn--primary" onClick={submitAnswers}>Save and continue <ArrowRightIcon className="h-4 w-4" /></button>}
        </div>

        {!showBatch && !reviewing && (
          <div className="px-5 py-8 sm:px-6">
            <p className="text-[13px] leading-5 text-ink-3">Start context analysis to prepare your clarification questions.</p>
            <button type="button" className="btn btn--primary mt-4" onClick={startContext} disabled={createState.isLoading}>Start context analysis</button>
            <button type="button" className="btn btn--secondary ml-2 mt-4" onClick={refresh}>Refresh</button>
          </div>
        )}
        <details className="border-b border-line bg-n-25">
          <summary className="flex cursor-pointer list-none items-center gap-2 px-5 py-3 text-[13px] leading-5 font-semibold text-ink sm:px-6 [&::-webkit-details-marker]:hidden">
            <FolderIcon className="h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
            Question source
            <span className="tag">{questionSources.length}</span>
            <ChevronDownIcon className="ml-auto h-4 w-4 shrink-0 text-ink-3" aria-hidden="true" {...ICON} />
          </summary>
          <div className="border-t border-line px-5 py-3 sm:px-6">
            {questionSources.length ? (
              <div className="flex flex-wrap gap-2" aria-label="Question sources">
                {questionSources.map((file) => (
                  <SourceReference
                    key={file.id}
                    reference={file.name}
                    file={file}
                    onOpen={setPreviewId}
                  />
                ))}
              </div>
            ) : (
              <p className="text-[13px] leading-5 text-ink-3">
                No documents are cited by these questions.
              </p>
            )}
          </div>
        </details>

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
                      <span className="grid h-6 w-6 shrink-0 place-items-center rounded-xs bg-blue-50 text-[12px] leading-none font-semibold text-blue-700 tabular-nums">
                        {String(index + 1).padStart(2, "0")}
                      </span>

                      <div className="min-w-0">
                        <h2 id={`${id}-title`} className="text-[15px] leading-6 font-semibold text-ink">{item.question}</h2>
                        <p className="mt-1 max-w-[760px] text-[13px] leading-5 text-ink-3">
                          {item.reason}
                        </p>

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
                          error={missing && !isDraftComplete(item, drafts[item.id]) ? "Write your answer or select Skip." : null}
                          reviewing={reviewing}
                        />
                      </div>
                    </div>
                  </li>
                );
              })}
            </ol>

            <div className="flex flex-col gap-3 rounded-b-card border-t border-line bg-n-25 px-6 py-4 sm:flex-row sm:items-center sm:justify-between ">
              <p aria-live="polite" className="text-[13px] leading-5 text-ink-3">
                {missing
                  ? `${unanswered.length} of ${entries.length} still to answer`
                  : reviewing
                    ? `${entries.length} answered · answers save together`
                    : "Type an answer or skip each question. Answers save together."}
              </p>

              {!reviewing && showBatch && (
                <div className="flex shrink-0 flex-wrap gap-2">
                  <button type="button" className="btn btn--primary" onClick={submitAnswers}>
                    Save and continue
                    <ArrowRightIcon className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </section>

      {previewFile && (
        <FilePreview file={previewFile} onClose={() => setPreviewId(null)} />
      )}
    </div>
  );
}

function AnswerControl({ name, question, labelledBy, draft, onChange, error, reviewing }) {
  const skipped = draft?.mode === "skip";
  const detail = draft?.text ?? "";
  const errorId = `cq-${name}-error`;
  return (
    <div className="mt-3">
      <div role="group" aria-labelledby={labelledBy} className="flex gap-2">
        <button type="button" disabled={reviewing} aria-pressed={!skipped} className={`btn btn--sm ${!skipped ? "btn--primary" : "btn--secondary"}`} onClick={() => { if (skipped) onChange({ mode: "custom", text: "" }); }}>Answer</button>
        <button type="button" disabled={reviewing} aria-pressed={skipped} className={`btn btn--sm ${skipped ? "btn--primary" : "btn--secondary"}`} onClick={() => onChange({ mode: "skip" })}>Skip</button>
      </div>
      {!skipped && <div className="mt-3 max-w-[720px]">
        <div className="flex items-center justify-between gap-2">
          <label className="label" htmlFor={`cq-${name}-detail`}>Your answer</label>
          <InfoButton
            title={question.topic || "Why this question"}
            what={question.reason}
            action={question.answerHint}
            next={question.ifSkipped}
            whatLabel="Why this matters"
            actionLabel="How to answer"
            nextLabel="If you skip"
          />
        </div>
        <textarea id={`cq-${name}-detail`} rows={3} className="field mt-1.5 min-h-[80px] w-full resize-y" placeholder="Type your answer here..." value={detail} readOnly={reviewing} onChange={(event) => onChange({ mode: "custom", text: event.target.value })} aria-invalid={!!error} aria-describedby={`cq-${name}-hint${error ? ` ${errorId}` : ""}`} />
        <p id={`cq-${name}-hint`} className="hint mt-1.5">{question.answerHint || question.reason}</p>
      </div>}
      {skipped && <p className="hint mt-2">Skipped</p>}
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
function SourceReference({ reference, file, onOpen }) {
  const { Icon } = FILE_KINDS[file?.type] ?? FILE_KINDS.DOCX;
  const label = (
    <>
      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" {...ICON} />
      <span className="min-w-0 truncate">{file?.name ?? reference}</span>
    </>
  );

  if (!file || file.guardrail === undefined) {
    return (
      <span className="inline-flex max-w-[320px] items-center gap-1.5">{label}</span>
    );
  }

  return (
    <button
      type="button"
      onClick={() => onOpen(file.id)}
      title={`Open details for ${file.name}`}
      aria-label={`Open details for ${file.name}`}
      className="inline-flex max-w-[320px] items-center gap-1.5 underline decoration-line-strong underline-offset-2 transition-colors duration-150 hover:text-ink hover:decoration-ink-3 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ai-600"
    >
      {label}
    </button>
  );
}
