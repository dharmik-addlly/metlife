import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import {
  ArrowRightIcon,
  ArrowRightOnRectangleIcon,
  Bars3Icon,
  BookOpenIcon,
  BellIcon,
  CheckCircleIcon,
  CheckIcon,
  CommandLineIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  ListBulletIcon,
  FolderIcon,
  LockClosedIcon,
  MagnifyingGlassIcon,
  MoonIcon,
  PaintBrushIcon,
  QuestionMarkCircleIcon,
  Squares2X2Icon,
  SunIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import metlifeLogo from "../../assets/metlife-logo.svg";
import { useExit } from "../../util/useExit";
import {
  gettingStarted,
  glossarySections,
  keyboardShortcuts,
  shortcutsNote,
} from "../../data/mockData";
import { useSystems, useWorkspaceInfo } from "../../features/systems/useSystems";
import { useDispatch, useSelector } from "react-redux";
import { selectAuthUser, clearAuth } from "../../features/auth/authSlice";
import { useLogoutMutation } from "../../features/auth/authApi";
import { baseApi } from "../../app/api/baseApi";
import { useToast } from "../ToastNotifications";
import { getCurrentUserInitials, getCurrentUserLabel } from "../../features/auth/authUtils";
import { AZURE_BOARDS_ENABLED } from "../../config/features";
import Dropdown from "../../util/Dropdown";
import GlobalSearch from "../../util/GlobalSearch";
import ThemeToggle from "../../util/ThemeToggle";
import DevToggle from "../../util/DevToggle";
import { useTheme as useLightDark } from "../../hooks/useTheme";
import {
  THEMES,
  previewColors,
  useTheme as useWorkspaceTheme,
} from "../settings/ThemeEngine";
import { lifecycleModules } from "../../util/Common";

const ICON = { strokeWidth: 1.75 };

const accountMenuItems = [
  { id: "workspace-settings", label: "Workspace settings", icon: "settings" },
  { id: "theme", label: "Theme", icon: "theme" },
  { id: "approvals", label: "Approvals", icon: "approvals" },
  { id: "sign-out", label: "Sign out", icon: "sign-out" },
];

/** Dev-only: stripped from the bundle on a production build. */
const DEV_MODE_AVAILABLE = import.meta.env.DEV;

/** Menu id for the "no system chosen" row, since route params are never empty. */
const ALL_SYSTEMS = "__all__";

const helpItems = [
  { id: "getting-started", label: "Getting started", icon: ListBulletIcon },
  { id: "glossary", label: "Glossary", icon: BookOpenIcon },
  {
    id: "keyboard-shortcuts",
    label: "Keyboard shortcuts",
    icon: CommandLineIcon,
    hint: "?",
  },
];

const accountMenuIcons = {
  settings: Cog6ToothIcon,
  theme: PaintBrushIcon,
  approvals: ClipboardDocumentCheckIcon,
  "sign-out": ArrowRightOnRectangleIcon,
};

const accountMenuTargets = {
  "workspace-settings": "/settings",
  approvals: "/approvals",
};

/** Light/dark modes shown at the top of the theme popover. */
const APPEARANCE = [
  {
    id: "system",
    label: "System",
    detail: "Match device",
    icon: Squares2X2Icon,
  },
  { id: "light", label: "Light", detail: "Always bright", icon: SunIcon },
  { id: "dark", label: "Dark", detail: "Always dim", icon: MoonIcon },
];

function useEscape(onClose) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };

    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
}

function HelpDialog({ title, onClose: close, children }) {
  const [closing, onClose] = useExit(close);
  useEscape(onClose);

  return (
    <div
      data-closing={closing || undefined}
      className="fixed inset-0 z-[70] grid place-items-center p-4"
    >
      <div
        className="scrim absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="dialog-panel relative flex max-h-[min(86dvh,720px)] w-full max-w-[460px] flex-col overflow-hidden rounded-card border border-line bg-surface shadow-xl"
      >
        <DialogHead title={title} onClose={onClose} />

        <div className="flex-1 overflow-auto px-6 py-5">{children}</div>

        <div className="shrink-0 border-t border-line px-6 py-3">
          <button type="button" onClick={onClose} className="btn btn--block">
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

function HelpDrawer({ title, onClose: close, children }) {
  const [closing, onClose] = useExit(close);
  useEscape(onClose);

  return (
    <div
      data-closing={closing || undefined}
      className="fixed inset-0 z-[70] flex justify-end"
    >
      <div
        className="scrim absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="drawer-panel relative flex h-full w-full max-w-[440px] flex-col bg-surface shadow-xl"
      >
        <DialogHead title={title} onClose={onClose} />

        <div className="flex-1 overflow-auto px-6 py-5">{children}</div>
      </div>
    </div>
  );
}

function DialogHead({ title, onClose }) {
  return (
    <div className="flex shrink-0 items-center justify-between gap-4 border-b border-line px-6 py-4">
      <h2 className="text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
        {title}
      </h2>
      <button
        type="button"
        onClick={onClose}
        aria-label="Close"
        className="icon-btn -mr-1.5"
      >
        <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
      </button>
    </div>
  );
}

/** A small light/dark preview of a workspace theme's palette. */
function ThemeThumb({ theme }) {
  const light = useMemo(() => previewColors(theme, "light"), [theme]);
  const dark = useMemo(() => previewColors(theme, "dark"), [theme]);

  return (
    <span
      aria-hidden="true"
      className="flex h-9 w-9 shrink-0 overflow-hidden rounded-ctl border border-line"
    >
      <span
        className="flex flex-1 flex-col justify-between p-1"
        style={{ background: light.page }}
      >
        <span
          className="block h-2 w-full rounded-[2px]"
          style={{ background: light.primary }}
        />
        <span
          className="block h-2 w-full rounded-[2px]"
          style={{
            background: light.side,
            boxShadow: `inset 0 0 0 1px ${light.border}`,
          }}
        />
      </span>
      <span
        className="flex flex-1 flex-col justify-between p-1"
        style={{ background: dark.page }}
      >
        <span
          className="block h-2 w-full rounded-[2px]"
          style={{ background: dark.primary }}
        />
        <span
          className="block h-2 w-full rounded-[2px]"
          style={{
            background: dark.side,
            boxShadow: `inset 0 0 0 1px ${dark.border}`,
          }}
        />
      </span>
    </span>
  );
}

function GettingStarted() {
  const pct = Math.round((gettingStarted.done / gettingStarted.total) * 100);

  return (
    <>
      <p className="text-[13px] leading-5 text-ink-2">
        <span className="font-semibold text-ink">
          {gettingStarted.done} of {gettingStarted.total} done.
        </span>{" "}
        {gettingStarted.intro}
      </p>

      <div
        role="progressbar"
        aria-valuenow={gettingStarted.done}
        aria-valuemin={0}
        aria-valuemax={gettingStarted.total}
        className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-n-100"
      >
        <div
          className="h-full rounded-full bg-success-600"
          style={{ width: `${pct}%` }}
        />
      </div>

      <ol className="mt-4 flex list-none flex-col p-0">
        {gettingStarted.steps.map(([title, note]) => (
          <li
            key={title}
            className="flex items-start gap-3 border-b border-line py-3 last:border-0"
          >
            <span className="mt-0.5 grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full bg-solid-success text-on-solid">
              <CheckIcon className="h-3 w-3" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <p className="text-sm leading-5 font-semibold text-ink">
                {title}
              </p>
              <p className="mt-0.5 text-[13px] leading-5 text-ink-3">{note}</p>
            </div>
          </li>
        ))}
      </ol>
    </>
  );
}

function Glossary() {
  return (
    <div className="flex flex-col">
      {glossarySections.map((section) => (
        <section key={section.title} className="mb-6 last:mb-0">
          <h3 className="eyebrow">{section.title}</h3>
          <dl className="mt-3">
            {section.terms.map(([term, meaning]) => (
              <div
                key={term}
                className="border-b border-line py-2.5 last:border-0"
              >
                <dt className="text-sm leading-5 font-semibold text-ink">
                  {term}
                </dt>
                <dd className="mt-0.5 text-[13px] leading-5 text-ink-2">
                  {meaning}
                </dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
    </div>
  );
}

function Shortcuts() {
  return (
    <>
      <ul className="flex list-none flex-col p-0">
        {keyboardShortcuts.map(({ label, keys }) => (
          <li
            key={label}
            className="flex items-center justify-between gap-4 border-b border-line py-3 first:pt-0 last:border-0"
          >
            <span className="text-[13px] leading-5 text-ink-2">{label}</span>
            <span className="flex shrink-0 items-center gap-1">
              {keys.map((k) =>
                k === "+" || k === "or" ? (
                  <span key={k} className="px-0.5 text-xs text-ink-3">
                    {k}
                  </span>
                ) : (
                  <kbd
                    key={k}
                    className="kbd border-line-input bg-n-50 px-2 leading-6 text-ink"
                  >
                    {k}
                  </kbd>
                ),
              )}
            </span>
          </li>
        ))}
      </ul>

      <p className="mt-5 text-xs leading-5 text-ink-3">{shortcutsNote}</p>
    </>
  );
}

const panelTitle = {
  "getting-started": "Getting started",
  glossary: "Glossary",
  "keyboard-shortcuts": "Keyboard shortcuts",
};

export default function TopNav({ navOpen = false, onMenuClick }) {
  const navigate = useNavigate();
  const dispatch = useDispatch();
  const authUser = useSelector(selectAuthUser);
  const [logout] = useLogoutMutation();
  const { notify } = useToast();
  const { systems } = useSystems();
  const workspace = useWorkspaceInfo();
  const { pathname } = useLocation();
  const { systemId } = useParams();
  const [workspaceTheme, setWorkspaceTheme] = useWorkspaceTheme();
  const { theme: mode, setTheme: setMode } = useLightDark();
  // On the boards pages the switcher changes the board project instead of
  // pulling the reader into the system, so a system stays in its place there.
  const onBoards =
    AZURE_BOARDS_ENABLED &&
    (pathname === "/boards" || pathname.startsWith("/boards/"));
  const currentSystem = systems.find((item) => item.id === systemId);
  const systemLabel = currentSystem?.name ?? "All projects";
  const hasSystems = systems.length > 0;

  const systemItems = [
    {
      id: ALL_SYSTEMS,
      label: "All projects",
      detail: "Workspace overview",
      icon: Squares2X2Icon,
      onSelect: () => navigate("/systems"),
    },
    ...systems.map((system) => {
      const module = lifecycleModules.find(
        (item) => item.id === system.currentModule,
      );
      return {
        id: system.id,
        label: system.name,
        detail: module?.label ?? system.stage,
        badge: system.marketCode || undefined,
        onSelect: () => navigate(onBoards ? `/boards/${system.id}` : `/systems/${system.id}`),
      };
    }),
  ];
  const [accountOpen, setAccountOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [bellOpen, setBellOpen] = useState(false);
  const [themeOpen, setThemeOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const dismissSearch = useCallback(() => setSearchOpen(false), []);
  const [panel, setPanel] = useState(null);
  const accountRef = useRef(null);
  const helpRef = useRef(null);
  const bellRef = useRef(null);

  const userLabel = getCurrentUserLabel(authUser);
  const userInitials = getCurrentUserInitials(authUser);
  const userRole = authUser?.email || authUser?.username || "Authenticated user";

  const handleSignOut = async () => {
    try {
      await logout().unwrap();
    } catch {
      notify({
        level: "warning",
        category: "Workspace",
        title: "Could not sign out",
        detail: "Your session is still open. Try signing out again.",
      });
      return;
    }
    dispatch(clearAuth());
    dispatch(baseApi.util.resetApiState());
    navigate("/", { replace: true });
  };

  // What is waiting on this person, counted per system.
  const waiting = systems.filter((item) => item.pendingApprovals > 0);
  const waitingCount = waiting.reduce(
    (total, item) => total + item.pendingApprovals,
    0,
  );

  useEffect(() => {
    if (!accountOpen) return undefined;

    const onPointerDown = (e) => {
      if (!accountRef.current?.contains(e.target)) setAccountOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") setAccountOpen(false);
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [accountOpen]);

  useEffect(() => {
    if (!bellOpen) return undefined;

    const onPointerDown = (e) => {
      if (!bellRef.current?.contains(e.target)) setBellOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") setBellOpen(false);
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [bellOpen]);

  useEffect(() => {
    if (!helpOpen) return undefined;

    const onPointerDown = (e) => {
      if (!helpRef.current?.contains(e.target)) setHelpOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape") setHelpOpen(false);
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [helpOpen]);

  useEffect(() => {
    const onKey = (e) => {
      const typing =
        /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) ||
        e.target.isContentEditable;

      if (typing || e.metaKey || e.ctrlKey || e.altKey) return;

      if (e.key === "?") {
        e.preventDefault();
        setHelpOpen((v) => !v);
        return;
      }
    };

    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <header className="app-bar">
        <span
          aria-hidden="true"
          className="brand-thread pointer-events-none absolute inset-x-0 bottom-0 h-[2px] opacity-90"
        />

        <button
          type="button"
          onClick={onMenuClick}
          aria-label="Open navigation"
          aria-expanded={navOpen}
          aria-controls="app-sidebar"
          className="icon-btn icon-btn--chrome -ml-1 lg:hidden"
        >
          <Bars3Icon className="h-5 w-5" aria-hidden="true" {...ICON} />
        </button>

        <div className="flex min-w-0 items-center gap-1">
          <a href="/" className="brand-lockup min-w-0">
            <img
              src={metlifeLogo}
              alt=""
              aria-hidden="true"
              className="h-6 w-[22px] shrink-0"
            />
            <span className="shrink-0 text-sm font-semibold text-chrome-text max-[479px]:hidden">
              MetLife
            </span>
            <span aria-hidden="true" className="brand-rule hidden xl:block" />
            <span className="hidden min-w-0 truncate text-sm font-medium text-chrome-text xl:inline">
              AIAE Lead Management
            </span>
          </a>

          <span role="group" aria-label="Workspace" title={workspace.raw?.workspace_key}
            className="chrome-field shrink-0 gap-1.5 px-2 sm:px-3">
            {workspace.regionCode && (
              <span className="grid min-w-5 place-items-center rounded-xs bg-blue-100 px-1 text-[11px] font-semibold text-blue-800">
                {workspace.regionCode}
              </span>
            )}
            <span className="hidden max-w-[175px] truncate sm:inline">
              {workspace.regionName ? `${workspace.regionName} · ${workspace.workspaceName}` : "Workspace"}
            </span>
            <LockClosedIcon className="h-3.5 w-3.5 shrink-0 text-chrome-text-2" aria-hidden="true" {...ICON} />
          </span>
          <Dropdown
            ariaLabel="Switch project"
            selected={currentSystem?.id ?? ALL_SYSTEMS}
            width={320}
            items={systemItems}
            className="chrome-field max-w-[240px] justify-between gap-1.5 px-2 sm:px-3"
            label={
              <span className="flex min-w-0 items-center gap-1.5">
                <FolderIcon className="h-4 w-4 shrink-0 sm:hidden" aria-hidden="true" {...ICON} />
                <span className="hidden min-w-0 truncate sm:inline">{systemLabel}</span>
              </span>
            }
          />
        </div>

        {hasSystems && (
          <div className="hidden min-w-0 flex-1 justify-center lg:flex">
            <GlobalSearch />
          </div>
        )}

        <div className="ml-auto flex shrink-0 items-center gap-1">
          {hasSystems && (
            <button
              type="button"
              data-search-toggle
              onClick={() => setSearchOpen((open) => !open)}
              aria-label={searchOpen ? "Close search" : "Search"}
              aria-expanded={searchOpen}
              aria-controls="app-mobile-search"
              className={`icon-btn icon-btn--chrome lg:hidden ${
                searchOpen ? "bg-chrome-fill-hover text-chrome-text" : ""
              }`}
            >
              {searchOpen ? (
                <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              ) : (
                <MagnifyingGlassIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              )}
            </button>
          )}

          <div ref={bellRef} className="relative">
            <button
              type="button"
              aria-label={
                waitingCount > 0
                  ? `Approvals, ${waitingCount} waiting for you`
                  : "Approvals"
              }
              aria-haspopup="dialog"
              aria-expanded={bellOpen}
              onClick={() => setBellOpen((v) => !v)}
              className={`icon-btn icon-btn--chrome relative ${
                bellOpen ? "bg-chrome-fill-hover text-chrome-text" : ""
              }`}
            >
              <BellIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
              {waitingCount > 0 && (
                <span
                  aria-hidden="true"
                  className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-danger-600 ring-2 ring-[var(--chrome-bg)]"
                />
              )}
            </button>

            {bellOpen && (
              <div
                role="dialog"
                aria-label="Waiting for you"
                className="absolute top-[calc(100%+8px)] right-0 z-50 w-[304px] max-w-[calc(100vw-16px)] overflow-hidden rounded-card border border-line bg-surface shadow-lg"
                style={{ transformOrigin: "top right" }}
              >
                <div className="px-4 pt-3.5 pb-3">
                  <p className="text-[13px] leading-5 font-semibold text-ink">
                    Waiting for you
                  </p>

                  {waitingCount === 0 ? (
                    <p className="mt-3 flex items-start gap-2.5 text-[13px] leading-5 text-ink-2">
                      <CheckCircleIcon
                        className="mt-0.5 h-[18px] w-[18px] shrink-0 text-success-600"
                        aria-hidden="true"
                        {...ICON}
                      />
                      Nothing is waiting for you. Decisions you need to make
                      will show up here.
                    </p>
                  ) : (
                    <ul className="mt-2 flex list-none flex-col p-0">
                      {waiting.map((item) => (
                        <li key={item.id}>
                          <button
                            type="button"
                            onClick={() => {
                              setBellOpen(false);
                              navigate(`/systems/${item.id}`);
                            }}
                            className="-mx-2 flex w-[calc(100%+1rem)] items-center gap-2.5 rounded-ctl px-2 py-2 text-left transition-colors duration-150 hover:bg-n-100"
                          >
                            <span className="min-w-0 flex-1">
                              <span className="block truncate text-[13px] leading-5 font-medium text-ink">
                                {item.name}
                              </span>
                              <span className="block text-[12px] leading-4 text-ink-3">
                                {item.pendingApprovals}{" "}
                                {item.pendingApprovals === 1
                                  ? "decision"
                                  : "decisions"}{" "}
                                to make
                              </span>
                            </span>
                            <ArrowRightIcon
                              className="h-4 w-4 shrink-0 text-ink-3"
                              aria-hidden="true"
                              {...ICON}
                            />
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                <div className="border-t border-line px-4 py-2.5">
                  <button
                    type="button"
                    onClick={() => {
                      setBellOpen(false);
                      navigate("/approvals");
                    }}
                    className="link inline-flex items-center gap-1 text-[13px] leading-5 font-medium"
                  >
                    Open approvals
                    <ArrowRightIcon
                      className="h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                      {...ICON}
                    />
                  </button>
                </div>
              </div>
            )}
          </div>

          <div ref={helpRef} className="relative max-[359px]:hidden">
            <button
              type="button"
              aria-label="Help"
              aria-haspopup="menu"
              aria-expanded={helpOpen}
              onClick={() => setHelpOpen((v) => !v)}
              className="icon-btn icon-btn--chrome"
            >
              <QuestionMarkCircleIcon
                className="h-5 w-5"
                aria-hidden="true"
                {...ICON}
              />
            </button>

            {helpOpen && (
              <div
                role="menu"
                aria-label="Help"
                className="absolute top-[calc(100%+8px)] right-0 z-50 w-[264px] rounded-card border border-line bg-surface py-1.5 shadow-lg"
              >
                <p className="px-3.5 py-2 text-xs leading-4 font-semibold text-ink-2">
                  AIAE · AI-first Agentic Engineering
                </p>

                {helpItems.map(({ id, label, icon: Icon, hint }) => (
                  <button
                    key={id}
                    type="button"
                    role="menuitem"
                    onClick={() => {
                      setHelpOpen(false);
                      setPanel(id);
                    }}
                    className="flex h-9 w-full items-center gap-2.5 px-3.5 text-sm text-ink-2 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
                  >
                    <Icon
                      className="h-[18px] w-[18px] shrink-0 text-n-500"
                      aria-hidden="true"
                      {...ICON}
                    />
                    <span className="flex-1 text-left">{label}</span>
                    {hint && <span className="text-xs text-ink-3">{hint}</span>}
                  </button>
                ))}
              </div>
            )}
          </div>

          {DEV_MODE_AVAILABLE && (
            <DevToggle variant="chrome" className="max-[399px]:hidden" />
          )}

          <ThemeToggle variant="chrome" className="max-[399px]:hidden" />

          <div ref={accountRef} className="relative ml-1">
            <button
              type="button"
              aria-label="Account"
              aria-haspopup="menu"
              aria-expanded={accountOpen}
              onClick={() => setAccountOpen((v) => !v)}
              className="grid h-9 w-9 shrink-0 place-items-center rounded-full"
            >
              <span className="avatar shadow-[0_0_0_2px_var(--chrome-ring)]">
                {userInitials}
              </span>
            </button>

            {accountOpen && (
              <div
                role="menu"
                aria-label="Account"
                className="absolute top-[calc(100%+8px)] right-0 z-50 w-[290px] overflow-hidden rounded-card border border-line bg-surface shadow-lg"
              >
                <div className="flex items-start gap-3 px-4 py-3.5">
                  <span className="avatar h-10 w-10 shrink-0">
                    {userInitials}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm leading-5 font-semibold text-ink">
                      {userLabel}
                    </p>
                    <p className="mt-0.5 text-xs leading-4 text-ink-2">
                      {userRole}
                    </p>
                  </div>
                </div>

                <div className="border-t border-line py-1.5">
                  {accountMenuItems.map((item) => {
                    const ItemIcon = accountMenuIcons[item.icon];
                    const to = accountMenuTargets[item.id];

                    return (
                      <button
                        key={item.id}
                        type="button"
                        role="menuitem"
                        onClick={() => {
                          if (item.id === "theme") {
                            setThemeOpen((v) => !v);
                            return;
                          }
                          setAccountOpen(false);
                          if (item.id === "sign-out") {
                            handleSignOut();
                            return;
                          }
                          if (to) navigate(to);
                        }}
                        className="flex h-10 w-full items-center gap-3 px-4 text-sm text-ink-2 transition-colors duration-150 hover:bg-n-100 hover:text-ink"
                      >
                        <ItemIcon
                          className="h-[18px] w-[18px] shrink-0 text-n-500"
                          aria-hidden="true"
                          {...ICON}
                        />
                        {item.label}
                      </button>
                    );
                  })}
                </div>

                {themeOpen && (
                  <div className="border-t border-line">
                    <div className="px-4 py-2.5">
                      <p className="text-xs leading-4 font-semibold text-ink-2">
                        Appearance
                      </p>
                      <div
                        className="mt-2 grid grid-cols-3 gap-1 rounded-ctl bg-n-100 p-1"
                        role="group"
                        aria-label="Appearance"
                      >
                        {APPEARANCE.map(({ id, label, icon: Icon }) => {
                          const active = mode === id;

                          return (
                            <button
                              key={id}
                              type="button"
                              role="menuitemradio"
                              aria-checked={active}
                              onClick={() => setMode(id)}
                              className={`flex flex-col items-center gap-1 rounded-[6px] px-1 py-1.5 text-xs leading-4 font-medium transition-colors duration-150 ${
                                active
                                  ? "bg-surface text-ink shadow-xs"
                                  : "text-ink-3 hover:text-ink-2"
                              }`}
                            >
                              <Icon
                                className="h-4 w-4"
                                aria-hidden="true"
                                {...ICON}
                              />
                              {label}
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    <div className="border-t border-line px-3 py-2.5">
                      <div className="mb-2 flex items-center justify-between px-1">
                        <p className="text-xs leading-4 font-semibold text-ink-2">
                          Colour palette
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            setAccountOpen(false);
                            setThemeOpen(false);
                            navigate("/settings");
                          }}
                          className="text-xs leading-4 font-semibold text-primary hover:text-primary-hover"
                        >
                          Manage
                        </button>
                      </div>
                      <div className="max-h-[200px] overflow-auto">
                        {THEMES.map((option) => (
                          <button
                            key={option.id}
                            type="button"
                            role="menuitemradio"
                            aria-checked={workspaceTheme.id === option.id}
                            onClick={() => setWorkspaceTheme(option.id)}
                            className="flex w-full items-center gap-2.5 rounded-ctl px-1.5 py-1.5 text-left transition-colors duration-150 hover:bg-n-100"
                          >
                            <ThemeThumb theme={option} />
                            <span className="min-w-0 flex-1">
                              <span className="flex items-center gap-2">
                                <span className="truncate text-[13px] leading-5 font-medium text-ink">
                                  {option.name}
                                </span>
                                {option.isDefault && (
                                  <span className="tag shrink-0" data-tone="info">
                                    Default
                                  </span>
                                )}
                              </span>
                            </span>
                            {workspaceTheme.id === option.id && (
                              <CheckIcon
                                className="h-4 w-4 shrink-0 text-primary"
                                aria-hidden="true"
                                {...ICON}
                              />
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {hasSystems && searchOpen && (
          <div
            id="app-mobile-search"
            role="search"
            className="absolute inset-x-0 top-full border-b border-chrome-line px-3 py-2 shadow-[var(--chrome-shadow)] lg:hidden"
            style={{
              backgroundColor: "var(--bg-surface)",
              backgroundImage: "var(--chrome-bar)",
            }}
          >
            <GlobalSearch
              autoFocus
              fullWidth
              onDismiss={dismissSearch}
            />
          </div>
        )}
      </header>

      {panel && (
        <>
          {panel === "keyboard-shortcuts" ? (
            <HelpDialog
              title={panelTitle[panel]}
              onClose={() => setPanel(null)}
            >
              <Shortcuts />
            </HelpDialog>
          ) : (
            <HelpDrawer
              title={panelTitle[panel]}
              onClose={() => setPanel(null)}
            >
              {panel === "getting-started" ? <GettingStarted /> : <Glossary />}
            </HelpDrawer>
          )}
        </>
      )}
    </>
  );
}
