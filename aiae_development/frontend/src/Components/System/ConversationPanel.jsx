import { useEffect, useRef, useState } from "react";
import {
  ArrowRightIcon,
  ArrowUpIcon,
  ArrowUturnLeftIcon,
  CheckCircleIcon,
  ClockIcon,
  PaperClipIcon,
  PlusIcon,
  ShieldCheckIcon,
  SparklesIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import BotIcon from "../../util/BotIcon";
import { systemChat, systemFiles } from "../../data/mockData";

const ICON = { strokeWidth: 1.75 };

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
  onClose,
  onOpenHistory,
}) {
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState(ask);
  const threadRef = useRef(null);
  const inputRef = useRef(null);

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

  return (
    <aside
      role="dialog"
      aria-modal="true"
      aria-label={`Conversation about ${system.name}`}
      className="fixed inset-y-0 right-0 z-[70] flex w-full max-w-[420px] flex-col border-l border-line bg-surface shadow-xl"
    >
      <header className="flex shrink-0 items-center gap-3 border-b border-line px-4 py-3">
        <span
          aria-hidden="true"
          className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[var(--solid-ai)] text-white shadow-xs"
        >
          <BotIcon className="h-5 w-5" />
        </span>

        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-5 font-semibold text-ink">
            Conversation
          </p>
          <p className="mt-0.5 flex items-center gap-1.5 text-[12px] leading-4 text-ink-3">
            <span
              aria-hidden="true"
              className="h-1.5 w-1.5 shrink-0 rounded-full bg-success-600"
            />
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
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain bg-n-50 px-4 pt-2 pb-5"
      >
        <Message author="aiae" avatar={<BotIcon className="h-4 w-4" />}>
          <p className="text-ink">
            <span className="font-semibold">{system.name}</span> is{" "}
            <span className="font-semibold">{modulePercent}%</span> complete.
          </p>

          <div className="mt-2.5 rounded-ctl bg-n-50 px-3 py-2.5">
            <div className="flex items-center justify-between gap-2 text-[12px] leading-4">
              <span className="font-medium text-ink-2">
                {stageIndex >= 1
                ? `${moduleName} · Stage ${stageIndex} of ${stageTotal}`
                : moduleName}
              </span>
              <span className="font-semibold text-ink-2 tabular-nums">
                {modulePercent}%
              </span>
            </div>
            <div
              role="progressbar"
              aria-label={`${moduleName} progress`}
              aria-valuenow={modulePercent}
              aria-valuemin={0}
              aria-valuemax={100}
              className="mt-2 h-1 overflow-hidden rounded-full bg-n-200"
            >
              <div
                className={`h-full rounded-full transition-[width] duration-300 ${
                  modulePercent >= 100 ? "bg-success-600" : "bg-primary"
                }`}
                style={{ width: `${modulePercent}%` }}
              />
            </div>
          </div>

          <p className="mt-2.5">
            Next up: continue the conversation
            {openQuestions > 0 && ` (${openQuestions} questions)`}. Ask me what
            happened so far or what comes next.
          </p>
        </Message>

        {scope && (
          <ScopeMessages
            scope={scope}
            onAnswer={(questionId, value) => onAnswerScope?.(questionId, value)}
          />
        )}

        {decision && (
          <Message
            avatar={<BotIcon className="h-4 w-4" />}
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
              <ul className="mt-3 flex list-none flex-col gap-2 p-0">
                {decision.options.map((option) => (
                  <li key={option.value}>
                    <button
                      type="button"
                      onClick={() => onAnswerDecision?.(decision.id, option.value)}
                      className="group flex w-full items-start gap-2.5 rounded-ctl border border-line bg-surface px-3 py-2.5 text-left text-[13px] leading-5 text-ink transition-colors duration-150 hover:border-blue-300 hover:bg-blue-25"
                    >
                      <span
                        aria-hidden="true"
                        className="mt-0.5 h-4 w-4 shrink-0 rounded-full border border-n-300 transition-colors duration-150 group-hover:border-primary"
                      />
                      <span className="min-w-0 flex-1">{option.label}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Message>
        )}

        {messages.length === 0 && !decision && !scope && (
          <div className="mt-6">
            <p className="eyebrow mb-2 px-0.5">Try asking</p>

            <ul className="flex list-none flex-col gap-2 p-0">
              {systemChat.suggestions.map((question) => (
                <li key={question}>
                  <button
                    type="button"
                    onClick={() => send(question)}
                    className="group flex w-full items-center gap-2.5 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-left text-[13px] leading-5 text-ink-2 shadow-xs transition-[border-color,background-color,color] duration-150 hover:border-blue-300 hover:bg-blue-25 hover:text-ink max-md:py-3"
                  >
                    <SparklesIcon
                      className="h-4 w-4 shrink-0 text-ai-600"
                      aria-hidden="true"
                      {...ICON}
                    />
                    <span className="min-w-0 flex-1">{question}</span>
                    <ArrowRightIcon
                      className="h-4 w-4 shrink-0 text-n-400 transition-[color,transform] duration-150 group-hover:translate-x-0.5 group-hover:text-primary"
                      aria-hidden="true"
                      {...ICON}
                    />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}

        {messages.map((message) => (
          <Message
            key={message.id}
            author={message.author}
            own={message.author === "you"}
          >
            {message.text}
          </Message>
        ))}
      </div>

      <div className="shrink-0 border-t border-line bg-surface px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
        <div className="flex items-end gap-1.5 rounded-2xl border border-line-strong bg-surface p-1.5 transition-[border-color,box-shadow] duration-150 focus-within:border-blue-500 focus-within:ring-[3px] focus-within:ring-blue-100">
          <button
            type="button"
            className="icon-btn shrink-0"
            aria-label="Attach a file"
            title="Attach a file"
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
            className="btn btn--primary h-10 w-10 shrink-0 justify-center rounded-full px-0"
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
    </aside>
  );
}

function ScopeMessages({ scope, onAnswer }) {
  const { def, change, fill } = scope;

  if (!def || !change) return null;

  const summary = fill(def.summary).split(/\n\s*\n/)[0];

  return (
    <>
      <Message avatar={<BotIcon className="h-4 w-4" />} label="AIAE" tag="Change scope">
        <p>{summary}</p>
      </Message>

      {def.questions.map((question, index) => {
        const answer = change.answers?.[question.id];
        const option = question.options.find(
          (candidate) => candidate.value === answer,
        );

        return (
          <div key={question.id}>
            <Message avatar={<BotIcon className="h-4 w-4" />} label="AIAE">
              <p className="font-medium text-ink">
                Question {index + 1} of {def.questions.length}.{" "}
                {fill(question.text)}
              </p>
              <p className="mt-1.5">{question.why}</p>

              {!answer && (
                <ul className="mt-3 flex list-none flex-col gap-2 p-0">
                  {question.options.map((candidate) => (
                    <li key={candidate.value}>
                      <button
                        type="button"
                        onClick={() => onAnswer(question.id, candidate.value)}
                        className="group flex w-full items-start gap-2.5 rounded-ctl border border-line bg-surface px-3 py-2.5 text-left text-[13px] leading-5 text-ink transition-colors duration-150 hover:border-blue-300 hover:bg-blue-25"
                      >
                        <span
                          aria-hidden="true"
                          className="mt-0.5 h-4 w-4 shrink-0 rounded-full border border-n-300 transition-colors duration-150 group-hover:border-primary"
                        />
                        <span className="min-w-0 flex-1">
                          {candidate.label}
                          {candidate.recommended && (
                            <span className="ml-1.5 text-[11px] font-semibold text-ai-700">
                              (recommended)
                            </span>
                          )}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </Message>

            {answer && (
              <Message own>{option ? option.label : answer}</Message>
            )}
          </div>
        );
      })}

      {scope.allAnswered && (
        <Message avatar={<BotIcon className="h-4 w-4" />} label="AIAE">
          <p>{fill(def.closing)}</p>
        </Message>
      )}
    </>
  );
}

function Message({ avatar, own = false, label, tag, children }) {
  if (own) {
    return (
      <div className="mt-4 flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-primary px-3.5 py-2.5 text-[14px] leading-5 break-words text-on-solid shadow-xs">
          {children}
        </div>
      </div>
    );
  }

  return (
    <div className="mt-4 flex gap-2.5">
      <span
        aria-hidden="true"
        className="mt-0.5 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[var(--solid-ai)] text-white"
      >
        {avatar}
      </span>

      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] leading-5 font-semibold text-ink">
          {label ?? "AIAE"}
          {tag && (
            <span className="tag" data-tone="ai">
              {tag}
            </span>
          )}
        </p>

        <div className="mt-1 rounded-2xl rounded-tl-md border border-line bg-surface px-3.5 py-3 text-[14px] leading-6 text-ink-2 shadow-xs">
          {children}
        </div>
      </div>
    </div>
  );
}
