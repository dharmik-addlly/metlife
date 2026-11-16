import {
  ChatBubbleLeftRightIcon,
  EllipsisHorizontalIcon,
  FolderOpenIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../util/Dropdown";
import ProgressRing from "../../util/ProgressRing";

const ICON = { strokeWidth: 1.75 };

export default function SystemHeader({
  title,
  filesCount,
  onFiles,
  onConversation,
  conversationOpen = false,
  onMore,
  moreItems,
  status,
}) {
  return (
    <header className="z-20 border-b border-line bg-surface md:sticky md:top-14">
      <div className="flex flex-col gap-3 px-5 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-x-4">
        <h1 className="min-w-0 text-[18px] leading-6 font-semibold tracking-[-0.01em] text-ink sm:flex-1 sm:truncate">
          {title}
        </h1>

        <div className="flex flex-wrap items-center gap-2">
          {status && (
            <span
              title={status.title}
              className="flex items-center gap-2 h-9 rounded-ctl border border-line bg-surface pr-3 pl-2.5 text-[13px] leading-5 font-medium text-ink-2"
            >
              <ProgressRing
                percent={status.percent ?? 0}
                size={20}
                thickness={2.5}
                tone={status.tone}
                label={status.title}
              />
              <span className="whitespace-nowrap">
                <span className="max-sm:hidden">
                  {status.name}
                  <span aria-hidden="true" className="mx-1 text-ink-3">
                    ·
                  </span>
                </span>
                {status.inUse ? "In use" : `${status.percent ?? 0}%`}
              </span>
            </span>
          )}

          <button
            type="button"
            onClick={onFiles}
            className="btn btn--secondary"
            aria-label={`Files · ${filesCount ?? 0}`}
          >
            <FolderOpenIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            <span className="hidden sm:inline">Files</span>
            {filesCount > 0 && (
              <span className="ml-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-n-100 px-1.5 text-xs leading-none font-semibold text-n-700 tabular-nums">
                {filesCount}
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={onConversation}
            aria-label="Conversation"
            aria-pressed={conversationOpen}
            className={`btn border-ai-200 bg-ai-50 text-ai-700 hover:bg-ai-100 ${
              conversationOpen ? "border-ai-500" : ""
            }`}
          >
            <ChatBubbleLeftRightIcon
              className="h-4 w-4 shrink-0 text-ai-600"
              aria-hidden="true"
              {...ICON}
            />
            <span className="hidden sm:inline">Conversation</span>
          </button>

          {moreItems?.length ? (
            <Dropdown
              iconOnly
              align="end"
              width={200}
              items={moreItems}
              className="icon-btn"
              ariaLabel={`More actions for ${title}`}
              icon={() => (
                <EllipsisHorizontalIcon
                  className="h-5 w-5"
                  aria-hidden="true"
                  {...ICON}
                />
              )}
            />
          ) : (
            <button
              type="button"
              onClick={onMore}
              className="icon-btn"
              aria-label={`More actions for ${title}`}
              title="More"
            >
              <EllipsisHorizontalIcon
                className="h-5 w-5"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
