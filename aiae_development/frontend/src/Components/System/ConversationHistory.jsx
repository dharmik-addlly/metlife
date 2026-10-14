import {
  ChatBubbleOvalLeftEllipsisIcon,
  PlusIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";

const ICON = { strokeWidth: 1.75 };

export default function ConversationHistory({
  system,
  conversations,
  onClose,
  onStartNew,
}) {
  return (
    <Drawer
      width={520}
      title="Conversation history"
      description={system.name}
      onClose={onClose}
      footer={
        <button type="button" className="btn btn--secondary" onClick={onClose}>
          Close
        </button>
      }
    >
      {conversations.length === 0 ? (
        <div className="flex flex-col items-center py-10 text-center">
          <span
            aria-hidden="true"
            className="grid h-10 w-10 place-items-center rounded-full border border-line text-n-500"
          >
            <ChatBubbleOvalLeftEllipsisIcon className="h-5 w-5" {...ICON} />
          </span>

          <p className="mt-4 text-[15px] leading-6 font-semibold text-ink">
            No conversations yet
          </p>
          <p className="mt-1 max-w-[300px] text-[13px] leading-5 text-ink-3">
            Ask AIAE a question from any lifecycle stage. Your conversations
            will appear here.
          </p>

          <button
            type="button"
            onClick={onStartNew}
            className="btn btn--secondary mt-5"
          >
            <PlusIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            New conversation
          </button>
        </div>
      ) : (
        <ul className="flex list-none flex-col gap-2 p-0">
          {conversations.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="w-full rounded-ctl border border-line px-3 py-2.5 text-left transition-colors duration-150 hover:border-line-strong hover:bg-n-25"
              >
                <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
                  {item.title}
                </span>
                <span className="block text-[12px] leading-4 text-ink-3">
                  {item.stage} · {item.at}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Drawer>
  );
}
