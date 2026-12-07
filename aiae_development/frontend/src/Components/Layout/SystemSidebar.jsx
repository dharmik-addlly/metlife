import { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  ArrowLeftIcon,
  ArrowPathRoundedSquareIcon,
  BeakerIcon,
  CheckIcon,
  ChevronRightIcon,
  CircleStackIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  DocumentMagnifyingGlassIcon,
  LockClosedIcon,
  MapIcon,
  RocketLaunchIcon,
  SwatchIcon,
  UserGroupIcon,
  ViewColumnsIcon,
  WrenchScrewdriverIcon,
} from "@heroicons/react/24/outline";
import ProgressRing from "../../util/ProgressRing";
import { countedLifecycleModules, lifecycleModules } from "../../util/Common";

const ICON = { strokeWidth: 1.75 };

import { AZURE_BOARDS_ENABLED } from "../../config/features";

const AZURE_VIEWS = [{ id: "boards", label: "Boards", icon: ViewColumnsIcon }];

const MODULE_ICONS = {
  context: DocumentMagnifyingGlassIcon,
  requirements: ClipboardDocumentCheckIcon,
  data: CircleStackIcon,
  design: SwatchIcon,
  cases: BeakerIcon,
  "interactive-prototype": ViewColumnsIcon,
  "synthetic-data": CircleStackIcon,
  plan: MapIcon,
  build: WrenchScrewdriverIcon,
  test: BeakerIcon,
  handover: RocketLaunchIcon,
  metlife: UserGroupIcon,
  corrections: ArrowPathRoundedSquareIcon,
};

const moduleReason = (module, openModuleIds = {}) => {
  const stillToDo = countedLifecycleModules
    .filter((item) => item.id !== module.id && openModuleIds[item.id] === undefined)
    .map((item) => item.label.toLowerCase());

  if (!stillToDo.length) return "Unlocks when the module before it is approved.";

  return `Unlocks when ${stillToDo.join(" and ")} ${stillToDo.length > 1 ? "are" : "is"} approved.`;
};

export default function SystemSidebar({
  system,
  moduleId,
  viewId,
  completedViews = [],
  doneViewsByModule = {},
  moduleProgress = {},
  workingModuleId = null,
  openModuleIds = {},
  hiddenModuleIds = [],
  unlockedModuleIds = [],
  overallPercent = 0,
  buildAwaitingApproval = false,
  contextReviewTarget,
  contextPackageApproved,
  inUse = false,
  collapsed = false,
  devMode = false,
  azureViewId = null,
}) {
  const counted = countedLifecycleModules.length;
  const visibleModules = lifecycleModules.filter(
    (item) => !hiddenModuleIds.includes(item.id),
  );

  const [expansion, setExpansion] = useState({});
  const isModuleExpanded = (id) => expansion[id] ?? id === moduleId;
  const toggleModuleExpanded = (id) => {
    setExpansion((previous) => ({ ...previous, [id]: !(previous[id] ?? id === moduleId) }));
  };

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden bg-sidebar">
      {collapsed ? (
        <NavLink
          to="/systems"
          title="All projects"
          className="mx-auto grid h-10 w-10 shrink-0 place-items-center rounded-ctl text-n-600 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
        >
          <ArrowLeftIcon
            className="h-[18px] w-[18px]"
            aria-hidden="true"
            {...ICON}
          />
          <span className="sr-only">All projects</span>
        </NavLink>
      ) : (
        <NavLink
          to="/systems"
          className="flex shrink-0 items-center gap-2 rounded-ctl px-2.5 py-2 max-lg:py-2.5 text-[13px] font-medium text-n-700 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
        >
          <ArrowLeftIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          <span className="truncate">All projects</span>
        </NavLink>
      )}

      <NavLink
        to={`/systems/${system.id}`}
        title={`${system.name} · ${inUse ? "in use" : `${overallPercent}% overall progress`
          }`}
        className={
          collapsed
            ? "mx-auto mt-1 grid h-9 w-9 shrink-0 place-items-center rounded-ctl transition-colors duration-150 hover:bg-n-100"
            : "mt-1.5 shrink-0 rounded-card border border-line bg-surface px-3 py-2.5 transition-colors duration-150 hover:border-line-strong hover:bg-n-25"
        }
      >
        {collapsed ? (
          <ProgressRing
            percent={inUse ? 100 : overallPercent}
            size={26}
            thickness={2.5}
            tone={inUse ? "success" : "blue"}
            showValue
          />
        ) : (
          <>
            <span className="block truncate text-[13px] leading-5 font-semibold text-ink">
              {system.name}
            </span>
            <span className="mt-1 flex items-baseline justify-between gap-2">
              <span className="truncate text-xs leading-4 text-ink-3">
                {inUse ? "In use" : "Overall progress"}
              </span>
              {!inUse && (
                <span className="shrink-0 text-xs leading-4 font-semibold text-ink-2 tabular-nums">
                  {overallPercent}%
                </span>
              )}
            </span>

            {!inUse && (
              <span
                role="progressbar"
                aria-label="Overall progress"
                aria-valuenow={overallPercent}
                aria-valuemin={0}
                aria-valuemax={100}
                className="mt-1.5 block h-1 overflow-hidden rounded-full bg-n-200"
              >
                <span
                  className="block h-full rounded-full bg-primary transition-[width] duration-300"
                  style={{ width: `${overallPercent}%` }}
                />
              </span>
            )}
          </>
        )}
      </NavLink>

      <nav
        aria-label="Lifecycle"
        className={`flex min-h-0 flex-1 flex-col overflow-hidden ${collapsed ? "mt-2 items-stretch gap-1" : "mt-5"
          }`}
      >
        {!collapsed && <h2 className="eyebrow mb-1.5 px-2.5 sticky top-0 bg-sidebar z-10 py-1.5">Lifecycle</h2>}

        <div className={collapsed ? "flex min-h-0 w-full flex-1 flex-col items-center overflow-x-hidden overflow-y-auto overscroll-contain px-2" : "min-h-0 flex-1 overflow-y-auto overscroll-contain pr-1"}>
          <ol className={collapsed ? "m-0 flex w-full list-none flex-col items-center p-0" : "m-0 flex list-none flex-col gap-0.5 p-0"}>
          {visibleModules.map((item, index) => {
            const Icon = MODULE_ICONS[item.id];
            const hasMultipleViews = item.views.filter((view) => !view.tabParent).length > 1;
            const to = `/systems/${system.id}/${item.id}/${item.views[0]?.id ?? ""}`;
            const isCurrent = Boolean(moduleId) && item.id === moduleId;
            const isCounted = index < counted;
            const navigable = isCurrent || openModuleIds[item.id] !== undefined;
            const locked = !navigable;
            const percent = isCounted ? (moduleProgress[item.id] ?? 0) : 100;
            const isDone = isCounted && percent >= 100 && !(item.id === "build" && buildAwaitingApproval);
            const working = workingModuleId === item.id && !isDone;
            const ringPercent = isCounted ? percent : 0;
            const state = locked
              ? "locked"
              : isDone
                ? "done"
                : isCurrent || working || ringPercent > 0
                  ? "progress"
                  : "idle";

            const reason = moduleReason(item, openModuleIds);
            const title = locked
              ? `${item.label}: ${reason}`
              : working ? `${item.label} · Working`
              : isCounted
                ? `${item.label} · ${percent}%`
                : `${item.label} · ${item.note ?? "in use"}`;

            return (
              <li key={item.id} className={collapsed ? "contents" : undefined}>
                {collapsed ? (
                  <RailItem
                    Icon={Icon}
                    label={item.label}
                    title={title}
                    to={navigable ? to : null}
                    active={isCurrent}
                    state={state}
                    percent={ringPercent}
                    first={index === 0}
                    last={index === visibleModules.length - 1}
                  />
                ) : navigable && !hasMultipleViews ? (
                  <NavLink to={to} aria-current={isCurrent ? "step" : undefined}
                    title={title} className={rowClass(isCurrent, false, false, isDone)}>
                    <ModuleIcon Icon={Icon} state={state} percent={ringPercent} active={isCurrent} />
                    <span className="min-w-0 flex-1 text-left">{item.label}</span>
                    <ModuleMeta counted={isCounted} percent={percent} done={isDone} working={working} note={item.note} />
                  </NavLink>
                ) : navigable ? (
                  <>
                    <button
                      type="button"
                      onClick={() => toggleModuleExpanded(item.id)}
                      className={rowClass(isCurrent, collapsed, false, isDone)}
                      title={title}
                      style={{ textAlign: "left", width: "100%" }}
                    >
                      <ModuleIcon
                        Icon={Icon}
                        state={state}
                        percent={ringPercent}
                        active={isCurrent}
                      />
                      <span className="min-w-0 flex-1 text-left">
                        {item.label}
                      </span>
                      <ModuleMeta
                        locked={false}
                        counted={isCounted}
                        percent={percent}
                        done={isDone}
                        working={working}
                        note={item.note}
                      />
                      <ChevronRightIcon
                        className={`h-4 w-4 shrink-0 text-ink-3 transition-transform duration-150 ${isModuleExpanded(item.id) ? "rotate-90" : ""}`}
                        aria-hidden="true"
                        {...ICON}
                      />
                    </button>
                  </>
                ) : (
                  <button
                    type="button"
                    onClick={() => { }}
                    aria-disabled="true"
                    title={title}
                    className={rowClass(false, false, locked)}
                  >
                    <ModuleIcon Icon={Icon} state={state} />
                    <span className="min-w-0 flex-1 text-left">
                      {item.label}
                    </span>
                    <ModuleMeta
                      locked={locked}
                      counted={isCounted}
                      percent={percent}
                      note={item.note}
                    />
                  </button>
                )}

                {hasMultipleViews && isModuleExpanded(item.id) && !collapsed && (
                  <ModuleViews
                    system={system}
                    module={item}
                    viewId={viewId}
                    completedViews={completedViews}
                    doneViews={doneViewsByModule[item.id] ?? []}
                    contextReviewTarget={contextReviewTarget}
                    contextPackageApproved={contextPackageApproved}
                    devMode={devMode}
                    allViewsOpen={unlockedModuleIds.includes(item.id)}
                  />
                )}
              </li>
            );
          })}
        </ol>
        </div>
      </nav>

      {/* Azure Boards is switched off for now (see config/features.js). */}
      {AZURE_BOARDS_ENABLED && (
        <nav
          aria-label="Azure Boards"
          className={`flex shrink-0 flex-col ${collapsed
              ? "mt-2 items-center gap-1 border-t border-line pt-1.5 bg-sidebar"
              : "mt-1.5 border-t border-line pt-2.5 pb-3 bg-sidebar"
            }`}
        >
          {!collapsed && <h2 className="eyebrow mb-1.5 px-2.5 sticky top-0 bg-sidebar z-10 py-1.5">Azure Boards</h2>}
          <ul
            className={
              collapsed
                ? "flex list-none flex-col items-center gap-1 p-0"
                : "m-0 flex list-none flex-col gap-0.5 p-0"
            }
          >
            {AZURE_VIEWS.map((view) => {
              const Icon = view.icon;
              const isCurrent = azureViewId === view.id;
              return (
                <li key={view.id} className={collapsed ? "contents" : undefined}>
                  <NavLink
                    to={`/systems/${system.id}/azure/${view.id}`}
                    title={view.label}
                    aria-current={isCurrent ? "page" : undefined}
                    className={
                      collapsed
                        ? "relative mx-auto grid h-10 w-full place-items-center rounded-ctl transition-colors duration-150 hover:bg-n-100"
                        : rowClass(isCurrent, false, false)
                    }
                  >
                    <ModuleIcon
                      Icon={Icon}
                      state={isCurrent ? "progress" : "idle"}
                      active={isCurrent}
                      size={32}
                    />
                    {collapsed ? (
                      <span className="sr-only">{view.label}</span>
                    ) : (
                      <span className="min-w-0 flex-1 truncate text-left">
                        {view.label}
                      </span>
                    )}
                  </NavLink>
                </li>
              );
            })}
          </ul>
        </nav>
      )}
      <div
        className="shrink-0 border-t border-line bg-sidebar pt-2 pb-2"
      >
        <NavLink
          to={`/systems/${system.id}/settings`}
          title="Settings for this system"
          className={({ isActive }) =>
            collapsed
              ? "mx-auto grid h-9 w-9 place-items-center rounded-ctl transition-colors duration-150 hover:bg-n-100"
              : `flex items-center gap-2.5 rounded-ctl px-2.5 py-2 max-lg:py-2.5 text-sm transition-colors duration-150 ${isActive
                ? "bg-blue-25 font-semibold text-blue-800"
                : "font-medium text-n-700 hover:bg-n-100 hover:text-ink"
              }`
          }
        >
          <Cog6ToothIcon
            className={
              collapsed ? "h-[18px] w-[18px]" : "h-[18px] w-[18px] shrink-0"
            }
            aria-hidden="true"
            {...ICON}
          />
          {!collapsed && <span className="truncate">Settings</span>}
          {collapsed && <span className="sr-only">Settings</span>}
        </NavLink>
      </div>

    </div>
  );
}

const rowClass = (isCurrent, collapsed, locked, done = false) => {
  const base = "flex w-full items-center transition-colors duration-150";

  if (collapsed) {
    const ring = isCurrent
      ? "bg-blue-25 text-blue-800"
      : locked
        ? "text-n-400"
        : "text-n-600 hover:bg-n-100 hover:text-ink";
    return `${base} mx-auto h-9 w-9 justify-center rounded-ctl ${ring}`;
  }

  const tone = isCurrent
    ? done
      ? "bg-success-50 font-semibold text-success-700"
      : "bg-blue-25 font-semibold text-blue-800"
    : locked
      ? "cursor-not-allowed text-n-500"
      : "font-medium text-n-700 hover:bg-n-100 hover:text-ink";

  // Every row reserves the same final column, including rows without a chevron.
  return `grid w-full grid-cols-[30px_minmax(0,1fr)_auto_16px] items-center gap-x-2 rounded-ctl py-1.5 pr-2 pl-2 text-sm transition-colors duration-150 ${tone}`;
};

function ModuleMeta({ locked, counted, percent, done = false, working = false, note = "In use" }) {
  if (locked) {
    return (
      <LockClosedIcon
        className="h-4 w-4 shrink-0 text-n-400"
        aria-hidden="true"
        {...ICON}
      />
    );
  }

  if (done) {
    return (
      <span className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-success-700">
        <CheckIcon
          className="h-3.5 w-3.5"
          aria-hidden="true"
          strokeWidth={2.5}
        />
        Done
      </span>
    );
  }

  if (working) return <span className="shrink-0 text-xs font-semibold text-ai-700">Working</span>;

  return counted ? (
    <span
      className={`shrink-0 text-xs font-semibold tabular-nums ${percent > 0 ? "text-blue-700" : "text-ink-3"
        }`}
    >
      {percent}%
    </span>
  ) : (
    <span className="shrink-0 text-xs font-medium text-ink-3">{note}</span>
  );
}

/** The module's own views, indented under it in the rail. */
function ModuleViews({
  system,
  module,
  viewId,
  completedViews,
  doneViews = [],
  devMode = false,
  allViewsOpen = false,
  contextReviewTarget,
  contextPackageApproved,
}) {
  const tabs = module.views.filter((view) => !view.tabParent);
  if (!tabs.length) return null;

  const selectedId = module.views.find((view) => view.id === viewId)?.tabParent ?? viewId;
  const currentIndex = tabs.findIndex((view) => view.id === selectedId);
  const isFinished = (candidateId) => completedViews.includes(candidateId) || doneViews.includes(candidateId);
  const followsAFinishedStep = (index) =>
    index > 0 && isFinished(tabs[index - 1].id);
  return (
    <ul className="mt-0.5 mb-1 ml-[26px] flex list-none flex-col gap-0.5 border-l border-line p-0 pl-2.5">
      {tabs.map((view, index) => {
        // A tick means the work was completed — never that the reader has been
        // past it — so it comes only from the stage's own record of completion.
        const contextReview = module.id === "context" && view.id === "understanding";
        const done = contextReview ? contextPackageApproved ?? doneViews.includes("package") : doneViews.includes(view.id);
        const current = view.id === selectedId;
        const destination = contextReview ? contextReviewTarget ?? "understanding" : current ? viewId : view.id;
        // An inactive module has no current index to anchor against, so lock
        // every view after the first unfinished one instead of by the viewer's
        // position. The first view stays open once the module itself opens.
        const pastPrevious =
          currentIndex === -1 ? index > 0 : index > currentIndex;
        const locked =
          !devMode &&
          !allViewsOpen &&
          pastPrevious &&
          !isFinished(view.id) &&
          !followsAFinishedStep(index);

        return (
          <li key={view.id}>
            {locked && !done ? (
              <button
                type="button"
                onClick={() => { }}
                aria-disabled="true"
                className="flex w-full items-center gap-2 rounded-ctl py-1.5 max-lg:py-2.5 pl-2 pr-2 text-left text-[13px] text-ink-disabled"
                title={`${view.label}: Complete "${tabs[index - 1]?.label ?? "the previous step"}" first.`}
              >
                <span className="min-w-0 flex-1 truncate text-left">
                  {view.label}
                </span>
                <LockClosedIcon
                  className="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
              </button>
            ) : done ? (
              <NavLink
                to={`/systems/${system.id}/${module.id}/${destination}`}
                title={`${view.label} · done`}
                aria-current={current ? "page" : undefined}
                className={`flex w-full items-center gap-2 rounded-ctl py-1.5 max-lg:py-2.5 pl-2 pr-2 text-[13px] transition-colors duration-150 ${current
                    ? "bg-blue-25 font-semibold text-blue-800"
                    : "text-ink-2 hover:bg-n-100 hover:text-ink"
                  }`}
              >
                <CheckIcon
                  className="h-3.5 w-3.5 shrink-0 text-success-600"
                  aria-label="Done"
                  {...ICON}
                />
                <span className="min-w-0 flex-1 truncate">{view.label}</span>
              </NavLink>
            ) : current ? (
              <NavLink
                to={`/systems/${system.id}/${module.id}/${destination}`}
                aria-current="page"
                className="flex items-center gap-2 rounded-ctl bg-blue-25 py-1.5 max-lg:py-2.5 pl-2 pr-2 text-[13px] font-semibold text-blue-800"
              >
                <span
                  aria-hidden="true"
                  className="h-1.5 w-1.5 shrink-0 rounded-full bg-blue-600"
                />
                <span className="min-w-0 flex-1 truncate">{view.label}</span>
              </NavLink>
            ) : (
              <NavLink
                to={`/systems/${system.id}/${module.id}/${destination}`}
                title={view.label}
                className="flex w-full items-center gap-2 rounded-ctl py-1.5 max-lg:py-2.5 pl-2 pr-2 text-[13px] text-ink-2 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
              >
                <span className="min-w-0 flex-1 truncate">{view.label}</span>
              </NavLink>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function RailItem({
  Icon,
  label,
  title,
  to,
  active,
  state,
  percent,
  first,
  last,
}) {
  const done = state === "done";
  const locked = state === "locked";
  const fill = locked ? 0 : done ? 100 : percent;

  const body = (
    <>
      <span
        aria-hidden="true"
        className="absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-n-200"
        style={first ? { top: "50%" } : last ? { bottom: "50%" } : undefined}
      />
      {fill > 0 && !last && (
        <span
          aria-hidden="true"
          className={`absolute bottom-0 left-1/2 w-px -translate-x-1/2 ${done ? "bg-success-600" : "bg-primary"
            }`}
          style={{
            top: first ? "50%" : 0,
            height: `${fill === 100 ? (first ? 50 : 100) : fill / 2}%`,
          }}
        />
      )}

      <span className="relative z-10">
        <ModuleIcon
          Icon={Icon}
          state={state}
          percent={percent}
          active={active}
          size={32}
        />
      </span>

      <span className="sr-only">
        {label}
        {done
          ? " · done"
          : active
            ? ` · in progress, ${percent}%`
            : locked
              ? " · locked"
              : ""}
      </span>
    </>
  );

  const className =
    "relative mx-auto grid h-10 w-full min-w-0 shrink-0 place-items-center rounded-ctl transition-colors duration-150";

  if (to) {
    return (
      <NavLink
        to={to}
        title={title}
        aria-current={active ? "step" : undefined}
        className={className}
      >
        {body}
      </NavLink>
    );
  }

  return (
    <span className={className} title={title}>
      {body}
    </span>
  );
}

function ModuleIcon({ Icon, state = "idle", percent = 0, active = false, size = 30 }) {
  const done = state === "done";
  const locked = state === "locked";
  const ringPercent = locked ? 0 : done ? 100 : percent;
  const tone = {
    done: "bg-success-50 text-success-700",
    progress: "bg-blue-25 text-blue-700",
    idle: "bg-sidebar text-n-600",
    locked: "bg-sidebar text-n-400",
  }[state];
  const halo = active
    ? done
      ? "ring-inset ring-2 ring-success-200/60"
      : "ring-inset ring-2 ring-blue-100"
    : "";

  return (
    <span
      aria-hidden="true"
      className={`relative grid shrink-0 place-items-center rounded-full ${tone} ${halo}`}
      style={{ width: size, height: size }}
    >
      {ringPercent > 0 && (
        <span className="absolute inset-0">
          <ProgressRing
            percent={ringPercent}
            size={size}
            thickness={2.5}
            tone={done ? "success" : "blue"}
          />
        </span>
      )}

      <Icon
        style={{ width: Math.round(size * 0.52), height: Math.round(size * 0.52) }}
        {...ICON}
      />

      {done && size >= 34 && (
        <span className="absolute -right-0.5 -bottom-0.5 grid h-4 w-4 place-items-center rounded-full bg-success-600 text-sidebar ring-2 ring-sidebar">
          <CheckIcon className="h-2.5 w-2.5" strokeWidth={3.5} />
        </span>
      )}
    </span>
  );
}
