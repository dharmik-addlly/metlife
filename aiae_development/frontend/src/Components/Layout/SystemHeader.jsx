import { useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import {
  CheckIcon,
  EllipsisHorizontalIcon,
  FolderOpenIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../util/Dropdown";
import ChatLogo from "../../util/ChatLogo";
import InfoButton from "../../util/InfoButton";

const ICON = { strokeWidth: 1.75 };

export default function SystemHeader({
  title,
  pageTitle,
  pageDescription,
  onHelperTarget,
  onControlsTarget,
  filesCount,
  onFiles,
  onConversation,
  conversationOpen = false,
  onMore,
  moreItems,
  navigation,
  systemId,
}) {
  const navigate = useNavigate();
  const section = navigation.find((item) => item.current);
  const tabs = section?.steps ?? [];
  const selectedId = tabs.find((item) => item.current)?.href;
  const activeTab = useRef(null);
  useEffect(() => {
    const revealActive = () => {
      const tab = activeTab.current;
      const container = tab?.parentElement;
      if (!container) return;
      const bounds = container.getBoundingClientRect();
      const selected = tab.getBoundingClientRect();
      if (selected.left < bounds.left) container.scrollLeft += selected.left - bounds.left;
      else if (selected.right > bounds.right) container.scrollLeft += selected.right - bounds.right;
    };
    const container = activeTab.current?.parentElement;
    if (!container) return;
    revealActive();
    const observer = new ResizeObserver(revealActive);
    observer.observe(container);
    return () => observer.disconnect();
  }, [selectedId]);

  return (
    <header style={{ backgroundColor: "var(--bg-header)" }} className="@container/system-header shrink-0 z-20 border-b border-line bg-surface md:sticky md:top-14">
      <h1 className="sr-only">{title}</h1>
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 px-5 sm:px-8">
        {pageTitle && tabs.length === 0 && <div className="flex min-w-0 flex-1 items-center gap-2 py-3">
          <p className="min-w-0 truncate text-sm font-semibold text-ink" title={pageTitle}>{pageTitle}</p>
          {pageDescription && <InfoButton title="Project settings" what={pageDescription} />}
        </div>}
        {systemId && tabs.length > 0 && (
          <nav
            aria-label={`${section.label} views`}
            className="order-2 min-w-0 flex-1 basis-full self-stretch @min-[900px]/system-header:order-none @min-[900px]/system-header:basis-auto"
          >
            <div className="flex h-full items-center gap-5 overflow-x-auto overscroll-x-contain whitespace-nowrap">
              {tabs.map((view) => {
                const selected = view.current;
                const allowed = view.open;
                return (
                  <button
                    ref={selected ? activeTab : undefined}
                    key={view.label}
                    type="button"
                    aria-current={selected ? "page" : undefined}
                    disabled={!allowed}
                    title={!allowed ? `Complete the preceding step to unlock ${view.label}` : view.label}
                    onClick={() => { if (!selected) navigate(`/systems/${systemId}/${view.href}`); }}
                    className={`shrink-0 border-b-2 border-transparent px-1 py-3 text-[13px] transition-colors duration-150 ${selected
                      ? "border-b-primary font-semibold text-blue-800"
                      : allowed
                        ? "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"
                        : "cursor-not-allowed text-ink-disabled"
                      }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      {view.done && <CheckIcon
                        className="h-3.5 w-3.5 shrink-0 text-success-600"
                        aria-label="Done"
                        {...ICON}
                      />}
                      {view.label}
                      {!allowed && <LockClosedIcon className="h-3.5 w-3.5" aria-hidden="true" {...ICON} />}
                    </span>
                  </button>
                );
              })}
            </div>
          </nav>
        )}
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
