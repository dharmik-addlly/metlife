import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  ArrowRightIcon,
  ArrowUpIcon,
  ArrowUturnLeftIcon,
  ChartBarIcon,
  CheckCircleIcon,
  ClockIcon,
  FolderOpenIcon,
  ForwardIcon,
  PaperClipIcon,
  PlusIcon,
  ShieldCheckIcon,
  UserGroupIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import BotIcon from "../../util/BotIcon";
import ProgressRing from "../../util/ProgressRing";
import { useExit } from "../../util/useExit";
import { Spinner } from "../../util/Loader";
import { systemChat, systemFiles } from "../../data/mockData";
import {
  ACCEPT_ATTR,
  INTAKE_STATUS,
  statusOf,
} from "../../util/intake";
import {
  addIntakeSources,
  updateIntakeSource,
} from "./Intake/intakeProgress";
import { IntakeStatus, SourceIntakeDrawer } from "./Intake/SourceIntake";

const ICON = { strokeWidth: 1.75 };

/** One icon per suggestion, in the order the suggestions are given. */
const SUGGESTION_ICONS = [ForwardIcon, ChartBarIcon, FolderOpenIcon, UserGroupIcon];

export default function ConversationPanel({
  system,
  moduleName,
  stageIndex,
  stageTotal,
  modulePercent,
  decision = null,
  scope = null,
  ask = "",
  onAnswerDecision,
  onAnswerScope,
  onClose: close,
  onOpenHistory,
}) {
  const [closing, onClose] = useExit(close);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState(ask);
  const [attached, setAttached] = useState([]);
  const [detailsId, setDetailsId] = useState(null);
  const threadRef = useRef(null);
  const inputRef = useRef(null);
  const attachRef = useRef(null);

  const send = (text) => {
    const question = text.trim();
    if (!question) return;

    if (scope && onAnswerScope?.(null, question)) {
      setDraft("");
      return;
    }

    setMessages((thread) => [
      ...thread,
      { id: `m-${thread.length}`, author: "you", text: question },
    ]);
    setDraft("");
  };

  useEffect(() => {
    const node = threadRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [messages]);

  useEffect(() => {
    if (window.matchMedia("(pointer: fine)").matches) inputRef.current?.focus();
  }, []);

  useEffect(() => {
    const node = inputRef.current;
    if (!node) return;
    node.style.height = "auto";
    node.style.height = `${Math.min(node.scrollHeight, 120)}px`;
  }, [draft]);

  const openQuestions = systemFiles.questionsTotal - systemFiles.questionsAnswered;

  /* Guardrails run before a file enters the conversation: screen it, record
     the intake source, then open the Source details drawer so the status and
     permission are visible and correctable here. */
  const attach = (event) => {
    const picked = [...event.target.files];
    if (!picked.length) {
      event.target.value = "";
      return;
    }

    const added = addIntakeSources(system.id, picked, "dir-001");
    setAttached((current) => [...current, ...added]);

    const counts = added.reduce((acc, source) => {
      const status = statusOf(source);
      acc[status] = (acc[status] ?? 0) + 1;
      return acc;
    }, {});
    const summary = Object.entries(counts)
      .map(([status, n]) => `${n} ${INTAKE_STATUS[status].label.toLowerCase()}`)
      .join(" · ");

    setMessages((thread) => [
      ...thread,
      {
        id: `m-${thread.length}`,
        author: "you",
        text: `Attached ${added.map((source) => source.name).join(", ")}`,
      },
      {
        id: `m-${thread.length}-aiae`,
        author: "aiae",
        text: `Recorded at intake — ${summary}. AIAE reads accepted sources only; the rest waits on a confirmed permission.`,
        files: added,
      },
    ]);
    setDetailsId(added[0]?.id ?? null);
    event.target.value = "";
  };

  const updateAttached = (id, patch) => {
    updateIntakeSource(
      system.id,
      id,
      patch,
      attached.find((file) => file.id === id),
    );
    setAttached((current) =>
      current.map((file) => (file.id === id ? { ...file, ...patch } : file)),
    );
    setMessages((thread) =>
      thread.map((message) =>
        message.files
          ? {
              ...message,
              files: message.files.map((file) =>
                file.id === id ? { ...file, ...patch } : file,
              ),
            }
          : message,
      ),
    );
  };

  const detailsFile = detailsId
    ? attached.find((file) => file.id === detailsId) ?? null
    : null;

  return (
    <aside
      role="dialog"
      aria-modal="true"
      aria-label={`Conversation about ${system.name}`}
      data-closing={closing || undefined}
      className="drawer-panel fixed inset-y-0 right-0 z-[70] flex w-full max-w-[420px] flex-col overflow-hidden border-l border-line bg-surface shadow-xl"
    >
      <header className="relative flex shrink-0 items-center gap-3 px-4 py-3.5">
        <Spinner size={36} className="orb--calm" />

        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-5 font-semibold text-ink">
            Conversation
          </p>
          <p className="mt-0.5 flex items-center gap-1.5 text-[12px] leading-4 text-ink-3">
            <span className="relative grid h-2 w-2 shrink-0 place-items-center">
              <span
                aria-hidden="true"
                className="loader-ping"
                style={{ "--ping": "var(--success-600)" }}
              />
              <span
                aria-hidden="true"
                className="relative h-1.5 w-1.5 rounded-full bg-success-600"
              />
            </span>
            <span className="truncate">
              {stageIndex >= 1
                ? `${moduleName} · Stage ${stageIndex} of ${stageTotal}`
                : moduleName}
            </span>
          </p>
        </div>

        <div className="flex shrink-0 items-center gap-0.5">
          <button
            type="button"
            className="icon-btn"
            aria-label="Start a new conversation"
            title="New conversation"
          >
            <PlusIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>

          <button
            type="button"
            onClick={onOpenHistory}
            className="icon-btn"
            aria-label="Conversation history"
            title="Conversation history"
          >
            <ClockIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>

          <span aria-hidden="true" className="mx-1 h-5 w-px bg-line" />

          <button
            type="button"
            onClick={onClose}
            className="icon-btn"
            aria-label="Close conversation"
          >
            <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>
        </div>
      </header>

      <div
        ref={threadRef}
        className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pt-1 pb-5"
      >
        <div className="[animation:c-pop-in_0.35s_ease-out_both]">
          <h2 className="pt-3 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
            Hi, I’m AIAE.
          </h2>
          <p className="mt-1 text-[14px] leading-6 text-ink-2">
            Ask me what happened so far or what comes next.
          </p>

          <div className="mt-4 overflow-hidden rounded-2xl border border-line bg-surface shadow-sm">
            <div className="flex items-center gap-4 px-4 py-4">
              <span className="relative grid shrink-0 place-items-center">
                <ProgressRing
                  percent={modulePercent}
                  size={60}
                  thickness={5}
                  tone={modulePercent >= 100 ? "success" : "ai"}
                  label={`${moduleName} progress ${modulePercent}%`}
                />
                <span className="absolute text-[15px] leading-none font-semibold text-ink tabular-nums">
                  {modulePercent}
                  <span className="text-[10px] font-medium text-ink-3">%</span>
                </span>
              </span>

              <div className="min-w-0 flex-1">
                <p className="text-[14px] leading-5 font-semibold text-ink">
                  {system.name} is {modulePercent}% complete
                </p>
                <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
                  {stageIndex >= 1
                    ? `${moduleName} · Stage ${stageIndex} of ${stageTotal}`
                    : moduleName}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 border-t border-line bg-ai-25 px-4 py-2.5 text-[13px] leading-5 text-ink-2">
              <ArrowRightIcon
                className="h-3.5 w-3.5 shrink-0 text-ai-600"
                aria-hidden="true"
                {...ICON}
              />
              <span>
                <span className="font-semibold text-ink">Next up:</span> continue
                the conversation
                {openQuestions > 0 && (
                  <>
                    {" · "}
                    <span className="font-semibold text-ai-700">
                      {openQuestions} questions
                    </span>
                  </>
                )}
              </span>
            </div>
          </div>
        </div>

        {scope && (
          <ScopeMessages
            scope={scope}
            onAnswer={(questionId, value) => onAnswerScope?.(questionId, value)}
          />
        )}

        {decision && (
          <Message
            avatar={<BotIcon className="h-5 w-5" />}
            label="AIAE"
            tag={`${decision.affects} · ${decision.topic}`}
          >
            <p className="font-medium text-ink">{decision.text}</p>
            <p className="mt-1.5">{decision.why}</p>

            {decision.status === "answered" ? (
              <div className="mt-3 rounded-ctl border border-success-200 bg-success-50 px-3 py-2.5">
                <p className="flex items-start gap-2 text-ink">
                  <CheckCircleIcon
                    className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                    aria-hidden="true"
                    {...ICON}
                  />
                  <span>
                    <span className="font-semibold">Selected rule:</span>{" "}
                    {decision.answerLabel}
                  </span>
                </p>
                <button
                  type="button"
                  onClick={() => onAnswerDecision?.(decision.id, null)}
                  className="link mt-1.5 ml-6 inline-flex items-center gap-1 text-[13px] leading-5 font-medium"
                >
                  <ArrowUturnLeftIcon
                    className="h-3.5 w-3.5 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Change this decision
                </button>
              </div>
            ) : (
              <ChoiceList
                options={decision.options}
                onPick={(option) => onAnswerDecision?.(decision.id, option.value)}
              />
            )}
          </Message>
        )}

        {messages.length === 0 && !decision && !scope && (
          <div className="mt-6">
            <p className="eyebrow mb-2.5 px-0.5">Try asking</p>

            <ul className="grid list-none grid-cols-2 gap-2.5 p-0">
              {systemChat.suggestions.map((question, index) => {
                const Icon = SUGGESTION_ICONS[index % SUGGESTION_ICONS.length];

                return (
                  <li
                    key={question}
                    className="[animation:c-pop-in_0.35s_ease-out_both]"
                    style={{ animationDelay: `${120 + index * 70}ms` }}
                  >
                    <button
                      type="button"
                      onClick={() => send(question)}
                      className="group flex h-full w-full flex-col items-start gap-3 rounded-2xl border border-line bg-surface p-3.5 text-left shadow-xs transition-[border-color,box-shadow,transform] duration-200 hover:-translate-y-0.5 hover:border-ai-200 hover:shadow-md"
                    >
                      <span className="grid h-8 w-8 place-items-center rounded-xl bg-ai-50 text-ai-700 transition-colors duration-200 group-hover:bg-[var(--solid-ai)] group-hover:text-white">
                        <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
                      </span>
                      <span className="text-[13px] leading-5 font-medium text-ink">
                        {question}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>
        )}

        {messages.map((message) =>
          message.author === "aiae" ? (
            <Message
              key={message.id}
              avatar={<BotIcon className="h-5 w-5" />}
              label="AIAE"
              tag="Intake"
            >
              <p>{message.text}</p>
              {message.files?.length ? (
                <ul className="mt-2 flex list-none flex-wrap gap-2 p-0">
                  {message.files.map((file) => (
                    <li key={file.id}>
                      <button
                        type="button"
                        onClick={() => setDetailsId(file.id)}
                        className="inline-flex max-w-[260px] items-center gap-1.5 rounded-full border border-line bg-surface py-1 pr-2 pl-2.5 text-[12px] leading-4 text-ink-2 transition-colors duration-150 hover:border-line-strong hover:bg-n-50"
                        title={`Source details for ${file.name}`}
                        aria-label={`Source details for ${file.name}`}
                      >
                        <span className="min-w-0 truncate">{file.name}</span>
                        <IntakeStatus source={file} />
                      </button>
                    </li>
                  ))}
                </ul>
              ) : null}
            </Message>
          ) : (
            <Message key={message.id} own>
              {message.text}
            </Message>
          ),
        )}
      </div>

      <div className="relative shrink-0 px-4 pt-2 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="flex items-end gap-1.5 rounded-3xl border border-line-strong bg-surface p-1.5 shadow-md transition-[border-color,box-shadow] duration-200 focus-within:border-ai-500 focus-within:shadow-[0_0_0_4px_color-mix(in_srgb,var(--ai-500)_18%,transparent),var(--sh-md)]">
          <input
            ref={attachRef}
            type="file"
            multiple
            accept={ACCEPT_ATTR}
            className="sr-only"
            onChange={attach}
            aria-label="Attach a file"
          />

          <button
            type="button"
            className="icon-btn shrink-0"
            aria-label="Attach a file"
            title="Attach a file"
            onClick={() => attachRef.current?.click()}
          >
            <PaperClipIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>

          <textarea
            ref={inputRef}
            rows={1}
            className="max-h-[120px] min-h-10 min-w-0 flex-1 resize-none bg-transparent py-2.5 text-[14px] leading-5 text-ink outline-none placeholder:text-ink-3"
            placeholder={
              scope
                ? scope.allAnswered
                  ? "Ask AIAE about this change…"
                  : "Type your answer…"
                : systemChat.composerPlaceholder
            }
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send(draft);
              }
            }}
            aria-label="Ask AIAE about this system"
          />

          <button
            type="button"
            onClick={() => send(draft)}
            disabled={!draft.trim()}
            aria-label="Send"
            title="Send"
            className={`grid h-10 w-10 shrink-0 place-items-center rounded-full text-white shadow-sm transition-[transform,opacity,background-color] duration-150 enabled:hover:bg-primary-hover enabled:active:scale-95 disabled:opacity-35 bg-primary`}
          >
            <ArrowUpIcon
              className="h-5 w-5"
              aria-hidden="true"
              strokeWidth={2.25}
            />
          </button>
        </div>

        <p className="mt-2.5 flex items-start justify-center gap-1.5 text-center text-[12px] leading-4 text-ink-3">
          <ShieldCheckIcon
            className="mt-px h-3.5 w-3.5 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          {systemChat.footnote}
        </p>
      </div>
      {detailsFile &&
        createPortal(
          <SourceIntakeDrawer
            file={detailsFile}
            onChange={updateAttached}
            onClose={() => setDetailsId(null)}
          />,
          document.body,
        )}
    </aside>
  );
}

function ScopeMessages({ scope, onAnswer }) {
  const { def, change, fill } = scope;

  if (!def || !change) return null;

  const summary = fill(def.summary).split(/\n\s*\n/)[0];

  return (
    <>
      <Message avatar={<BotIcon className="h-5 w-5" />} label="AIAE" tag="Change scope">
        <p>{summary}</p>
      </Message>

      {def.questions.map((question, index) => {
        const answer = change.answers?.[question.id];
        const option = question.options.find(
          (candidate) => candidate.value === answer,
        );

        return (
          <div key={question.id}>
            <Message avatar={<BotIcon className="h-5 w-5" />} label="AIAE">
              <p className="font-medium text-ink">
                Question {index + 1} of {def.questions.length}.{" "}
                {fill(question.text)}
              </p>
              <p className="mt-1.5">{question.why}</p>

              {!answer && (
                <ChoiceList
                  options={question.options}
                  onPick={(candidate) => onAnswer(question.id, candidate.value)}
                />
              )}
            </Message>

            {answer && (
              <Message own>{option ? option.label : answer}</Message>
            )}
          </div>
        );
      })}

      {scope.allAnswered && (
        <Message avatar={<BotIcon className="h-5 w-5" />} label="AIAE">
          <p>{fill(def.closing)}</p>
        </Message>
      )}
    </>
  );
}

/** The answers on offer, lettered so they read as a choice rather than a form. */
function ChoiceList({ options, onPick }) {
  return (
    <ul className="mt-3 flex list-none flex-col gap-2 p-0">
      {options.map((option, index) => (
        <li key={option.value}>
          <button
            type="button"
            onClick={() => onPick(option)}
            className="group flex w-full items-start gap-3 rounded-xl border border-line bg-surface px-3 py-2.5 text-left text-[13px] leading-5 text-ink shadow-xs transition-[border-color,box-shadow,transform] duration-150 hover:-translate-y-px hover:border-ai-500 hover:shadow-sm"
          >
            <span
              aria-hidden="true"
              className="grid h-6 w-6 shrink-0 place-items-center rounded-lg bg-n-100 text-[11px] font-semibold text-ink-2 transition-colors duration-150 group-hover:bg-[var(--solid-ai)] group-hover:text-white"
            >
              {String.fromCharCode(65 + index)}
            </span>
            <span className="min-w-0 flex-1 pt-0.5">
              {option.label}
              {option.recommended && (
                <span className="ml-1.5 text-[11px] font-semibold text-ai-700">
                  (recommended)
                </span>
              )}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}

/** AIAE speaks in open text; the person asking speaks in a solid one. */
function Message({ avatar, own = false, label, tag, children }) {
  if (own) {
    return (
      <div className="mt-5 flex justify-end [animation:c-pop-in_0.25s_ease-out_both]">
        <div
          className={`max-w-[85%] rounded-2xl rounded-br-md px-3.5 py-2.5 text-[14px] leading-5 break-words text-white shadow-sm bg-primary`}
        >
          {children}
        </div>
      </div>
    );
  }

  return (
    <div className="mt-5 flex gap-3 [animation:c-pop-in_0.25s_ease-out_both]">
      <span
        aria-hidden="true"
        className="grid h-8 w-8 shrink-0 place-items-center rounded-full border border-ai-200 bg-ai-25 shadow-xs"
      >
        {avatar}
      </span>

      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-7 font-semibold text-ink">
          {label ?? "AIAE"}
          {tag && (
            <span className="tag" data-tone="ai">
              {tag}
            </span>
          )}
        </p>

        <div className="text-[14px] leading-6 text-ink-2">{children}</div>
      </div>
    </div>
  );
}
