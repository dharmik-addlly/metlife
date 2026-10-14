import { useEffect, useRef, useState } from "react";
import {
  ClockIcon,
  CpuChipIcon,
  InformationCircleIcon,
  PaperAirplaneIcon,
  PaperClipIcon,
  PlusIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import { systemChat, systemFiles } from "../../data/mockData";

const ICON = { strokeWidth: 1.75 };

export default function ConversationPanel({
  system,
  moduleName,
  stageIndex,
  stageTotal,
  modulePercent,
  onClose,
  onOpenHistory,
}) {
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const threadRef = useRef(null);
  const inputRef = useRef(null);

  const send = (text) => {
    const question = text.trim();
    if (!question) return;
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

  const greeting = `${system.name} is ${modulePercent}% complete. Next: Continue the conversation (${systemFiles.questionsTotal - systemFiles.questionsAnswered} questions). Ask me what happened so far or what comes next.`;

  return (
    <aside
      role="dialog"
      aria-modal="true"
      aria-label={`Conversation about ${system.name}`}
      className="fixed inset-y-0 right-0 z-[70] flex w-full max-w-[400px] flex-col border-l border-line bg-surface shadow-xl"
    >
      <header className="flex shrink-0 items-center gap-3 border-b border-line px-4 py-3">
        <span
          aria-hidden="true"
          className="grid h-8 w-8 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-600"
        >
          <CpuChipIcon className="h-4 w-4" {...ICON} />
        </span>

        <div className="min-w-0 flex-1">
          <p className="text-[15px] leading-5 font-semibold text-ink">
            Conversation
          </p>
          <p className="truncate text-[12px] leading-4 text-ink-3">
            {moduleName} · Stage {stageIndex} of {stageTotal}
          </p>
        </div>

        <button
          type="button"
          className="icon-btn -mr-1.5"
          aria-label="Start a new conversation"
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

        <button
          type="button"
          onClick={onClose}
          className="icon-btn -mr-1.5"
          aria-label="Close conversation"
        >
          <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
        </button>
      </header>

      <div
        ref={threadRef}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4"
      >
        <Message
          author="aiae"
          avatar={<CpuChipIcon className="h-4 w-4" {...ICON} />}
        >
          {greeting}
        </Message>

        {messages.length === 0 && (
          <ul className="mt-4 flex list-none flex-col gap-2 p-0">
            {systemChat.suggestions.map((question) => (
              <li key={question}>
                <button
                  type="button"
                  onClick={() => send(question)}
                  className="w-full rounded-ctl border border-line bg-surface px-3 py-2 text-left text-[13px] leading-5 text-ink-2 transition-colors duration-150 hover:border-blue-300 hover:bg-blue-25 hover:text-ink"
                >
                  {question}
                </button>
              </li>
            ))}
          </ul>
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

      <div className="shrink-0 border-t border-line px-4 py-3">
        <div className="flex items-center gap-2 rounded-ctl border border-line bg-surface px-2.5 py-1.5 focus-within:border-blue-500">
          <button
            type="button"
            className="icon-btn h-7 w-7"
            aria-label="Attach a file"
          >
            <PaperClipIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>

          <input
            ref={inputRef}
            className="min-w-0 flex-1 bg-transparent text-[13px] leading-5 text-ink outline-none placeholder:text-ink-3"
            placeholder={systemChat.composerPlaceholder}
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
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
            className="btn btn--primary h-7 w-7 shrink-0 justify-center px-0"
          >
            <PaperAirplaneIcon
              className="h-4 w-4"
              aria-hidden="true"
              {...ICON}
            />
          </button>
        </div>

        <p className="mt-2 flex items-start gap-1.5 text-[12px] leading-4 text-ink-3">
          <InformationCircleIcon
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

function Message({ avatar, own = false, children }) {
  return (
    <div className={own ? "mt-4 flex justify-end" : "mt-4 flex gap-2.5"}>
      {!own && (
        <span
          aria-hidden="true"
          className="grid h-7 w-7 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-600"
        >
          {avatar}
        </span>
      )}

      <div className={own ? "max-w-[85%]" : "min-w-0 flex-1"}>
        {!own && (
          <p className="text-[13px] leading-5 font-semibold text-ink">AIAE</p>
        )}

        <div
          className={
            own
              ? "rounded-ctl bg-blue-50 px-3 py-2 text-[13px] leading-5 text-ink"
              : "text-[13px] leading-5 text-ink-2"
          }
        >
          {children}
        </div>
      </div>
    </div>
  );
}
