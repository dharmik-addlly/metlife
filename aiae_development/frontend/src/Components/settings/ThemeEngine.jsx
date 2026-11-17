/* ============================================================================
   themeEngine.js — palettes, token generator, and runtime switcher.

   How it works
   - "default" is your untouched theme.css. Picking it removes every override.
   - Any other theme is generated into a small <style id="aiae-theme"> block that
     redefines the SAME custom properties theme.css already uses (--n-*, --blue-*,
     --ai-*, --bg-*, --chrome-*, ...). No component needs to change.
   - Overrides are scoped to  :root[data-theme="<id>"]  (light) and
     :root[data-theme="<id>"].dark  (dark), so your existing .dark toggle keeps
     working and every theme ships both modes.
   - Each theme is a few seed numbers (hue, saturation, neutral tint, AI hue,
     chrome style). Ramps are solved against WCAG contrast targets, so text and
     filled controls stay at 4.5:1 or better whatever hue is chosen.
   - Status colours (success / warning / danger) are fixed on purpose: they must
     mean the same thing in every theme. MetLife brand tokens (--ml-*) are fixed too.
   ============================================================================ */
import { useSyncExternalStore } from "react";

export const STORAGE_KEY = "aiae.theme";
export const STYLE_ID = "aiae-theme";
export const DEFAULT_ID = "graphite";

/* ------------------------------------------------------------ colour maths */
const clamp = (n, a, b) => Math.min(b, Math.max(a, n));

function hslToRgb(h, s, l) {
  h = ((h % 360) + 360) % 360;
  s = clamp(s, 0, 100) / 100;
  l = clamp(l, 0, 100) / 100;
  const a = s * Math.min(l, 1 - l);
  const f = (n) => {
    const k = (n + h / 30) % 12;
    return l - a * Math.max(-1, Math.min(k - 3, Math.min(9 - k, 1)));
  };
  return [f(0), f(8), f(4)].map((v) => Math.round(v * 255));
}
const toHex = (rgb) =>
  "#" + rgb.map((v) => v.toString(16).padStart(2, "0")).join("");
const fromHex = (hex) =>
  [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
const H = (h, s, l) => toHex(hslToRgb(h, s, l));

export function luminance(hex) {
  const [r, g, b] = fromHex(hex).map((v) => {
    v /= 255;
    return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
export function contrast(a, b) {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}
const rgba = (hex, a) => {
  const [r, g, b] = fromHex(hex);
  return `rgb(${r} ${g} ${b} / ${a})`;
};

/* Find the colour of a given hue/saturation whose contrast against `bg` just
   meets `target`. dir = -1 → darker than bg (lightest passing step),
   dir = +1 → lighter than bg (darkest passing step). */
function solve(h, s, bg, target, dir) {
  let lo = 0;
  let hi = 100;
  for (let i = 0; i < 28; i++) {
    const mid = (lo + hi) / 2;
    const ok = contrast(H(h, s, mid), bg) >= target;
    if (dir < 0) ok ? (lo = mid) : (hi = mid);
    else ok ? (hi = mid) : (lo = mid);
  }
  return H(h, s, dir < 0 ? lo : hi);
}

/* A colour of the given hue/saturation at a target relative luminance. Dark
   surfaces are placed by luminance, not HSL lightness: at equal lightness a blue
   is far darker than a green, which flattens card-on-page contrast in the blue
   themes. */
function lum(h, s, target) {
  let lo = 0;
  let hi = 100;
  for (let i = 0; i < 24; i++) {
    const mid = (lo + hi) / 2;
    luminance(H(h, s, mid)) < target ? (lo = mid) : (hi = mid);
  }
  return H(h, s, (lo + hi) / 2);
}

/* ------------------------------------------------------------ fixed tokens */
const SEMANTIC = {
  light: {
    "success-50": "#e5f5ea",
    "success-200": "#a2d9b4",
    "success-600": "#147a3e",
    "success-700": "#0f6a34",
    "warning-50": "#fff5e0",
    "warning-200": "#f2cc80",
    "warning-500": "#dd9409",
    "warning-600": "#a96e08",
    "warning-700": "#855406",
    "danger-50": "#feecea",
    "danger-200": "#f3b0aa",
    "danger-600": "#d42a1e",
    "danger-700": "#b02015",
    "solid-success": "var(--success-600)",
    "solid-success-edge": "var(--success-700)",
    "solid-danger": "var(--danger-600)",
    "solid-danger-edge": "var(--danger-700)",
  },
  dark: {
    "success-50": "#10301f",
    "success-200": "#1f6b41",
    "success-600": "#3fd489",
    "success-700": "#6fe3a6",
    "warning-50": "#33240a",
    "warning-200": "#64481a",
    "warning-500": "#e8ae42",
    "warning-600": "#f2c06a",
    "warning-700": "#f7d292",
    "danger-50": "#331413",
    "danger-200": "#6b2a27",
    "danger-600": "#fa817b",
    "danger-700": "#fcaaa4",
    "solid-success": "#16804a",
    "solid-success-edge": "#2fb36e",
    "solid-danger": "#d1352b",
    "solid-danger-edge": "#f0675e",
  },
};

/* ------------------------------------------------------------ token builder */
/* Design rules every generated palette follows (the default theme.css follows
   the same ones, so switching theme never changes how the UI is layered):
   - Light: white cards on a tinted page; text steps solved to 6:1 / 8.6:1 / 15:1.
   - Dark: surfaces climb in clear lightness steps (page < canvas < card < sidebar
     < well < raised) so a card always reads as its own plane; body copy sits at
     10:1+ and captions at 7:1+ on the card.
   - Tints that sit ABOVE a surface (selected rows, hover, soft tags) are lighter
     than the card in dark mode, never darker.
   - AI tints take their saturation from the theme's neutrals, so a near-grey
     theme gets a quiet violet, not a loud one.
   - Primary fills hold 4.7:1+ against white text in both modes. */
export function buildTokens(t, mode) {
  const dark = mode === "dark";
  const { h, s, ns, ai } = t;
  /* A theme whose light neutrals are warm paper can give dark mode its own tint
     (`dnh`), so dark surfaces read as deep green or navy, not muddy brown. */
  const nh = dark && t.dnh != null ? t.dnh : t.nh;
  const o = {};
  const set = (k, v) => (o["--" + k] = v);
  const cap = (v) => Math.min(v, 96);
  /* Dark-mode neutral saturation: lightness is low, so it needs more chroma than
     light mode to keep a visible tint. */
  const ds = clamp(ns * 1.4, 8, 36);

  /* Neutral ramp */
  let n;
  if (!dark) {
    n = {
      0: "#ffffff",
      25: H(nh, ns, 98.6),
      50: H(nh, ns, 96.2),
      100: H(nh, ns, 93.2),
      200: H(nh, ns * 0.9, 86),
      300: H(nh, ns * 0.8, 77),
      400: solve(nh, ns * 0.4, "#ffffff", 3.4, -1),
      450: solve(nh, ns * 0.4, "#ffffff", 4.7, -1),
      500: solve(nh, ns * 0.4, "#ffffff", 6.3, -1),
      600: solve(nh, ns * 0.42, "#ffffff", 8.6, -1),
      700: H(nh, ns * 0.42, 24),
      800: H(nh, ns * 0.45, 15.5),
      900: H(nh, ns * 0.5, 9.5),
    };
  } else {
    const card = lum(nh, ds, 0.0165);
    n = {
      0: lum(nh, ds, 0.0055),
      25: card,
      50: lum(nh, ds, 0.0235),
      100: lum(nh, ds, 0.034),
      200: lum(nh, ds, 0.075),
      300: lum(nh, ds * 0.95, 0.135),
      400: solve(nh, ds * 0.5, card, 3.6, 1),
      450: solve(nh, ds * 0.5, card, 5.0, 1),
      500: solve(nh, ds * 0.5, card, 7.7, 1),
      600: solve(nh, ds * 0.5, card, 10, 1),
      700: H(nh, ds * 0.5, 88),
      800: H(nh, ds * 0.5, 93),
      900: H(nh, ds * 0.45, 97.5),
    };
  }
  Object.entries(n).forEach(([k, v]) => set("n-" + k, v));

  /* Primary ramp (kept under the existing --blue-* names) */
  let b;
  if (!dark) {
    const ts = cap(s);
    b = {
      25: H(h, ts, 98),
      50: H(h, ts, 95.4),
      100: H(h, ts, 90.5),
      200: H(h, ts, 82.5),
      300: H(h, ts, 70),
      500: solve(h, s, "#ffffff", 4.6, -1),
      600: solve(h, s, "#ffffff", 6.1, -1),
      700: solve(h, s, "#ffffff", 7.7, -1),
      800: solve(h, s, "#ffffff", 9.9, -1),
      900: solve(h, s, "#ffffff", 12.5, -1),
    };
  } else {
    const card = n[25];
    const ts = Math.min(s * 0.62, 62);
    b = {
      25: lum(h, ts, 0.026),
      50: lum(h, ts, 0.036),
      100: lum(h, ts, 0.056),
      200: lum(h, ts, 0.1),
      300: H(h, s * 0.7, 55),
      500: solve(h, s * 0.92, card, 5.8, 1),
      600: solve(h, s * 0.92, card, 7.6, 1),
      700: solve(h, s * 0.92, card, 9.6, 1),
      800: solve(h, s * 0.92, card, 12.2, 1),
      900: solve(h, s * 0.92, card, 15, 1),
    };
  }
  Object.entries(b).forEach(([k, v]) => set("blue-" + k, v));

  /* AI ramp (the "AI proposes" colour; each theme picks a hue that stays
     clearly different from its primary) */
  let a;
  if (!dark) {
    a = {
      25: H(ai, 100, 98.4),
      50: H(ai, 100, 96),
      100: H(ai, 90, 92.6),
      200: H(ai, 90, 86.5),
      500: solve(ai, 70, "#ffffff", 4.5, -1),
      600: solve(ai, 62, "#ffffff", 6.1, -1),
      700: solve(ai, 58, "#ffffff", 7.7, -1),
    };
  } else {
    const card = n[25];
    const as = clamp(26 + ds * 0.4, 30, 44);
    a = {
      25: lum(ai, as, 0.015),
      50: lum(ai, as, 0.02),
      100: lum(ai, as, 0.033),
      200: lum(ai, as, 0.07),
      500: solve(ai, 85, card, 6.4, 1),
      600: solve(ai, 85, card, 8.2, 1),
      700: solve(ai, 85, card, 10.4, 1),
    };
  }
  Object.entries(a).forEach(([k, v]) => set("ai-" + k, v));

  /* Status colours (fixed) */
  Object.entries(SEMANTIC[mode]).forEach(([k, v]) => set(k, v));
  set("solid-ai", dark ? solve(ai, 58, "#ffffff", 5.4, -1) : "var(--ai-600)");
  set("solid-ai-edge", dark ? "var(--ai-500)" : "var(--ai-700)");

  /* Roles. Dark steps text one notch brighter than light does, because light
     type on a dark ground reads thinner than its contrast ratio suggests. */
  set("text", "var(--n-900)");
  set("text-2", dark ? "var(--n-700)" : "var(--n-600)");
  set("text-3", dark ? "var(--n-600)" : "var(--n-500)");
  set("text-disabled", "var(--n-400)");
  set("text-on-solid", "#ffffff");
  set("bg-surface", dark ? "var(--n-25)" : "var(--n-0)");
  set("bg-raised", dark ? lum(nh, ds, 0.034) : "var(--n-0)");
  set("bg-subtle", "var(--n-100)");
  set("bg-sidebar", dark ? "var(--n-50)" : "var(--n-25)");
  set("bg-canvas", dark ? lum(nh, ds, 0.0095) : "var(--n-50)");
  set("bg-page", dark ? lum(nh, ds * 0.9, 0.0042) : H(nh, ns * 0.85, 91.2));
  set("border", "var(--n-200)");
  set("border-strong", "var(--n-300)");
  set("border-input", "var(--n-450)");

  if (!dark) {
    /* Filled buttons sit at 5.4:1 against white text (a livelier fill than the
       7.7:1 text step), then deepen on hover and press. */
    set("primary", solve(h, s, "#ffffff", 5.4, -1));
    set("primary-ink", "var(--blue-700)");
    set("primary-hover", "var(--blue-700)");
    set("primary-active", "var(--blue-800)");
    set("link", "var(--blue-600)");
    set("focus", "var(--blue-600)");
  } else {
    set("primary", solve(h, s * 0.9, "#ffffff", 5.2, -1));
    set("primary-ink", "var(--blue-700)");
    set("primary-hover", solve(h, s * 0.9, "#ffffff", 6.6, -1));
    set("primary-active", solve(h, s * 0.9, "#ffffff", 8, -1));
    set("link", "var(--blue-700)");
    set("focus", "var(--blue-600)");
  }
  /* The primary button's drop shadow takes the theme's own hue. */
  const shadowBase = dark ? solve(h, s * 0.9, "#ffffff", 8.5, -1) : b[900];
  set("primary-shadow", rgba(shadowBase, 0.3));
  set("primary-shadow-hover", rgba(shadowBase, 0.34));

  /* Chrome (top bar). The bar only goes dark in dark mode — a palette change
     never darkens it in light mode. */
  const deepBar = dark;
  if (!deepBar) {
    set("chrome-bg", "var(--n-0)");
    set("chrome-bg-2", "var(--n-0)");
    set("chrome-text", "var(--n-900)");
    set("chrome-text-2", "var(--n-600)");
    set("chrome-line", "rgb(16 24 40 / 0.12)");
    set("chrome-line-hover", "rgb(16 24 40 / 0.22)");
    set("chrome-rule", "var(--n-300)");
    set("chrome-ring", "rgb(255 255 255 / 0.9)");
    set("chrome-fill", "rgb(16 24 40 / 0.05)");
    set("chrome-fill-hover", "rgb(16 24 40 / 0.09)");
    set("chrome-bar", "rgb(255 255 255 / 0.88)");
    set("chrome-bar-blur", "saturate(180%) blur(14px)");
    set("chrome-shadow", "0 1px 0 rgb(16 24 40 / 0.05)");
    set("chrome-focus", "var(--blue-600)");
  } else {
    const cs = dark ? Math.min(ds * 1.1, 56) : Math.min(s * 0.7, 70);
    const ch = dark ? nh : h;
    const bg = dark ? lum(ch, cs, 0.0014) : H(ch, cs, 13);
    const bg2 = dark ? lum(ch, cs, 0.0045) : H(ch, cs, 17);
    set("chrome-bg", bg);
    set("chrome-bg-2", bg2);
    set("chrome-text", H(ch, 30, 95));
    set("chrome-text-2", solve(ch, 30, bg, 8.5, 1));
    set("chrome-line", "rgb(255 255 255 / 0.16)");
    set("chrome-line-hover", "rgb(255 255 255 / 0.3)");
    set("chrome-rule", "rgb(255 255 255 / 0.34)");
    set("chrome-ring", "rgb(255 255 255 / 0.22)");
    set("chrome-fill", "rgb(255 255 255 / 0.08)");
    set("chrome-fill-hover", "rgb(255 255 255 / 0.14)");
    set(
      "chrome-bar",
      "linear-gradient(180deg, var(--chrome-bg-2) 0%, var(--chrome-bg) 100%)",
    );
    set("chrome-bar-blur", "none");
    set(
      "chrome-shadow",
      "0 1px 0 rgb(0 0 0 / 0.3), 0 4px 16px -6px rgb(0 0 0 / 0.4)",
    );
    set("chrome-focus", solve(h, 90, bg, 7, 1));
  }

  /* App-bar thread: the theme's primary into its AI accent. */
  set("thread-a", "var(--blue-500)");
  set("thread-b", "var(--ai-500)");

  /* Sign-in brand panel, retinted to the theme's primary hue. */
  const hs = Math.min(s * 0.85, 80);
  const [y1, y2, y3] = dark ? [0.005, 0.02, 0.05] : [0.014, 0.04, 0.09];
  set(
    "hero-bg",
    `radial-gradient(120% 90% at 100% 0%, ${rgba(lum(h, s, 0.16), 0.5)} 0%, ${rgba(lum(h, s, 0.16), 0)} 60%), ` +
      `linear-gradient(160deg, ${lum(h, hs * 0.8, y1)} 0%, ${lum(h, hs, y2)} 55%, ${lum(h, hs, y3)} 100%)`,
  );

  /* Elevation */
  if (!dark) {
    const sh = H(nh, 55, 15);
    set("sh-xs", `0 1px 2px ${rgba(sh, 0.06)}`);
    set("sh-sm", `0 1px 3px ${rgba(sh, 0.09)}, 0 1px 2px ${rgba(sh, 0.05)}`);
    set(
      "sh-md",
      `0 6px 14px -4px ${rgba(sh, 0.12)}, 0 2px 6px -2px ${rgba(sh, 0.07)}`,
    );
    set(
      "sh-lg",
      `0 16px 32px -8px ${rgba(sh, 0.18)}, 0 6px 12px -6px ${rgba(sh, 0.09)}`,
    );
    set("sh-xl", `0 28px 64px -12px ${rgba(sh, 0.28)}`);
    set("edge", "inset 0 0 0 1px rgb(16 24 40 / 0.07)");
    set("input-focus", `0 0 0 3px ${rgba(b[600], 0.22)}`);
    set("avatar-bg", "var(--blue-100)");
    set("avatar-ink", "var(--blue-800)");
    set("avatar-ring", rgba(sh, 0.08));
  } else {
    set(
      "sh-xs",
      "0 1px 2px rgb(0 0 0 / 0.45), inset 0 1px 0 rgb(255 255 255 / 0.04)",
    );
    set(
      "sh-sm",
      "0 1px 3px rgb(0 0 0 / 0.55), 0 1px 2px rgb(0 0 0 / 0.35), inset 0 1px 0 rgb(255 255 255 / 0.05)",
    );
    set(
      "sh-md",
      "0 6px 14px -4px rgb(0 0 0 / 0.6), 0 2px 6px -2px rgb(0 0 0 / 0.4)",
    );
    set(
      "sh-lg",
      "0 16px 32px -8px rgb(0 0 0 / 0.65), 0 6px 12px -6px rgb(0 0 0 / 0.45)",
    );
    set("sh-xl", "0 28px 64px -12px rgb(0 0 0 / 0.75)");
    set("edge", "inset 0 0 0 1px rgb(255 255 255 / 0.08)");
    set("input-focus", `0 0 0 3px ${rgba(b[600], 0.35)}`);
    set("avatar-bg", "var(--blue-200)");
    set("avatar-ink", "var(--blue-900)");
    set("avatar-ring", "rgb(255 255 255 / 0.12)");
  }
  return o;
}

/* ------------------------------------------------------------ themes */
/* h/s: primary hue + saturation · nh/ns: neutral tint (dnh: optional dark-mode
   neutral hue) · ai: AI hue ·
   chrome: kept for the record — the top bar is light in light mode for every
   palette and only turns dark in dark mode.
   Hues are chosen to stay clear of the status colours: green 142 (success),
   amber 38 (warning), red 4 (danger). */
export const THEMES = [
  {
    id: DEFAULT_ID,
    isDefault: true,
    name: "Graphite",
    tagline: "Neutral greys with one restrained steel-blue accent.",
    family: "neutral",
    h: 212,
    s: 52,
    nh: 220,
    ns: 6,
    ai: 250,
  },
  {
    id: "azure",
    name: "Slate and azure",
    tagline: "The current MetLife look. Cool slate with azure actions.",
    family: "cool",
    isDefault: false,
    /* exact values from theme.css, used only for the preview card */
    preview: {
      light: {
        "--bg-page": "#e9edf3",
        "--chrome-bg": "#ffffff",
        "--chrome-text": "#16202b",
        "--bg-sidebar": "#fbfcfd",
        "--bg-canvas": "#fbfcfd",
        "--bg-surface": "#ffffff",
        "--border": "#d2d9e4",
        "--border-strong": "#b7c2d2",
        "--text": "#16202b",
        "--text-2": "#435062",
        "--primary": "#0b57ae",
        "--blue-50": "#e9f2fd",
        "--primary-ink": "#0b57ae",
        "--ai-600": "#6e56cf",
        "--ai-50": "#f5f2fe",
        "--success-600": "#177f43",
        "--success-50": "#e7f6ec",
        "--warning-600": "#b5760a",
        "--warning-50": "#fff6e5",
      },
      dark: {
        "--bg-page": "#0a111c",
        "--chrome-bg": "#050a12",
        "--chrome-text": "#e6edf7",
        "--bg-sidebar": "#1c2c43",
        "--bg-canvas": "#172438",
        "--bg-surface": "#172438",
        "--border": "#384f70",
        "--border-strong": "#4f698d",
        "--text": "#f8fafd",
        "--text-2": "#d9e2ee",
        "--primary": "#1a72d4",
        "--blue-50": "#1d3658",
        "--primary-ink": "#96c6fb",
        "--ai-600": "#b3a3f8",
        "--ai-50": "#1e1e41",
        "--success-600": "#34c77b",
        "--success-50": "#10301f",
        "--warning-600": "#f0bc5e",
        "--warning-50": "#33240a",
      },
    },
  },
  {
    id: "ocean-teal",
    name: "Ocean teal",
    tagline: "Seafoam surfaces, teal actions and a deep-sea dark mode.",
    family: "cool",
    h: 190,
    s: 88,
    nh: 198,
    ns: 28,
    ai: 262,
  },
  {
    id: "evergreen",
    name: "Evergreen",
    tagline: "Deep pine green on warm linen surfaces.",
    family: "cool",
    h: 156,
    s: 56,
    nh: 44,
    dnh: 160,
    ns: 20,
    ai: 214,
  },
  {
    id: "pistachio",
    name: "Pistachio",
    tagline: "Fresh, airy sage-green with soft stone neutrals.",
    family: "cool",
    h: 92,
    s: 46,
    nh: 96,
    ns: 16,
    ai: 210,
  },
  {
    id: "champagne",
    name: "Champagne",
    tagline: "Polished brass on warm cream, with a roast dark mode.",
    family: "warm",
    h: 44,
    s: 58,
    nh: 46,
    ns: 22,
    ai: 210,
  },
  {
    id: "copper-navy",
    name: "Copper and navy",
    tagline: "Deep navy surfaces lit by a warm copper accent.",
    family: "cool",
    h: 24,
    s: 78,
    nh: 220,
    ns: 34,
    ai: 198,
  },
  {
    id: "denim",
    name: "Denim",
    tagline: "Warm paper surfaces with a classic indigo-denim accent.",
    family: "cool",
    h: 214,
    s: 52,
    nh: 40,
    dnh: 218,
    ns: 16,
    ai: 176,
  },
  {
    id: "terracotta",
    name: "Terracotta",
    tagline: "Warm clay neutrals and a burnt-orange accent.",
    family: "warm",
    h: 20,
    s: 70,
    nh: 30,
    ns: 24,
    ai: 262,
  },
  {
    id: "mocha",
    name: "Mocha",
    tagline: "Soft warm greys with a quiet cocoa accent.",
    family: "warm",
    h: 24,
    s: 42,
    nh: 28,
    ns: 12,
    ai: 262,
  },
  {
    id: "merlot",
    name: "Merlot",
    tagline: "Deep wine red with soft rosewood neutrals.",
    family: "warm",
    h: 346,
    s: 60,
    nh: 350,
    ns: 16,
    ai: 214,
  },
  {
    id: "berry-plum",
    name: "Berry plum",
    tagline: "Plum-tinted surfaces with a rich magenta accent.",
    family: "warm",
    h: 320,
    s: 62,
    nh: 322,
    ns: 18,
    ai: 262,
  },
  {
    id: "storm",
    name: "Storm",
    tagline: "Cool blue-greys with a muted teal accent.",
    family: "neutral",
    h: 196,
    s: 36,
    nh: 200,
    ns: 9,
    ai: 252,
  },
];
export const THEME_MAP = Object.fromEntries(THEMES.map((t) => [t.id, t]));

/* ------------------------------------------------------------ css output */
const decl = (map) =>
  Object.entries(map)
    .map(([k, v]) => `${k}:${v}`)
    .join(";");
const cssCache = {};

export function themeCss(t) {
  // Azure is the existing base CSS; Graphite is the selected default palette.
  if (t.id === "azure") return "";
  if (cssCache[t.id]) return cssCache[t.id];
  const sel = `:root[data-theme="${t.id}"]`;
  const light = buildTokens(t, "light");
  const dark = buildTokens(t, "dark");
  return (cssCache[t.id] =
    `${sel}{color-scheme:light;${decl(light)}}\n` +
    `${sel}.dark,${sel} .dark{color-scheme:dark;${decl(dark)}}`);
}

/* Resolved colours for the preview card (follows var() chains in a token map). */
export function previewColors(t, mode) {
  // Only Azure has hard-coded preview colors; Graphite and other palettes
  // must resolve from their generated tokens, even if marked as the default.
  const map = t.preview?.[mode] ?? buildTokens(t, mode);
  const get = (k) => {
    let v = map[k];
    for (
      let i = 0;
      i < 6 && typeof v === "string" && v.startsWith("var(--");
      i++
    ) {
      v = map["--" + v.slice(6, -1)];
    }
    return v;
  };
  return {
    page: get("--bg-page"),
    chrome: get("--chrome-bg"),
    chromeText: get("--chrome-text"),
    side: get("--bg-sidebar"),
    canvas: get("--bg-canvas"),
    card: get("--bg-surface"),
    border: get("--border"),
    borderStrong: get("--border-strong"),
    text: get("--text"),
    text2: get("--text-2"),
    primary: get("--primary"),
    primarySoft: get("--blue-50"),
    ink: get("--primary-ink"),
    ai: get("--ai-600"),
    aiSoft: get("--ai-50"),
    ok: get("--success-600"),
    okSoft: get("--success-50"),
    warn: get("--warning-600"),
    warnSoft: get("--warning-50"),
  };
}

/* ------------------------------------------------------------ runtime */
export function applyTheme(id) {
  if (typeof document === "undefined") return;
  const t = THEME_MAP[id] || THEME_MAP[DEFAULT_ID];
  const root = document.documentElement;
  let el = document.getElementById(STYLE_ID);
  if (t.id === "azure") {
    root.removeAttribute("data-theme");
    if (el) el.remove();
    return;
  }
  if (!el) {
    el = document.createElement("style");
    el.id = STYLE_ID;
    document.head.appendChild(el);
  }
  el.textContent = themeCss(t);
  root.setAttribute("data-theme", t.id);
}

function readStored() {
  try {
    const v = localStorage.getItem(STORAGE_KEY);
    return THEME_MAP[v] ? v : DEFAULT_ID;
  } catch {
    return DEFAULT_ID;
  }
}

let current = DEFAULT_ID;
const listeners = new Set();
const emit = () => listeners.forEach((l) => l());

export function getThemeId() {
  return current;
}
export function setTheme(id) {
  current = THEME_MAP[id] ? id : DEFAULT_ID;
  try {
    if (current === DEFAULT_ID) localStorage.removeItem(STORAGE_KEY);
    else localStorage.setItem(STORAGE_KEY, current);
  } catch {
    /* private mode: still applies for this session */
  }
  applyTheme(current);
  emit();
}
/* Call once, before React renders, so the saved theme paints on first frame. */
export function initTheme() {
  current = readStored();
  applyTheme(current);
  if (typeof window !== "undefined") {
    window.addEventListener("storage", (e) => {
      if (e.key === STORAGE_KEY || e.key === null) {
        current = readStored();
        applyTheme(current);
        emit();
      }
    });
  }
}
const subscribe = (l) => (listeners.add(l), () => listeners.delete(l));
export function useTheme() {
  const id = useSyncExternalStore(subscribe, getThemeId, () => DEFAULT_ID);
  return [THEME_MAP[id], setTheme];
}
