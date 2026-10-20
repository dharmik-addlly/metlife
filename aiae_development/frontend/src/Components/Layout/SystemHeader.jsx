import { useEffect, useRef } from "react";
import {
  ChatBubbleLeftRightIcon,
  CheckIcon,
  EllipsisHorizontalIcon,
  FolderOpenIcon,
  LockClosedIcon,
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
  tabs = [],
  activeTab,
  stage,
}) {
  const showTabs = tabs.length >= 2;
  const tabList = useRef(null);

  useEffect(() => {
    tabList.current
      ?.querySelector('[aria-current="page"]')
      ?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [activeTab]);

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

      {showTabs && (
        <nav
          aria-label={`${title} views`}
          className="border-t border-line px-5"
        >
          <ul
            ref={tabList}
            className="-mb-px flex items-center gap-1 overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          >
            {tabs.map((tab) => {
              const isActive = tab.id === activeTab;

              return (
                <li key={tab.id} className="shrink-0">
                  <button
                    type="button"
                    onClick={tab.onSelect}
                    disabled={tab.locked}
                    aria-current={isActive ? "page" : undefined}
                    className={`flex h-11 items-center gap-1.5 border-b-2 px-3 text-[13px] leading-5 font-medium whitespace-nowrap transition-colors duration-150 ${
                      isActive
                        ? "border-primary font-semibold text-blue-800"
                        : tab.locked
                          ? "cursor-not-allowed border-transparent text-ink-disabled"
                          : "border-transparent text-n-600 hover:border-line-strong hover:text-ink"
                    }`}
                  >
                    {tab.label}
                    {tab.done && (
                      <CheckIcon
                        className="h-3.5 w-3.5 shrink-0 text-success-600"
                        aria-label="Done"
                        {...ICON}
                      />
                    )}
                    {!tab.done && tab.locked && (
                      <LockClosedIcon
                        className="h-3.5 w-3.5 shrink-0"
                        aria-hidden="true"
                        {...ICON}
                      />
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>
      )}

      {stage && (
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 border-t border-line bg-n-25 px-5 py-2.5">
          <p className="text-[13px] leading-5 font-semibold text-ink">
            {/* A stage outside the numbered lifecycle, such as Monitor, has no
                place in "of 9", so it is simply named. */}
            {stage.index >= 1 && (
              <>
                Stage {stage.index} of {stage.total}
                <span aria-hidden="true" className="mx-1 text-ink-3">
                  ·
                </span>
              </>
            )}
            {stage.name}
          </p>
          {stage.description && (
            <p className="text-[13px] leading-5 text-ink-3">
              {stage.description}
            </p>
          )}
        </div>
      )}
    </header>
  );
}
