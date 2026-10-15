/* ============================================================================
   ThemePanel.jsx — workspace theme picker.

   Drop it into the "Theme" tab of Workspace settings:

       import ThemePanel from "./ThemePanel";
       {tab === "theme" && <ThemePanel />}

   Needs themeEngine.js next to it, and initTheme() called once in main.jsx.
   Styling uses only your existing utilities and shared classes (.card, .tag,
   .btn, .eyebrow), so the panel itself re-colours with whichever theme is active.
   ============================================================================ */
import { useEffect, useMemo, useState } from "react";
import { THEMES, DEFAULT_ID, previewColors, useTheme } from "./ThemeEngine";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "cool", label: "Cool" },
  { id: "warm", label: "Warm" },
  { id: "neutral", label: "Neutral" },
];

/* True while the app is in dark mode (watches the .dark class your toggle sets). */
function useIsDark() {
  const read = () =>
    typeof document !== "undefined" &&
    (document.documentElement.classList.contains("dark") ||
      document.body.classList.contains("dark"));
  const [dark, setDark] = useState(read);
  useEffect(() => {
    const obs = new MutationObserver(() => setDark(read()));
    obs.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });
    obs.observe(document.body, {
      attributes: true,
      attributeFilter: ["class"],
    });
    return () => obs.disconnect();
  }, []);
  return dark;
}

/* A small stand-in for the app: top bar, sidebar with an active item, and a card
   holding a heading, copy, status tags, a primary button and a quiet one. Drawn
   from resolved colours so each card previews its own palette whatever theme is
   active. */
function MiniApp({ c, label }) {
  const bar = (w, color, h = 3, o = 1) => (
    <span
      className="block rounded-full"
      style={{ width: w, height: h, background: color, opacity: o }}
    />
  );
  const tag = (soft, edge) => (
    <span
      className="block h-[8px] w-[17px] rounded-full"
      style={{ background: soft, boxShadow: `inset 0 0 0 1px ${edge}` }}
    />
  );
  return (
    <div
      className="relative flex h-full min-w-0 flex-1 flex-col"
      style={{ background: c.page }}
    >
      <div
        className="flex h-[16px] items-center gap-1 px-1.5"
        style={{ background: c.chrome, borderBottom: `1px solid ${c.border}` }}
      >
        <span
          className="block h-[7px] w-[7px] rounded-[2px]"
          style={{ background: "var(--ml-blue)" }}
        />
        {bar(24, c.chromeText, 3)}
        <span
          className="ml-auto block h-[8px] w-[8px] rounded-full"
          style={{ background: c.primary }}
        />
      </div>
      <div className="flex min-h-0 flex-1">
        <div
          className="flex w-[25%] flex-col gap-[6px] p-1.5"
          style={{ background: c.side, borderRight: `1px solid ${c.border}` }}
        >
          <div
            className="rounded-[3px] px-1 py-[3px]"
            style={{ background: c.primarySoft }}
          >
            {bar("72%", c.ink, 3)}
          </div>
          {bar("82%", c.text2, 3, 0.8)}
          {bar("62%", c.text2, 3, 0.8)}
          {bar("74%", c.text2, 3, 0.8)}
        </div>
        <div
          className="flex min-w-0 flex-1 flex-col p-1.5"
          style={{ background: c.canvas }}
        >
          <div
            className="flex flex-1 flex-col gap-[5px] rounded-[4px] p-1.5"
            style={{
              background: c.card,
              border: `1px solid ${c.border}`,
              boxShadow: "0 1px 2px rgb(0 0 0 / 0.08)",
            }}
          >
            {bar(30, c.ink, 2)}
            {bar("76%", c.text, 5)}
            {bar("94%", c.text2, 3, 0.9)}
            {bar("70%", c.text2, 3, 0.9)}
            <div className="flex gap-[3px]">
              {tag(c.warnSoft, c.warn)}
              {tag(c.aiSoft, c.ai)}
              {tag(c.okSoft, c.ok)}
            </div>
            <div className="mt-auto flex gap-[4px]">
              <span
                className="grid h-[11px] w-[30px] place-items-center rounded-[3px]"
                style={{ background: c.primary }}
              >
                {bar(14, "#fff", 2)}
              </span>
              <span
                className="grid h-[11px] w-[24px] place-items-center rounded-[3px]"
                style={{ boxShadow: `inset 0 0 0 1px ${c.borderStrong}` }}
              >
                {bar(10, c.text, 2, 0.8)}
              </span>
            </div>
          </div>
        </div>
      </div>
      <span
        className="absolute bottom-1 right-1.5 text-[10px] font-semibold leading-none"
        style={{ color: c.text2 }}
      >
        {label}
      </span>
    </div>
  );
}

function Check() {
  return (
    <svg
      viewBox="0 0 20 20"
      width="18"
      height="18"
      aria-hidden="true"
      className="shrink-0"
    >
      <circle cx="10" cy="10" r="10" fill="currentColor" />
      <path
        d="M5.8 10.4l2.8 2.8 5.6-6"
        fill="none"
        stroke="var(--text-on-solid)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function Swatch({ hex, name }) {
  return (
    <span
      title={name}
      className="block h-[18px] w-[18px] rounded-full"
      style={{
        background: hex,
        boxShadow:
          "inset 0 0 0 1px rgb(128 128 128 / 0.4), 0 0 0 2px var(--bg-surface)",
      }}
    />
  );
}

function ThemeCard({ theme, selected, onSelect }) {
  const light = useMemo(() => previewColors(theme, "light"), [theme]);
  const dark = useMemo(() => previewColors(theme, "dark"), [theme]);
  const id = `theme-${theme.id}`;

  return (
    <label htmlFor={id} className="group relative block h-full cursor-pointer">
      <input
        id={id}
        type="radio"
        name="workspace-theme"
        value={theme.id}
        checked={selected}
        onChange={() => onSelect(theme.id)}
        className="peer sr-only"
      />
      <div
        className="card flex h-full flex-col overflow-hidden transition-[border-color,box-shadow,transform] duration-[140ms]
                   group-hover:border-line-strong group-hover:shadow-md
                   peer-checked:border-primary peer-checked:ring-2 peer-checked:ring-primary/35
                   peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus"
      >
        <div
          aria-hidden="true"
          className="flex h-[148px] overflow-hidden border-b border-line"
        >
          <MiniApp c={light} label="Light" />
          <span className="block w-px shrink-0 bg-line" />
          <MiniApp c={dark} label="Dark" />
        </div>

        <div className="flex flex-1 items-start justify-between gap-3 p-4">
          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[0.9375rem] leading-5 font-semibold tracking-[-0.01em] text-ink">
                {theme.name}
              </span>
              {theme.isDefault && (
                <span className="tag" data-tone="info">
                  Default
                </span>
              )}
            </div>
            <p className="mt-1 text-[0.8125rem] leading-[18px] text-ink-2">
              {theme.tagline}
            </p>
            <div
              className="mt-auto flex items-center gap-2 pt-3"
              aria-hidden="true"
            >
              <Swatch hex={light.primary} name="Primary (light)" />
              <Swatch hex={dark.primary} name="Primary (dark)" />
              <Swatch hex={light.ai} name="AI accent" />
              <span className="mx-0.5 h-3.5 w-px bg-line-strong" />
              <Swatch hex={light.page} name="Light surface" />
              <Swatch hex={dark.page} name="Dark surface" />
            </div>
          </div>
          <span
            className={
              selected
                ? "mt-0.5 text-primary-ink"
                : "mt-0.5 text-line-strong group-hover:text-ink-3"
            }
          >
            {selected ? <Check /> : <Ring />}
          </span>
        </div>
      </div>
    </label>
  );
}

function Ring() {
  return (
    <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
      <circle
        cx="10"
        cy="10"
        r="9"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.75"
      />
    </svg>
  );
}

export default function ThemePanel({ onChange }) {
  const [theme, setTheme] = useTheme();
  const isDark = useIsDark();
  const [filter, setFilter] = useState("all");

  const visible = THEMES.filter(
    (t) => filter === "all" || t.isDefault || t.family === filter,
  );

  const choose = (id) => {
    setTheme(id);
    onChange?.(id); // optional: persist to your backend per workspace/user
  };

  return (
    <section aria-labelledby="theme-heading" className="space-y-5 pb-10">
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="max-w-[64ch]">
          <h2 id="theme-heading" className="card__title">
            Theme
          </h2>
          <p className="mt-1 text-[0.875rem] leading-[22px] text-ink-2">
            Choose a colour palette for the whole workspace. Every theme has a
            light and a dark version and follows the light/dark switch in the
            top bar. Status colours and the MetLife mark never change, so
            approved, warning and rejected always mean the same thing.
          </p>
        </div>
        <span className="tag" data-tone="info">
          Currently in {isDark ? "dark" : "light"} mode
        </span>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="group"
          aria-label="Filter themes"
          className="flex flex-wrap gap-1.5"
        >
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              aria-pressed={filter === f.id}
              onClick={() => setFilter(f.id)}
              className={`btn btn--sm ${filter === f.id ? "btn--primary" : "btn--secondary"}`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <button
          type="button"
          className="btn btn--secondary btn--sm"
          onClick={() => choose(DEFAULT_ID)}
          disabled={theme.id === DEFAULT_ID}
        >
          Reset to default
        </button>
      </div>

      <div
        role="radiogroup"
        aria-label="Theme"
        className="grid gap-4 sm:grid-cols-2 2xl:grid-cols-3"
      >
        {visible.map((t) => (
          <ThemeCard
            key={t.id}
            theme={t}
            selected={t.id === theme.id}
            onSelect={choose}
          />
        ))}
      </div>

      <p
        className="text-[0.8125rem] text-ink-3"
        role="status"
        aria-live="polite"
      >
        Applied: {theme.name}. Saved on this device.
      </p>
    </section>
  );
}
