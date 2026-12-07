import { useEffect, useRef } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { lifecycleModules } from "../../util/Common";
import {
  ChatBubbleLeftRightIcon,
  CheckIcon,
  EllipsisHorizontalIcon,
  FolderOpenIcon,
  LockClosedIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../util/Dropdown";
import { BUILD_TABS, buildTabFrom } from "../System/Build/buildPresentation";

const ICON = { strokeWidth: 1.75 };

export default function SystemHeader({
  title,
  onHelperTarget,
  onControlsTarget,
  filesCount,
  onFiles,
  onConversation,
  conversationOpen = false,
  onMore,
  moreItems,
  // Optional: pass the same access metadata used by SystemSidebar.
  completedViews = [],
  doneViews = [],
  devMode = false,
  contextReviewTarget,
  contextPackageApproved,
  moduleId: moduleIdProp,
  viewId: viewIdProp,
  systemId: systemIdProp,
}) {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const params = useParams();
  // Fallback to the pathname if the header is mounted outside the route element
  // that declares :moduleId and :viewId.
  const routeParts = pathname.split("/").filter(Boolean);
  const routeSystemId = routeParts[0] === "systems" ? routeParts[1] : undefined;
  const systemId = systemIdProp ?? params.systemId ?? routeSystemId;
  const moduleId = moduleIdProp ?? params.moduleId ?? (routeParts[0] === "systems" ? routeParts[2] : undefined);
  const viewId = viewIdProp ?? params.viewId ?? (routeParts[0] === "systems" ? routeParts[3] : undefined);
  const activeModule = lifecycleModules.find((item) => item.id === moduleId);
  const buildNavigation = moduleId === "build";
  const tabs = buildNavigation ? BUILD_TABS : activeModule?.views.filter((view) => !view.tabParent) ?? [];
  const selectedId = buildNavigation ? buildTabFrom(search) : activeModule?.views.find((view) => view.id === viewId)?.tabParent ?? viewId;
  const activeTab = useRef(null);
  const finishedTabs = [...doneViews, ...completedViews].join(",");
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
    revealActive();
    window.addEventListener("resize", revealActive);
    return () => window.removeEventListener("resize", revealActive);
  }, [moduleId, viewId, selectedId, finishedTabs]);
  const isFinished = (id) => moduleId === "context" && id === "understanding"
    ? contextPackageApproved ?? doneViews.includes("package")
    : doneViews.includes(id) || completedViews.includes(id);

  const viewCanOpen = (view, index) => {
    if (buildNavigation) return true;
    if (devMode) return true;

    if (view.id === selectedId) return true;

    if (isFinished(view.id)) return true;

    if (index === 0) return true;

    const previousView = tabs[index - 1];

    return previousView
      ? isFinished(previousView.id)
      : false;
  };

  return (
    <header className="@container/system-header shrink-0 z-20 border-b border-line bg-surface md:sticky md:top-14">
      <h1 className="sr-only">{title}</h1>
      <div className="flex min-w-0 flex-wrap items-center gap-x-4 px-5 sm:px-8">
        {systemId && tabs.length > 0 && (
          <nav
            aria-label={`${activeModule.label} views`}
            className="order-2 min-w-0 flex-1 basis-full self-stretch @min-[900px]/system-header:order-none @min-[900px]/system-header:basis-auto"
          >
            <div className="flex h-full items-center gap-5 overflow-x-auto overscroll-x-contain whitespace-nowrap"
              role={buildNavigation ? "tablist" : undefined} aria-label={buildNavigation ? "Build views" : undefined}
              onKeyDown={buildNavigation ? (event) => {
                if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
                const buttons = [...event.currentTarget.querySelectorAll('[role="tab"]')];
                const index = buttons.indexOf(document.activeElement);
                const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1 : (index + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length;
                event.preventDefault();
                buttons[next]?.focus();
                buttons[next]?.click();
              } : undefined}>
              {tabs.map((view, index) => {
                const selected = view.id === selectedId;
                const allowed = viewCanOpen(view, index);

                return (
                  <button
                    ref={selected ? activeTab : undefined}
                    key={view.id}
                    type="button"
                    id={buildNavigation ? `build-tab-${view.id}` : undefined}
                    role={buildNavigation ? "tab" : undefined}
                    aria-selected={buildNavigation ? selected : undefined}
                    aria-controls={buildNavigation ? `build-panel-${view.id}` : undefined}
                    tabIndex={buildNavigation ? selected ? 0 : -1 : undefined}
                    aria-current={!buildNavigation && selected ? "page" : undefined}
                    disabled={!allowed}
                    title={!allowed ? `Complete the previous step to unlock ${view.label}` : view.label}
                    onClick={() => {
                      const contextTarget = moduleId === "context" && view.id === "understanding" ? contextReviewTarget ?? "understanding" : null;
                      if (selected && (!contextTarget || viewId === contextTarget)) return;
                      if (buildNavigation) {
                        const query = new URLSearchParams(search);
                        if (view.id === "tasks") query.delete("buildTab");
                        else query.set("buildTab", view.id);
                        navigate({ pathname: `/systems/${systemId}/build/tasks`, search: query.toString() });
                      } else navigate(`/systems/${systemId}/${activeModule.id}/${contextTarget ?? view.id}`);
                    }}
                    className={`shrink-0 border-b-2 border-transparent px-1 py-3 text-[13px] transition-colors duration-150 ${selected
                      ? "border-b-primary font-semibold text-blue-800"
                      : allowed
                        ? "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"
                        : "cursor-not-allowed text-ink-disabled"
                      }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      {!buildNavigation && isFinished(view.id) && <CheckIcon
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
        <div className="ml-auto flex shrink-0 items-center gap-2 py-2">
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
            className={`btn border-ai-200 bg-ai-50 text-ai-700 hover:bg-ai-100 ${conversationOpen ? "border-ai-500" : ""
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
      <div ref={onHelperTarget} className="border-t border-line px-5 py-3 empty:hidden sm:px-8" />
    </header>
  );
}
