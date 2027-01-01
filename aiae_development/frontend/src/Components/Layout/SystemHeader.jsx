import {
  EllipsisHorizontalIcon,
  FolderOpenIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../util/Dropdown";
import ChatLogo from "../../util/ChatLogo.jsx";
import InfoButton from "../../util/InfoButton";

const ICON = { strokeWidth: 1.75 };

export default function SystemHeader({
  title,
  pageTitle,
  pageDescription,
  onHelperTarget,
  onControlsTarget,
  onInfoTarget,
  filesCount,
  onFiles,
  onConversation,
  conversationOpen = false,
  onMore,
  moreItems,
  navigation,
}) {
  const section = navigation.find((item) => item.current);
  const heading = pageTitle ?? section?.steps.find((item) => item.current)?.label ?? title;

  return (
    <header style={{ backgroundColor: "var(--bg-header)" }} className="@container/system-header shrink-0 z-20 border-b border-line bg-surface md:sticky md:top-14">
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1 px-5 py-2 sm:px-8">
        <div className="min-w-0 flex-1 basis-[260px] py-1">
          <div className="flex items-center gap-2">
            <h1 className="min-w-0 type-section-title [overflow-wrap:anywhere]">{heading}</h1>
            <span ref={onInfoTarget} className="inline-flex shrink-0 empty:hidden" />
            {pageDescription && <InfoButton title={heading} what={pageDescription} />}
          </div>
        </div>
        <div ref={onControlsTarget} className="order-3 min-w-0 w-full py-2 empty:hidden @min-[900px]/system-header:order-none @min-[900px]/system-header:w-auto @min-[900px]/system-header:py-0" />
        <div className="ml-auto flex max-w-full flex-wrap items-center justify-end gap-2 py-2">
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
            <span className="hidden @min-[550px]/system-header:inline">Files</span>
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
            className={`btn border-ai-200 bg-ai-50 text-ai-700 hover:bg-ai-100 ${conversationOpen ? "border-ai-500" : ""
              }`}
          >
            <ChatLogo />
            <span className="hidden @min-[550px]/system-header:inline">Conversation</span>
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
      <div ref={onHelperTarget} className="border-t border-line px-5 py-3 empty:hidden sm:px-8" />
    </header>
  );
}
