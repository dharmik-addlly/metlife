/* Graphite palette tokens, shared by light and dark appearance modes.
   Color generation preserves the existing Graphite values and contrast targets.
   Palette selection is intentionally unavailable. */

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
    "success-50": "#28382f",
    "success-200": "#526f5d",
    "success-600": "#94bda3",
    "success-700": "#adccb8",
    "warning-50": "#3a3226",
    "warning-200": "#79633e",
    "warning-500": "#c7a56c",
    "warning-600": "#dbc08e",
    "warning-700": "#e4cea7",
    "danger-50": "#402c2d",
    "danger-200": "#805451",
    "danger-600": "#d8918b",
    "danger-700": "#e5ada7",
    "solid-success": "#3c6b50",
    "solid-success-edge": "#6b957b",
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
     8:1+ and captions at 6:1+ on the card.
   - Tints that sit ABOVE a surface (selected rows, hover, soft tags) are lighter
     than the card in dark mode, never darker.
   - AI controls share the primary palette rather than a separate accent hue.
   - Primary fills hold 4.7:1+ against white text in both modes. */
export function buildTokens(t, mode) {
  const dark = mode === "dark";
  const { h, s, ns } = t;
  /* A theme whose light neutrals are warm paper can give dark mode its own tint
     (`dnh`), so dark surfaces read as deep green or navy, not muddy brown. */
  const nh = dark && t.dnh != null ? t.dnh : t.nh;
  const o = {};
  const set = (k, v) => (o["--" + k] = v);
  const cap = (v) => Math.min(v, 96);
  /* Keep the preset tint in dark mode without colouring every surface. */
  const ds = clamp(ns * 0.8, 3, 20);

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
    const card = lum(nh, ds, 0.026);
    n = {
      0: lum(nh, ds, 0.011),
      25: card,
      50: lum(nh, ds, 0.034),
      100: lum(nh, ds, 0.045),
      200: lum(nh, ds, 0.075),
      300: lum(nh, ds * 0.95, 0.135),
      400: solve(nh, ds * 0.5, card, 3.6, 1),
      450: solve(nh, ds * 0.5, card, 5.0, 1),
      500: solve(nh, ds * 0.5, card, 6.3, 1),
      600: solve(nh, ds * 0.5, card, 8, 1),
      700: H(nh, ds * 0.5, 84),
      800: H(nh, ds * 0.5, 90),
      900: H(nh, ds * 0.45, 94.5),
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
    const ts = Math.min(s * 0.45, 40);
    b = {
      25: lum(h, ts, 0.032),
      50: lum(h, ts, 0.045),
      100: lum(h, ts, 0.065),
      200: lum(h, ts, 0.1),
      300: solve(h, Math.min(s * 0.6, 48), card, 3.6, 1),
      500: solve(h, Math.min(s * 0.65, 52), card, 5.2, 1),
      600: solve(h, Math.min(s * 0.65, 52), card, 6.6, 1),
      700: solve(h, Math.min(s * 0.65, 52), card, 8.2, 1),
      800: solve(h, Math.min(s * 0.65, 52), card, 10.2, 1),
      900: solve(h, Math.min(s * 0.65, 52), card, 12, 1),
    };
  }
  Object.entries(b).forEach(([k, v]) => set("blue-" + k, v));

  /* Keep existing component token names on the same primary palette. */
  [25, 50, 100, 200, 500, 600, 700].forEach((step) =>
    set("ai-" + step, `var(--blue-${step})`),
  );

  /* Status colours (fixed) */
  Object.entries(SEMANTIC[mode]).forEach(([k, v]) => set(k, v));
  set("solid-ai", "var(--primary)");
  set("solid-ai-edge", "var(--primary-active)");

  /* Roles. Dark steps text one notch brighter than light does, because light
     type on a dark ground reads thinner than its contrast ratio suggests. */
  set("text", "var(--n-900)");
  set("text-2", dark ? "var(--n-700)" : "var(--n-600)");
  set("text-3", dark ? "var(--n-600)" : "var(--n-500)");
  set("text-disabled", "var(--n-400)");
  set("text-on-solid", "#ffffff");
  set("bg-surface", dark ? "var(--n-25)" : "var(--n-0)");
  set("bg-raised", dark ? lum(nh, ds, 0.045) : "var(--n-0)");
  set("bg-subtle", "var(--n-100)");
  set("bg-sidebar", dark ? "var(--n-50)" : "var(--n-25)");
  set("bg-canvas", dark ? lum(nh, ds, 0.017) : "var(--n-50)");
  set("bg-page", dark ? lum(nh, ds * 0.9, 0.011) : H(nh, ns * 0.85, 91.2));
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
    const bg = dark ? lum(ch, cs, 0.015) : H(ch, cs, 13);
    const bg2 = dark ? lum(ch, cs, 0.022) : H(ch, cs, 17);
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
    set("input-focus", `0 0 0 3px ${rgba(b[600], 0.2)}`);
    set("avatar-bg", "var(--blue-200)");
    set("avatar-ink", "var(--blue-900)");
    set("avatar-ring", "rgb(255 255 255 / 0.12)");
  }
  return o;
}

/* Graphite is the only application palette. Appearance can still be light/dark. */
const graphite = { id: "graphite", h: 212, s: 52, nh: 220, ns: 6 };
const decl = (map) => Object.entries(map).map(([key, value]) => `${key}:${value}`).join(";");

/* Apply before React renders so an old palette preference cannot flash on load. */
export function initTheme() {
  if (typeof document === "undefined") return;
  const selector = ':root[data-theme="graphite"]';
  let style = document.getElementById("aiae-theme");
  if (!style) {
    style = document.createElement("style");
    style.id = "aiae-theme";
    document.head.appendChild(style);
  }
  style.textContent = `${selector}{color-scheme:light;${decl(buildTokens(graphite, "light"))}}\n` +
    `${selector}.dark,${selector} .dark{color-scheme:dark;${decl(buildTokens(graphite, "dark"))}}`;
  document.documentElement.setAttribute("data-theme", "graphite");
  try {
    localStorage.removeItem("aiae.theme");
  } catch {
    // Graphite still applies when browser storage is unavailable.
  }
}
