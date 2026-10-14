import { NavLink } from "react-router-dom";
import {
  ArrowLeftIcon,
  BanknotesIcon,
  CircleStackIcon,
  ClipboardDocumentListIcon,
  Cog6ToothIcon,
  LockClosedIcon,
  PencilSquareIcon,
  PresentationChartLineIcon,
  RectangleGroupIcon,
  ShieldCheckIcon,
  SignalIcon,
  Squares2X2Icon,
} from "@heroicons/react/24/outline";
import { countedLifecycleModules, lifecycleModules } from "../../data/mockData";
import ProgressRing from "../../util/ProgressRing";

const ICON = { strokeWidth: 1.75 };

const MODULE_ICONS = {
  context: PencilSquareIcon,
  requirements: ClipboardDocumentListIcon,
  data: CircleStackIcon,
  design: RectangleGroupIcon,
  plan: ClipboardDocumentListIcon,
  build: Squares2X2Icon,
  test: ShieldCheckIcon,
  uat: BanknotesIcon,
  handover: SignalIcon,
  monitor: PresentationChartLineIcon,
};

const moduleReason = (module) =>
  module.gate
    ? `Unlocks when ${module.gate.toLowerCase()} is approved.`
    : "Unlocks when the module before it is approved.";

export default function SystemSidebar({
  system,
  moduleId,
  viewId,
  modulePercent = 0,
  overallPercent = 0,
  inUse = false,
  collapsed = false,
}) {
  const module = lifecycleModules.find((item) => item.id === moduleId);
  const counted = countedLifecycleModules.length;

  const openModule = lifecycleModules.find((item) => item.views.length);

  return (
    <div className="flex h-full flex-col">
      {collapsed ? (
        <NavLink
          to="/systems"
          title="All systems"
          className="mx-auto grid h-9 w-9 shrink-0 place-items-center rounded-ctl text-n-600 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
        >
          <ArrowLeftIcon
            className="h-[18px] w-[18px]"
            aria-hidden="true"
            {...ICON}
          />
          <span className="sr-only">All systems</span>
        </NavLink>
      ) : (
        <NavLink
          to="/systems"
          className="flex items-center gap-2 rounded-ctl px-2.5 py-2 text-[13px] font-medium text-n-700 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
        >
          <ArrowLeftIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          <span className="truncate">All systems</span>
        </NavLink>
      )}

      <NavLink
        to={`/systems/${system.id}`}
        title={`${system.name} · ${
          inUse ? "in use" : `${overallPercent}% overall progress`
        }`}
        className={
          collapsed
            ? "mx-auto mt-1.5 grid h-9 w-9 shrink-0 place-items-center rounded-ctl transition-colors duration-150 hover:bg-n-100"
            : "mt-1.5 rounded-card border border-line bg-surface px-3 py-2.5 transition-colors duration-150 hover:border-line-strong hover:bg-n-25"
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
        className={`flex min-h-0 flex-1 flex-col ${
          collapsed ? "mt-3 items-center gap-1" : "mt-5"
        }`}
      >
        {!collapsed && <h2 className="eyebrow mb-1.5 px-2.5">Lifecycle</h2>}

        <ol
          className={
            collapsed
              ? "flex list-none flex-col items-center gap-1 p-0"
              : "m-0 flex list-none flex-col gap-0.5 p-0"
          }
        >
          {lifecycleModules.map((item, index) => {
            const Icon = MODULE_ICONS[item.id];
            const isCurrent = Boolean(moduleId) && item.id === moduleId;
            const isCounted = index < counted;
            const navigable = isCurrent || item.built;
            const locked = !navigable;
            const percent = isCounted ? modulePercent : 100;

            const reason = moduleReason(item);
            const title = locked
              ? `${item.label}: ${reason}`
              : isCounted
                ? `${item.label} · ${percent}%`
                : `${item.label} · in use`;

            return (
              <li key={item.id}>
                {navigable ? (
                  <NavLink
                    to={`/systems/${system.id}/${item.id}/${item.views[0]?.id ?? ""}`}
                    title={title}
                    aria-current="step"
                    className={rowClass(isCurrent, collapsed, false)}
                  >
                    <ModuleIcon Icon={Icon} active collapsed={collapsed} />
                    {!collapsed && (
                      <span className="min-w-0 flex-1 truncate text-left">
                        {item.label}
                      </span>
                    )}
                    {!collapsed && (
                      <ModuleMeta
                        locked={false}
                        counted={isCounted}
                        percent={percent}
                      />
                    )}
                  </NavLink>
                ) : (
                  <button
                    type="button"
                    onClick={() => {}}
                    aria-disabled="true"
                    title={title}
                    className={rowClass(false, collapsed, locked)}
                  >
                    <ModuleIcon Icon={Icon} collapsed={collapsed} />
                    {!collapsed && (
                      <span className="min-w-0 flex-1 truncate text-left">
                        {item.label}
                      </span>
                    )}
                    {!collapsed && (
                      <ModuleMeta
                        locked={locked}
                        counted={isCounted}
                        percent={percent}
                      />
                    )}
                  </button>
                )}

                {isCurrent && !collapsed && (
                  <ModuleViews system={system} module={item} viewId={viewId} />
                )}
              </li>
            );
          })}
        </ol>
      </nav>

      <div
        className={`border-t border-line ${collapsed ? "pt-2" : "mt-4 pt-2"}`}
      >
        <NavLink
          to={`/systems/${system.id}/settings`}
          title="Settings for this system"
          className={({ isActive }) =>
            collapsed
              ? "mx-auto grid h-9 w-9 place-items-center rounded-ctl transition-colors duration-150 hover:bg-n-100"
              : `flex items-center gap-2.5 rounded-ctl px-2.5 py-2 text-sm transition-colors duration-150 ${
                  isActive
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

      {openModule?.description && (
        <span className="sr-only">{module?.label}</span>
      )}
    </div>
  );
}

const rowClass = (isCurrent, collapsed, locked) => {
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
    ? "bg-blue-25 font-semibold text-blue-800"
    : locked
      ? "cursor-not-allowed text-n-500"
      : "font-medium text-n-700 hover:bg-n-100 hover:text-ink";
  const pad = isCurrent ? "pr-2 pl-2.5" : "pr-2 pl-2.5";
  return `${base} items-center gap-2.5 rounded-ctl py-1.5 text-sm ${pad} ${tone}`;
};

/** The lock on a closed module, the percentage on the open one. */
function ModuleMeta({ locked, counted, percent }) {
  if (locked) {
    return (
      <LockClosedIcon
        className="h-4 w-4 shrink-0 text-n-400"
        aria-hidden="true"
        {...ICON}
      />
    );
  }
  return counted ? (
    <span className="shrink-0 text-xs font-semibold text-ink-2 tabular-nums">
      {percent}%
    </span>
  ) : (
    <span className="shrink-0 text-xs font-medium text-ink-3">In use</span>
  );
}

/** The module's own views, indented under it in the rail. */
function ModuleViews({ system, module, viewId }) {
  if (!module.views.length) return null;

  return (
    <ul className="mt-0.5 mb-1 ml-[26px] flex list-none flex-col gap-0.5 border-l border-line p-0 pl-2.5">
      {module.views.map((view, index) => {
        const locked = view.id !== viewId;

        return (
          <li key={view.id}>
            {locked ? (
              <button
                type="button"
                onClick={() => {}}
                aria-disabled="true"
                className="flex w-full items-center gap-2 rounded-ctl py-1.5 pl-2 pr-2 text-left text-[13px] text-ink-disabled"
                title={`${view.label}: ${moduleReason(module)}`}
              >
                {index === 0 && (
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 shrink-0 rounded-full bg-blue-600"
                  />
                )}
                <span className="min-w-0 flex-1 truncate text-left">
                  {view.label}
                </span>
                {index > 0 && (
                  <LockClosedIcon
                    className="h-3.5 w-3.5 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                )}
              </button>
            ) : (
              <NavLink
                to={`/systems/${system.id}/${module.id}/${view.id}`}
                aria-current="page"
                className="flex items-center gap-2 rounded-ctl bg-blue-25 py-1.5 pl-2 pr-2 text-[13px] font-semibold text-blue-800"
              >
                {index === 0 && (
                  <span
                    aria-hidden="true"
                    className="h-1.5 w-1.5 shrink-0 rounded-full bg-blue-600"
                  />
                )}
                <span className="min-w-0 flex-1 truncate">{view.label}</span>
              </NavLink>
            )}
          </li>
        );
      })}
    </ul>
  );
}

/** The ring that marks the module you are in. */
function ModuleIcon({ Icon, active = false, collapsed = false }) {
  const size = collapsed ? "h-4 w-4" : "h-3 w-3";
  const box = collapsed
    ? "grid h-5 w-5 shrink-0 place-items-center rounded-full border"
    : "grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full border";

  const tone = active
    ? "border-blue-600 text-blue-700"
    : "border-n-300 text-n-500";

  return (
    <span aria-hidden="true" className={`${box} ${tone}`}>
      <Icon className={size} {...ICON} />
    </span>
  );
}
