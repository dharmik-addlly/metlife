import { useState } from "react";
import { Link, NavLink } from "react-router-dom";
import {
  ArrowLeftIcon,
  BeakerIcon,
  CheckIcon,
  ChevronRightIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  LockClosedIcon,
  RocketLaunchIcon,
  SwatchIcon,
  ViewColumnsIcon,
  WrenchScrewdriverIcon,
} from "@heroicons/react/24/outline";
import ProgressRing from "../../util/ProgressRing";

const ICON = { strokeWidth: 1.75 };

import { AZURE_BOARDS_ENABLED } from "../../config/features";

const AZURE_VIEWS = [{ id: "boards", label: "Boards", icon: ViewColumnsIcon }];

const SECTION_ICONS = {
  requirements: ClipboardDocumentCheckIcon,
  design: SwatchIcon,
  testing: BeakerIcon,
  build: WrenchScrewdriverIcon,
  handover: RocketLaunchIcon,
};

export default function SystemSidebar({
  system,
  navigation,
  workingSectionId,
  overallPercent = 0,
  inUse = false,
  collapsed = false,
  azureViewId = null,
}) {
  const [expansion, setExpansion] = useState({});
  const isExpanded = (section) => expansion[section.id] && expansion[section.id].route === activeRoute
    ? expansion[section.id].open : section.current;
  const activeRoute = navigation.flatMap(({ steps }) => steps).find(({ current }) => current)?.href;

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
        title={`${system.name} · ${inUse ? "in use" : `${overallPercent}% project progress`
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
                {inUse ? "In use" : "Project progress"}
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
                aria-label="Project progress"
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
          {navigation.map((section, index) => {
            const Icon = SECTION_ICONS[section.id];
            const first = section.steps.find((step) => step.open && !step.done) ?? section.steps.find((step) => step.open);
            const locked = !first;
            const done = section.percent >= 100;
            const working = workingSectionId === section.id && !done;
            const state = locked ? "locked" : done ? "done" : section.current || working || section.percent > 0 ? "progress" : "idle";
            const title = locked ? `${section.label} · Locked` : `${section.label} · ${done ? "Done" : `${section.percent}%`}`;
            return (
              <li key={section.id} className={collapsed ? "contents" : undefined}>
                {collapsed
                  ? <RailItem Icon={Icon} label={section.label} title={title} to={first && `/systems/${system.id}/${first.href}`}
                    active={section.current} state={state} percent={section.percent} first={index === 0} last={index === navigation.length - 1} />
                  : <>
                    <button type="button" aria-expanded={isExpanded(section)} aria-controls={`lifecycle-${section.id}`}
                      className={rowClass(section.current, false, false, done) + " focus-visible:outline-2 focus-visible:outline-primary"}
                      onClick={() => setExpansion((current) => ({ ...current, [section.id]: { route: activeRoute, open: !isExpanded(section) } }))}>
                      <ModuleIcon Icon={Icon} state={state} percent={section.percent} active={section.current} />
                      <span className="min-w-0 flex-1 text-left">{section.label}</span>
                      <ModuleMeta locked={locked} counted percent={section.percent} done={done} working={working} />
                      <ChevronRightIcon aria-hidden="true" className={`size-4 text-ink-3 motion-safe:transition-transform ${isExpanded(section) ? "rotate-90" : ""}`} />
                    </button>
                    <ul id={`lifecycle-${section.id}`} hidden={!isExpanded(section)}
                      className="mb-2 ml-5 list-none border-l border-line pl-2">
                      {section.steps.map((step) => {
                        const row = "flex min-h-9 items-center justify-between gap-2 rounded-ctl px-2 py-1.5 text-[13px] leading-5";
                        return <li key={step.label}>
                          {step.open ? <Link aria-current={step.current ? "page" : undefined} to={`/systems/${system.id}/${step.href}`}
                            className={`${row} ${step.current ? "bg-blue-25 font-semibold text-primary-ink" : "text-ink-2 hover:bg-n-100"}`}>
                            <span>{step.label}</span>
                            {step.working && <span className="text-xs font-medium text-primary-ink">Working</span>}
                            {!step.working && step.done && <CheckIcon aria-label="Done" className="size-3.5 shrink-0 text-success-700" />}
                          </Link> : <span className={`${row} text-ink-disabled`} aria-disabled="true">
                            <span>{step.label}</span><LockClosedIcon aria-label="Locked" className="size-3.5 shrink-0" />
                          </span>}
                        </li>;
                      })}
                    </ul>
                  </>}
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
