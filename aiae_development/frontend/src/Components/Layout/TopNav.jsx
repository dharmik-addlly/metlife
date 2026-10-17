import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  ArrowRightOnRectangleIcon,
  Bars3Icon,
  BookOpenIcon,
  BellIcon,
  CheckIcon,
  CommandLineIcon,
  ClipboardDocumentCheckIcon,
  Cog6ToothIcon,
  ListBulletIcon,
  LockClosedIcon,
  MagnifyingGlassIcon,
  QuestionMarkCircleIcon,
  Squares2X2Icon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import metlifeLogo from "../../assets/metlife-logo.svg";
import {
  accountMenuItems,
  currentUser,
  gettingStarted,
  glossarySections,
  keyboardShortcuts,
  lifecycleModules,
  shortcutsNote,
  systems,
  workspace,
} from "../../data/mockData";
import Dropdown from "../../util/Dropdown";
import GlobalSearch from "../../util/GlobalSearch";
import ThemeToggle from "../../util/ThemeToggle";
import DevToggle from "../../util/DevToggle";

const ICON = { strokeWidth: 1.75 };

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
  approvals: ClipboardDocumentCheckIcon,
  "sign-out": ArrowRightOnRectangleIcon,
};

const accountMenuTargets = {
  "workspace-settings": "/settings",
  approvals: "/approvals",
};

function useEscape(onClose) {
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === "Escape") onClose();
    };

    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);
}

function HelpDialog({ title, onClose, children }) {
  useEscape(onClose);

  return (
    <div className="fixed inset-0 z-[70] grid place-items-center p-4">
      <div
        className="absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative flex max-h-[min(86dvh,720px)] w-full max-w-[460px] flex-col overflow-hidden rounded-card border border-line bg-surface shadow-xl"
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

function HelpDrawer({ title, onClose, children }) {
  useEscape(onClose);

  return (
    <div className="fixed inset-0 z-[70] flex justify-end">
      <div
        className="absolute inset-0 bg-[rgb(16_24_40/0.44)]"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="relative flex h-full w-full max-w-[440px] flex-col bg-surface shadow-xl"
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
  const { systemId } = useParams();
  const currentSystem = systems.find((item) => item.id === systemId);
  const systemLabel = currentSystem
    ? currentSystem.name
    : workspace.systemLabel;
  const hasSystems = systems.length > 0;

  const systemItems = [
    {
      id: ALL_SYSTEMS,
      label: "All systems",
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
        badge: workspace.regionCode,
        onSelect: () => navigate(`/systems/${system.id}`),
      };
    }),
  ];
  const [accountOpen, setAccountOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const dismissSearch = useCallback(() => setSearchOpen(false), []);
  const [panel, setPanel] = useState(null);
  const accountRef = useRef(null);
  const helpRef = useRef(null);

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
            <span className="shrink-0 text-sm font-semibold text-chrome-text max-[359px]:hidden">
              MetLife
            </span>
            <span aria-hidden="true" className="brand-rule hidden lg:block" />
            <span className="hidden min-w-0 truncate text-sm font-medium text-chrome-text lg:inline">
              AIAE Lead Nurturing
            </span>
          </a>

          {hasSystems && (
            <>
              <div className="chrome-field hidden max-w-[280px] gap-2 py-0 pl-1.5 pr-2 xl:flex">
                <span className="grid h-[22px] w-[22px] shrink-0 place-items-center rounded-xs bg-primary text-xs leading-none font-semibold tracking-[0.02em] text-on-solid">
                  {workspace.regionCode}
                </span>
                <span className="min-w-0 truncate">
                  {workspace.regionName} · {workspace.workspaceName}
                </span>
                <LockClosedIcon
                  className="h-3.5 w-3.5 shrink-0 text-chrome-text-2"
                  aria-hidden="true"
                  {...ICON}
                />
              </div>

              <span className="hidden xl:block">
                <Dropdown
                  ariaLabel="Switch system"
                  selected={systemId ?? ALL_SYSTEMS}
                  width={320}
                  items={systemItems}
                  className="chrome-field max-w-[260px] justify-between gap-2 px-3"
                  label={
                    <span className="flex min-w-0 items-baseline gap-1.5">
                      <span className="shrink-0 text-chrome-text-2">
                        System:
                      </span>
                      <span className="min-w-0 truncate">{systemLabel}</span>
                    </span>
                  }
                />
              </span>
            </>
          )}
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
              <MagnifyingGlassIcon
                className="h-5 w-5"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          )}

          <button
            type="button"
            aria-label="Approvals"
            className="icon-btn icon-btn--chrome"
          >
            <BellIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
          </button>

          <div ref={helpRef} className="relative">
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
                  AIAE · AI-first Adaptive Engineering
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

          <ThemeToggle variant="chrome" />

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
                {currentUser.initials}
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
                    {currentUser.initials}
                  </span>
                  <div className="min-w-0">
                    <p className="text-sm leading-5 font-semibold text-ink">
                      {currentUser.name}
                    </p>
                    <p className="mt-0.5 text-xs leading-4 text-ink-2">
                      {currentUser.role}
                    </p>
                    <p className="mt-1 text-xs leading-4 text-ink-3">
                      {currentUser.department}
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
                          setAccountOpen(false);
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