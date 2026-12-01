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
  // Optional: pass the same access metadata used by SystemSidebar.
  completedViews = [],
  doneViews = [],
  devMode = false,
  moduleId: moduleIdProp,
  viewId: viewIdProp,
  systemId: systemIdProp,
}) {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const params = useParams();
  // Fallback to the pathname if the header is mounted outside the route element
  // that declares :moduleId and :viewId.
  const routeParts = pathname.split("/").filter(Boolean);
  const routeSystemId = routeParts[0] === "systems" ? routeParts[1] : undefined;
  const systemId = systemIdProp ?? params.systemId ?? routeSystemId;
  const moduleId = moduleIdProp ?? params.moduleId ?? (routeParts[0] === "systems" ? routeParts[2] : undefined);
  const viewId = viewIdProp ?? params.viewId ?? (routeParts[0] === "systems" ? routeParts[3] : undefined);
  const activeModule = lifecycleModules.find((item) => item.id === moduleId);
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
  }, [moduleId, viewId, finishedTabs]);
  const isFinished = (id) => doneViews.includes(id) || completedViews.includes(id);

  // Keep the same sequential view-unlocking rule as SystemSidebar.ModuleViews.


  const viewCanOpen = (view, index) => {
    if (devMode) return true;

    if (view.id === viewId) return true;

    if (isFinished(view.id)) return true;

    if (index === 0) return true;

    const previousView = activeModule?.views?.[index - 1];

    return previousView
      ? isFinished(previousView.id)
      : false;
  };

  return (
    <header className="z-20 border-b border-line bg-surface md:sticky md:top-14">
      <div className="flex flex-col gap-3 px-5 py-3 sm:flex-row sm:items-center sm:justify-between sm:gap-x-4">
        {systemId && activeModule?.views?.length > 0 ? (
          <nav
            aria-label={`${activeModule.label} views`}
            className="min-w-0 flex-1"
          >
            <div className="flex items-center gap-1 overflow-x-auto overscroll-x-contain whitespace-nowrap">
              {activeModule.views.map((view, index) => {
                const selected = view.id === viewId;
                const allowed = viewCanOpen(view, index);

                return (
                  <button
                    ref={selected ? activeTab : undefined}
                    key={view.id}
                    type="button"
                    aria-current={selected ? "page" : undefined}
                    disabled={!allowed}
                    title={!allowed ? `Complete the previous step to unlock ${view.label}` : view.label}
                    onClick={() => navigate(`/systems/${systemId}/${activeModule.id}/${view.id}`)}
                    className={`shrink-0 rounded-ctl px-3 py-2 text-[13px] transition-colors duration-150 ${selected
                      ? "bg-blue-25 font-semibold text-blue-800"
                      : allowed
                        ? "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"
                        : "cursor-not-allowed text-ink-disabled"
                      }`}
                  >
                    <span className="inline-flex items-center gap-1.5">
                      {isFinished(view.id) && <CheckIcon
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
        ) : (
          <h1 className="min-w-0 text-[18px] leading-6 font-semibold tracking-[-0.01em] text-ink sm:flex-1 sm:truncate">
            {title}
          </h1>
        )}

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

    </header>
  );
}
