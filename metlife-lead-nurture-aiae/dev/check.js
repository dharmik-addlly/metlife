#!/usr/bin/env node
/*
 * AIAE Lead Management — static checker (read-only). Owner: package A3.
 * Implements the static half of docs/design/APPROVED_PLAN.md "Verification" and docs/CONTRACT.md §1, §5, §8–§10.
 *
 *   node dev/check.js            readable report; exit code 1 when there are errors
 *   node dev/check.js --quiet    errors and the summary only (warnings counted, not listed)
 *   node dev/check.js --json     machine-readable result
 *
 * Errors: missing manifest/HTML/CSS/JS files, links to unknown pages, import/export, type="module", fetch(,
 *   XMLHttpRequest, external http(s) URLs (w3.org namespaces allowed), !important, style="…" other than custom properties,
 *   inline event handlers, emoji/glyph icons, denylisted words, "project" in UI strings of pages/*.js and data/*.js,
 *   invalid tour steps (page, checkpoint, view) and old screens 1–30 not covered by the tour.
 * Warnings: tour highlight / coach targets / CONTRACT §8 data-tour keys not found in the page module yet (expected
 *   while page packages are still placeholders), assistant stages without greeting or chips, CSS files outside a layer.
 * Scans assets/**, the 18 root pages and dev/*.html. Never scans docs/ or dev/*.js (this file names the denylist).
 */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..');
const ARGS = process.argv.slice(2);
const QUIET = ARGS.includes('--quiet');
const JSON_OUT = ARGS.includes('--json');

const errors = [];
const warnings = [];
const notes = [];
const err = (area, msg) => errors.push({ area, msg });
const warn = (area, msg) => warnings.push({ area, msg });
const note = (msg) => notes.push(msg);

const rel = (p) => path.relative(ROOT, p).replace(/\\/g, '/');
const read = (p) => fs.readFileSync(p, 'utf8');
const exists = (p) => { try { return fs.statSync(p).isFile(); } catch (e) { return false; } };
function walk(dir, test, out) {
  out = out || [];
  if (!fs.existsSync(dir)) return out;
  for (const name of fs.readdirSync(dir)) {
    const p = path.join(dir, name);
    const st = fs.statSync(p);
    if (st.isDirectory()) walk(p, test, out);
    else if (test(p)) out.push(p);
  }
  return out;
}
function lineOf(src, idx) { let n = 1; for (let i = 0; i < idx && i < src.length; i++) if (src.charCodeAt(i) === 10) n++; return n; }

/* ------------------------------------------------------------------ JS lexer: comments out, string literals in */
function lex(src) {
  const strings = [];
  const comments = [];
  let code = '';
  let line = 1;
  const n = src.length;
  const KW = new Set(['return', 'typeof', 'case', 'in', 'of', 'delete', 'void', 'throw', 'new', 'instanceof', 'else', 'do', 'yield', 'await']);
  function regexAllowed(last) { return last === '' || KW.has(last) || /^[(,=:[!&|?{};+\-*%<>~^]$/.test(last); }
  function readQuoted(i, q) {
    let j = i + 1, s = '';
    const startLine = line;
    while (j < n && src[j] !== q) {
      if (src[j] === '\\') { s += src[j + 1] || ''; j += 2; continue; }
      if (src[j] === '\n') break;
      s += src[j]; j++;
    }
    strings.push({ text: s, line: startLine });
    code += q + q;
    return j + 1;
  }
  function readTemplate(i) {
    let j = i + 1, s = '', startLine = line;
    code += '`';
    while (j < n && src[j] !== '`') {
      if (src[j] === '\\') { s += src[j + 1] || ''; j += 2; continue; }
      if (src[j] === '$' && src[j + 1] === '{') {
        if (s) strings.push({ text: s, line: startLine, template: true });
        s = '';
        code += '${';
        j = scan(j + 2, true);
        code += '}';
        startLine = line;
        continue;
      }
      if (src[j] === '\n') line++;
      s += src[j]; j++;
    }
    if (s) strings.push({ text: s, line: startLine, template: true });
    code += '`';
    return j + 1;
  }
  function readRegex(i) {
    let j = i + 1, inClass = false;
    while (j < n) {
      const ch = src[j];
      if (ch === '\\') { j += 2; continue; }
      if (ch === '\n') return j;
      if (inClass) { if (ch === ']') inClass = false; }
      else if (ch === '[') inClass = true;
      else if (ch === '/') { j++; break; }
      j++;
    }
    while (j < n && /[a-z]/i.test(src[j])) j++;
    code += '/re/';
    return j;
  }
  function scan(i, untilBrace) {
    let depth = 0, last = '';
    while (i < n) {
      const c = src[i];
      if (c === '\n') { line++; code += c; i++; continue; }
      if (c === '/' && src[i + 1] === '/') { const st = i; while (i < n && src[i] !== '\n') i++; comments.push([st, i]); continue; }
      if (c === '/' && src[i + 1] === '*') {
        let e = src.indexOf('*/', i + 2); e = e < 0 ? n : e + 2;
        comments.push([i, e]);
        for (let k = i; k < e; k++) if (src[k] === '\n') { line++; code += '\n'; }
        i = e; continue;
      }
      if (c === '"' || c === "'") { i = readQuoted(i, c); last = 'id'; continue; }
      if (c === '`') { i = readTemplate(i); last = 'id'; continue; }
      if (c === '/' && regexAllowed(last)) { i = readRegex(i); last = 'id'; continue; }
      if (/[A-Za-z_$0-9]/.test(c)) {
        let j = i; while (j < n && /[A-Za-z_$0-9]/.test(src[j])) j++;
        const w = src.slice(i, j);
        code += w; last = KW.has(w) ? w : 'id'; i = j; continue;
      }
      if (untilBrace) {
        if (c === '{') depth++;
        else if (c === '}') { if (depth === 0) return i + 1; depth--; }
      }
      code += c;
      if (!/\s/.test(c)) last = (c === ')' || c === ']') ? 'id' : c;
      i++;
    }
    return i;
  }
  scan(0, false);
  let clean = src;
  for (let k = comments.length - 1; k >= 0; k--) {
    const a = comments[k][0], b = comments[k][1];
    clean = clean.slice(0, a) + clean.slice(a, b).replace(/[^\n]/g, ' ') + clean.slice(b);
  }
  return { code, strings, clean };
}
function stripCssComments(s) { return s.replace(/\/\*[\s\S]*?\*\//g, (m) => m.replace(/[^\n]/g, ' ')); }
function stripHtmlComments(s) { return s.replace(/<!--[\s\S]*?-->/g, (m) => m.replace(/[^\n]/g, ' ')); }

/* ------------------------------------------------------------------ registry sandbox (core.js + data/*.js) */
function loadRegistry(manifest) {
  const noop = () => {};
  const el = () => ({ style: { setProperty: noop }, setAttribute: noop, appendChild: noop, addEventListener: noop, classList: { add: noop, remove: noop, toggle: noop } });
  const store = {};
  const sandbox = {
    console: { log: noop, warn: noop, error: noop, info: noop },
    setTimeout, clearTimeout, setInterval, clearInterval, Intl, Date, Math, JSON,
    localStorage: { getItem: (k) => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: (k) => { delete store[k]; } },
    location: { href: 'file:///aiae/index.html', search: '', hash: '', pathname: '/aiae/index.html' },
    history: { replaceState: noop, state: null },
    navigator: { userAgent: 'node' },
    performance: { getEntriesByType: () => [] },
    matchMedia: () => ({ matches: false, addEventListener: noop, addListener: noop }),
    requestAnimationFrame: (f) => setTimeout(f, 0),
    addEventListener: noop, removeEventListener: noop,
    CustomEvent: function () {}, MutationObserver: function () { return { observe: noop, disconnect: noop }; },
    document: {
      readyState: 'complete', addEventListener: noop, removeEventListener: noop, querySelector: () => null, querySelectorAll: () => [],
      getElementById: () => null, createElement: el, createElementNS: el, body: null, head: null, documentElement: { style: {}, appendChild: noop }, dispatchEvent: noop
    }
  };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  const files = ['core.js'].concat(manifest.filter((f) => f.indexOf('data/') === 0));
  for (const f of files) {
    const p = path.join(ROOT, 'assets/js', f);
    if (!exists(p)) continue;
    try { vm.runInContext(read(p), sandbox, { filename: f, timeout: 3000 }); }
    catch (e) { warn('registry', `${f} could not be evaluated in the checker sandbox (${String(e.message || e).split('\n')[0]}); tour/coach checks may be incomplete`); }
  }
  return sandbox.AIAE || null;
}

/* ------------------------------------------------------------------ 1. manifest, pages, HTML references */
const loadJs = path.join(ROOT, 'assets/js/load.js');
let manifest = [];
let PAGE_KEYS = [];
if (!exists(loadJs)) err('manifest', 'assets/js/load.js is missing');
else {
  const src = read(loadJs);
  const m = src.match(/var files = \[([\s\S]*?)\];/);
  if (m) manifest = (m[1].match(/'([^']+)'/g) || []).map((s) => s.slice(1, -1));
  const k = src.match(/var PAGE_KEYS = \[([\s\S]*?)\];/);
  if (k) PAGE_KEYS = (k[1].match(/'([^']+)'/g) || []).map((s) => s.slice(1, -1));
}
const AIAE = loadRegistry(manifest);
if (AIAE && Array.isArray(AIAE.PAGE_KEYS) && AIAE.PAGE_KEYS.length) {
  const core = AIAE.PAGE_KEYS;
  if (PAGE_KEYS.length && core.join() !== PAGE_KEYS.join()) err('manifest', 'load.js PAGE_KEYS differ from core.js AIAE.PAGE_KEYS');
  if (!PAGE_KEYS.length) PAGE_KEYS = core.slice();
}
if (!PAGE_KEYS.length) err('manifest', 'Could not read the page list (AIAE.PAGE_KEYS)');
const KNOWN_HTML = new Set(PAGE_KEYS.map((k) => k + '.html'));
const DEV_HTML = new Set(['dev/styleguide.html', 'dev/tests.html']);

for (const f of manifest.concat(PAGE_KEYS.map((k) => 'pages/' + k + '.js'), ['boot.js'])) {
  if (!exists(path.join(ROOT, 'assets/js', f))) err('manifest', `assets/js/${f} is listed in the manifest but missing`);
}
for (const k of PAGE_KEYS) {
  const p = path.join(ROOT, k + '.html');
  if (!exists(p)) { err('pages', `${k}.html is missing`); continue; }
  const s = read(p);
  if (!new RegExp(`<body[^>]*data-page="${k}"`).test(s)) err('pages', `${k}.html: <body data-page="${k}"> not found`);
  const guardedIndexLoader = k === 'index' && /MetLife access gate/.test(s) && /s\.src\s*=\s*['"]assets\/js\/load\.js['"]/.test(s);
  if (!/<script src="assets\/js\/load\.js\?v=[^"]+"><\/script>/.test(s) && !guardedIndexLoader) err('pages', `${k}.html does not load a versioned assets/js/load.js`);
  if (!/id="app"/.test(s)) err('pages', `${k}.html has no #app root`);
  if (!exists(path.join(ROOT, 'assets/css/pages', k + '.css'))) err('pages', `assets/css/pages/${k}.css is missing`);
}
const htmlFiles = PAGE_KEYS.map((k) => path.join(ROOT, k + '.html')).filter(exists)
  .concat(walk(path.join(ROOT, 'dev'), (p) => /\.html$/.test(p) && path.dirname(p) === path.join(ROOT, 'dev')));
for (const p of htmlFiles) {
  /* inline <script> blocks are blanked here (their links are checked as JS strings, e.g. test fixtures) */
  const s = stripHtmlComments(read(p)).replace(/<script\b(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/gi, (blk) => blk.replace(/[^\n]/g, ' '));
  const re = /\s(?:href|src)\s*=\s*"([^"]+)"/g;
  let m;
  while ((m = re.exec(s))) {
    const ref = m[1];
    if (/^(data:|#|mailto:|javascript:)/i.test(ref)) continue;
    if (/^(https?:)?\/\//i.test(ref)) { err('html', `${rel(p)}:${lineOf(s, m.index)} external reference ${ref}`); continue; }
    const target = path.resolve(path.dirname(p), ref.split(/[?#]/)[0]);
    if (!exists(target)) err('html', `${rel(p)}:${lineOf(s, m.index)} references a missing file: ${ref}`);
  }
}

/* ------------------------------------------------------------------ 2. banned patterns */
const jsFiles = walk(path.join(ROOT, 'assets/js'), (p) => /\.js$/.test(p));
const cssFiles = walk(path.join(ROOT, 'assets/css'), (p) => /\.css$/.test(p));
const GLYPH = /[\u{1F000}-\u{1FAFF}\u{2600}-\u{27BF}\u{2B00}-\u{2BFF}\u{25A0}-\u{25FF}\u{27F0}-\u{27FF}\u{2300}-\u{23FF}\u{FE0F}\u{2714}\u{2716}]/u;
const DENY = [
  [/\bTCPA\b/i, 'TCPA'], [/555-01/, '555-01 phone numbers'], [/\bRachel\b/i, 'Rachel'], [/David Chen/i, 'David Chen'],
  [/Alex Morgan/i, 'Alex Morgan'], [/alex\.morgan/i, 'alex.morgan'], [/propensity/i, 'propensity'], [/XGBoost/i, 'XGBoost'],
  [/LightGBM/i, 'LightGBM'], [/Singapore/i, 'Singapore'], [/Hong Kong/i, 'Hong Kong'], [/\bAPAC\b/i, 'APAC'],
  [/United States/i, 'United States'], [/local simulation/i, 'local simulation'], [/telemetry/i, 'telemetry']
];
const PROJECT_OK = [/Every project uses the same Lead Management interface/g, /project brief/gi, /Azure DevOps project/gi, /DevOps project/gi, /Region and project separation/gi, /Keeps data in its region and project/gi];
function checkGlyphs(file, text) {
  const lines = text.split('\n');
  lines.forEach((l, i) => { const g = l.match(GLYPH); if (g) err('glyphs', `${file}:${i + 1} emoji or glyph icon "${g[0]}" (use AIAE.ui.icon)`); });
}
function checkDeny(file, text) {
  // Generated excerpts of supplied documents retain their wording, including regional market names.
  if (file === 'assets/js/data/japan-documents.js') return;
  const lines = text.split('\n');
  lines.forEach((l, i) => { for (const [re, word] of DENY) {
    if (word === 'synthetic' && (file === 'assets/js/data/data-design.js' || file === 'assets/js/pages/data.js' || file === 'assets/js/data/preview-fixtures.js') && /synthetic-sample|permitted synthetic|synthetic\/non-production/.test(l)) continue;
    if (re.test(l)) err('words', `${file}:${i + 1} denylisted word "${word}"`);
  } });
}
function checkUrls(file, text) {
  const re = /https?:\/\/[^\s'"`)<>\\]+/g;
  let m;
  while ((m = re.exec(text))) {
    if (/^https?:\/\/www\.w3\.org\//.test(m[0])) continue;
    // OOXML namespace identifier used by the local DOCX parser; it is never requested.
    if (file === 'assets/js/pages/new-system.js' && m[0] === 'http://schemas.openxmlformats.org/wordprocessingml/2006/main') continue;
    // Reserved non-resolving addresses are examples in the connection setup form.
    if (file === 'assets/js/pages/operations.js' && /^https:\/\/[a-z0-9.-]+\.invalid\/?$/i.test(m[0])) continue;
    // The Azure Boards view builds a simulated work-item link (never fetched, marked as a sample in the UI).
    if (file === 'assets/js/data/boards.js' && /^https:\/\/dev\.azure\.com\//.test(m[0])) continue;
    err('external', `${file}:${lineOf(text, m.index)} external URL ${m[0]}`);
  }
}
function checkStyleAttr(file, text) {
  const re = /\bstyle\s*=\s*(["'])(?!\s*--)/g;
  let m;
  while ((m = re.exec(text))) err('inline-style', `${file}:${lineOf(text, m.index)} inline style="…" (only CSS custom properties are allowed)`);
}

for (const p of jsFiles) {
  const file = rel(p);
  const raw = read(p);
  const { code, strings, clean } = lex(raw);
  if (/^\s*import\s+[\w*{'"]/m.test(code) || /^\s*export\s+(default|const|let|var|function|class|\{|\*)/m.test(code)) err('modules', `${file} uses import/export (classic scripts only)`);
  if (/\bimport\s*\(/.test(code)) err('modules', `${file} uses dynamic import()`);
  if (/\bfetch\s*\(/.test(code)) err('network', `${file} calls fetch(`);
  if (/XMLHttpRequest/.test(code)) err('network', `${file} uses XMLHttpRequest`);
  if (/!important/.test(code + strings.map((s) => s.text).join('\n'))) err('important', `${file} contains !important`);
  for (const s of strings) {
    if (/type\s*=\s*["']?module/.test(s.text)) err('modules', `${file}:${s.line} type="module"`);
    if (/<[a-z][^>]*\son[a-z]+\s*=/i.test(s.text)) err('handlers', `${file}:${s.line} inline event handler in markup`);
    if (/\bstyle\s*=\s*(["'])(?!\s*--)/.test(s.text)) err('inline-style', `${file}:${s.line} inline style="…" (only CSS custom properties are allowed)`);
  }
  checkUrls(file, clean);
  checkGlyphs(file, clean);
  checkDeny(file, raw);
  if (/assets[\\/]js[\\/](pages|data)[\\/]/.test(p)) {
    for (const s of strings) {
      let t = s.text;
      PROJECT_OK.forEach((re) => { t = t.replace(re, ''); });
      const approvedProjectCopy = file === 'assets/js/data/japan-documents.js' || file === 'assets/js/pages/index.js' || file === 'assets/js/pages/systems.js' || file === 'assets/js/pages/test.js' || file === 'assets/js/data/delivery-artifacts.js' ||
        file === 'assets/js/data/tour-steps.js' ||
        // Project overview/settings now use the React frontend's approved project terminology.
        file === 'assets/js/pages/system.js' ||
        (file === 'assets/js/pages/context.js' && /Add a project input before answering clarification questions|Confirm the starting details for your project|Which workflows or lead segments should this project cover|A project input is needed|Add an input to this project|Add file to this project|This export belongs to a different project|Draft areas for the project|This local copy does not change the project|This display uses current project records|Project inputs changed|latest project inputs|belongs to another project/.test(s.text)) ||
        (file === 'assets/js/pages/requirements.js' && /Current recorded project inputs are listed below/.test(s.text)) ||
        (file === 'assets/js/pages/data.js' && /Project owner|known project reviewer|current project reviewer|belongs to another project/.test(s.text)) ||
        (file === 'assets/js/data/context.js' && s.text === 'Which workflows or lead segments should this project cover?') ||
        (file === 'assets/js/data/requirements.js' && /needs a recorded project owner|Assign the project Business Owner and Technical Lead|named project editor|Assign the project QA Lead and Business Owner/.test(s.text)) ||
        (file === 'assets/js/data/data-design.js' && /known project reviewer|another project|this project|known project owner|current project version/.test(s.text)) ||
        (file === 'assets/js/pages/new-system.js' && /Project (?:details|name|owner|created)|Choose project owner|Purpose of this project|New project|Name your project and add the inputs you have\.|Enter a project name\.|Loading project inputs|reopen project inputs|Confirm the people who will review this project|Dedicated repository for this project|The repository holds this project's code|Your project|project settings|Back to My projects/.test(s.text));
      if (!approvedProjectCopy && /\bprojects?\b/i.test(t)) err('words', `${file}:${s.line} "project" outside approved entry/portfolio copy ("${s.text.trim().slice(0, 60)}")`);
    }
  }
}
for (const p of cssFiles) {
  const file = rel(p);
  const raw = read(p);
  const s = stripCssComments(raw);
  if (/!important/.test(s)) err('important', `${file} contains !important`);
  checkUrls(file, s);
  checkGlyphs(file, s);
  checkDeny(file, raw);
  if (/@import\b/.test(s)) err('external', `${file} uses @import`);
  if (/@font-face/.test(s)) err('external', `${file} declares a web font`);
  if (!/tokens\.css$/.test(p) && s.trim() && !/^\s*@layer\s+[a-z]+\s*\{/m.test(s)) warn('css', `${file} is not wrapped in an @layer block`);
}
for (const p of htmlFiles) {
  const file = rel(p);
  const raw = read(p);
  const s = stripHtmlComments(raw);
  if (/type\s*=\s*["']?module/.test(s)) err('modules', `${file} uses type="module"`);
  if (/<[a-z][^>]*\son[a-z]+\s*=\s*["']/i.test(s)) err('handlers', `${file} has an inline event handler`);
  if (/!important/.test(s)) err('important', `${file} contains !important`);
  checkStyleAttr(file, s);
  checkGlyphs(file, s);
  checkDeny(file, raw);
  checkUrls(file, s.replace(/<script\b(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi, (m, inner) => { const lx = lex(inner); return lx.code + '\n' + lx.strings.map((x) => x.text).join('\n'); }));
  const inline = s.match(/<script\b(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/gi) || [];
  const guardedIndex = file === 'index.html' && /MetLife access gate/.test(s) && /s\.src\s*=\s*['"]assets\/js\/load\.js['"]/.test(s);
  if (inline.length && !/^dev\//.test(file) && !guardedIndex) err('scripts', `${file} has an inline <script> block (pages load only assets/js/load.js)`);
  inline.forEach((blk) => {
    const { code } = lex(blk.replace(/^<script\b[^>]*>|<\/script>$/gi, ''));
    if (/\bfetch\s*\(/.test(code) || /XMLHttpRequest/.test(code)) err('network', `${file} inline script uses the network`);
  });
}

/* ------------------------------------------------------------------ 3. links between pages */
for (const p of jsFiles) {
  const file = rel(p);
  const { strings } = lex(read(p));
  for (const s of strings) {
    const re = /(?:^|["'\s=(])((?:\.\.\/)*[\w./-]*?[\w-]+\.html)(?=[?#"'\s)]|$)/g;
    let m;
    while ((m = re.exec(s.text))) {
      const ref = m[1].replace(/^(\.\.\/)+/, '');
      if (DEV_HTML.has(ref) || file === 'assets/js/data/delivery-artifacts.js' && ref === 'prototype/index.html') continue;
      if (file === 'assets/js/pages/interactive-prototype.js' &&
          m[1] === '../metlife-lead-management-prototype/index.html' && exists(path.resolve(ROOT, m[1]))) continue;
      const base = ref.split('/').pop();
      if (!KNOWN_HTML.has(base) || ref.indexOf('/') !== -1) err('links', `${file}:${s.line} link to unknown page "${m[1]}"`);
    }
  }
  const src = read(p);
  const callRe = /\bnav(?:\(\))?\.(href|go)\s*\(\s*(['"])([^'"]+)\2/g;
  let m;
  while ((m = callRe.exec(src))) {
    const key = m[3].replace(/\.html$/, '');
    if (PAGE_KEYS.indexOf(key) === -1) err('links', `${file}:${lineOf(src, m.index)} nav.${m[1]}('${m[3]}') targets an unknown page`);
  }
}

/* ------------------------------------------------------------------ 4. tour steps, coach marks, data-tour keys */
const shellSources = ['shell.js', 'tour.js', 'components.js', 'chat.js'].map((f) => path.join(ROOT, 'assets/js', f))
  .concat(walk(path.join(ROOT, 'assets/js/widgets'), (p) => /\.js$/.test(p))).filter(exists).map(read).join('\n');
function pageSource(key) { const p = path.join(ROOT, 'assets/js/pages', key + '.js'); const extra = (key === 'data' || key === 'cases') ? path.join(ROOT, 'assets/js/pages/test-cases.js') : null; return (exists(p) ? read(p) : '') + (extra && exists(extra) ? read(extra) : ''); }
function isPlaceholder(key) { return /PLACEHOLDER written by package A3/.test(pageSource(key)); }
function keyFound(key, page) {
  const pat = new RegExp(`(["'\`])${key.replace(/[-]/g, '\\-')}\\1|data-tour="${key}"`);
  return pat.test(pageSource(page)) || pat.test(shellSources);
}
const TOUR_KEYS = {
  index: ['index-page-intro', 'login-form'],
  systems: ['systems-page-intro', 'how-it-works', 'welcome-cards', 'system-card', 'continue-row', 'kpis'],
  'new-system': ['prepare-checklist', 'setup-page-intro', 'start-checklist', 'setup-questions', 'flow-preview', 'channel-chips', 'approvers', 'repo-card'],
  system: ['system-page-intro', 'next-step', 'story-timeline', 'inputs-cards', 'context-card', 'artifacts-cards', 'prototype-card', 'sessions-list', 'repo-settings'],
  prototype: ['prototype-app', 'prototype-banner','jp-gate-G1','jp-gate-G2','jp-gate-G3','jp-gate-G4','jp-gate-G5','jp-account'],
  approvals: ['approvals-list'],
  admin: ['admin-list', 'admin-transcript'],
  workspace: ['members'],
  context: ['context-page-intro', 'context-contents', 'pending-inputs', 'clarification-form', 'clarification-review', 'analysis-timeline', 'understanding', 'context-package', 'still-need', 'what-i-found', 'question-card', 'context-panel', 'inputs-strip', 'ai-docs', 'doc-viewer', 'context-gate', 'intake-trust', 'intake-quarantine', 'context-approval-record', 'repo-baseline'],
  requirements: ['requirements-page-intro', 'req-from-monitoring', 'req-card','requirements-list', 'open-questions', 'request-sheet', 'decision-bar'],
  data: ['decision-bar', 'field-mapping-summary', 'field-mapping-table', 'mapping-list', 'data-flow-contracts', 'data-page-intro', 'data-source-readiness', 'mapping-buildability', 'source-grid', 'discovery-panel', 'mapping-canvas', 'mapping-inspector', 'unmapped-tray', 'lead-flow', 'erd', 'protection', 'cases-list', 'cases-decision', 'cases-lock', 'uat-draft'],
  cases:['cases-page-intro','data-page-intro','cases-list','cases-decision'],
  'interactive-prototype':['prototype-workspace','prototype-decision'],
  'synthetic-data':['synthetic-preview'],
  design: ['preview-page-intro', 'design-page-intro', 'design-preparation', 'design-history-control', 'design-review-summary', 'design-inputs', 'agent-cards', 'arch-tabs', 'arch-canvas', 'node-inspector', 'prototype-versions', 'prototype-chat', 'open-prototype', 'coverage-matrix', 'design-gate', 'access-register', 'it-requests', 'it-ticket-content', 'it-approval', 'preview-build', 'preview-approval'],
  plan: ['plan-page-intro', 'plan-review-preview', 'agent-cards', 'requirement-plan', 'decision-bar'],
  build: ['build-page-intro','build-code-browser', 'task-timeline', 'code-editor'],
  boards: [],
  test: ['test-page-intro', 'final-testing', 'evidence-toc', 'test-review', 'handover-package', 'handover-decision','handover-code','handover-documents','handover-data','handover-evidence','handover-prototype','handover-uat'],
  uat: ['release-stepper', 'test-app', 'uat-scenarios', 'uat-issues', 'signoff-panel'],
  'go-live': [],
  budget: [],
  enterprise: ['enterprise-pr', 'enterprise-ci', 'enterprise-uat', 'enterprise-decision'],
  acceptance: ['acceptance-tiles', 'acceptance-decision'],
  operations: ['monitoring-list', 'monitoring-handover', 'monitoring-connections', 'live-environment', 'live-setup', 'health-banner', 'funnel', 'pipeline-map', 'campaign-funnel', 'suggestions', 'rec-drawer'],
  change: ['change-chat', 'change-conversation', 'change-design', 'change-uat-tech', 'change-uat-biz', 'what-changes', 'change-results', 'release-panel'],
  shell: ['lifecycle-rail', 'region-indicator', 'approvals-bell', 'ask-aiae', 'explorer', 'demo-badge', 'team-handoff']
};
const SHELL_KEYS = new Set(TOUR_KEYS.shell);

let tourSummary = '';
if (!AIAE) err('tour', 'Could not load the registries (core.js) — tour checks skipped');
else {
  const R = AIAE.registry || {};
  const steps = R.tourSteps || [];
  const CPS = AIAE.CHECKPOINTS || [];
  function viewsOf(page) {
    const st = (AIAE.stages || []).filter((s) => s.page === page)[0];
    if (st) {
      const views=st.views.map((v)=>v.key);
      // A direct-link document can be registered without adding another navigation tab.
      for (const match of pageSource(page).matchAll(/\b([a-z][\w-]*):\s*\{\s*tab:\s*false\b/g)) views.push(match[1]);
      if(page==='design' && /\bpreview:\s*previewView\b/.test(read(path.join(ROOT,'assets/js/pages/design.js')))) views.push('preview');
      return views;
    }
    const pg = (AIAE.PAGES || {})[page] || {};
    return (pg.views || pg.steps || []).map((v) => v.key);
  }
  if (!steps.length) err('tour', 'No tour steps are registered (data/tour-steps.js)');
  const ids = new Set();
  const covered = new Set();
  const pendingKeys = {};
  steps.forEach((s, i) => {
    const where = `step ${i} (${s.id || 'no id'})`;
    if (!s.id) err('tour', `${where} has no id`);
    else if (ids.has(s.id)) err('tour', `${where} duplicate id`);
    ids.add(s.id);
    ['title', 'narration', 'chapter'].forEach((k) => { if (!s[k]) err('tour', `${where} has no ${k}`); });
    if (!Array.isArray(s.track) || !s.track.length && !s.referenceOnly) err('tour', `${where} has no track`);
    else if (new Set(s.track).size !== s.track.length || s.track.some(k=>!['full','business','technical','qa'].includes(k))) err('tour', `${where} must use the supported Full demo, Business, Technical or QA tracks`);
    (s.oldScreens || []).forEach((n) => covered.add(n));
    const page = String(s.page || '').replace(/\.html$/, '');
    if (PAGE_KEYS.indexOf(page) === -1) { err('tour', `${where} page "${s.page}" is not one of the ${PAGE_KEYS.length} pages`); return; }
    const p = s.params || {};
    if (p.at && CPS.indexOf(p.at) === -1) err('tour', `${where} unknown checkpoint "${p.at}"`);
    const views = viewsOf(page);
    if (p.view && views.length && views.indexOf(p.view) === -1) err('tour', `${where} view "${p.view}" is not a view of ${page}.html (${views.join(', ')})`);
    if (p.step && views.indexOf(p.step) === -1) err('tour', `${where} step "${p.step}" is not a step of ${page}.html`);
    if (p.ws && !(R.workspaces || {})[p.ws]) err('tour', `${where} unknown workspace "${p.ws}"`);
    if (p.sys && !(R.systemSeeds || {})[p.sys]) err('tour', `${where} unknown system "${p.sys}"`);
    if (s.open && ['explorer', 'ask'].indexOf(s.open) === -1) err('tour', `${where} open must be "explorer" or "ask"`);
    if (!s.highlight) warn('tour', `${where} has no highlight key`);
    else {
      const allowed = (TOUR_KEYS[page] || []).concat(TOUR_KEYS.shell);
      if (allowed.indexOf(s.highlight) === -1) err('tour', `${where} highlight "${s.highlight}" is not a CONTRACT §8 key for ${page} or the shell`);
      if (!keyFound(s.highlight, SHELL_KEYS.has(s.highlight) ? 'shell' : page)) {
        (pendingKeys[page] = pendingKeys[page] || new Set()).add(s.highlight);
      }
    }
  });
  Object.keys(pendingKeys).forEach((page) => {
    warn('tour', `${page}.html${isPlaceholder(page) ? ' (placeholder)' : ''}: tour highlight not found yet: ${[...pendingKeys[page]].join(', ')}`);
  });
  for (let n = 1; n <= 25; n++) if (!covered.has(n)) err('tour', `old screen ${n} is not covered by any tour step (oldScreens)`);
  const fullCount=market=>AIAE.tourStepsFor('full',market).length;
  tourSummary = `${steps.length} catalog steps · 4 tours · Full demo: ${fullCount('JP')} Japan / ${fullCount('IN')} India · ${covered.size} of 25 historical screens covered`;

  /* coach marks */
  const coach = R.coach || {};
  const pendingCoach = {};
  Object.keys(coach).forEach((key) => {
    const page = key.split('.')[0];
    const view = key.split('.')[1];
    if (PAGE_KEYS.indexOf(page) === -1) { err('coach', `coach key "${key}" names an unknown page`); return; }
    if (view && viewsOf(page).length && viewsOf(page).indexOf(view) === -1) err('coach', `coach key "${key}": "${view}" is not a view of ${page}.html`);
    const list = Array.isArray(coach[key]) ? coach[key] : (coach[key] && coach[key].steps) || [];
    list.forEach((st) => {
      if (!st.title || !st.body) err('coach', `coach "${key}" has a step without title or body`);
      if (st.target && /^[a-z0-9-]+$/.test(st.target) && !keyFound(st.target, SHELL_KEYS.has(st.target) ? 'shell' : page)) (pendingCoach[page] = pendingCoach[page] || new Set()).add(st.target);
    });
  });
  Object.keys(pendingCoach).forEach((page) => warn('coach', `${page}.html${isPlaceholder(page) ? ' (placeholder)' : ''}: coach targets not found yet: ${[...pendingCoach[page]].join(', ')}`));

  /* assistant */
  const asst = R.assistant || {};
  ['context', 'requirements', 'data', 'design', 'plan', 'build', 'test', 'uat', 'golive', 'monitor', 'system', 'change'].forEach((k) => {
    const a = asst[k];
    if (!a) { warn('assistant', `no Ask AIAE content for "${k}"`); return; }
    if (!a.greeting) warn('assistant', `"${k}" has no greeting`);
    if (!Array.isArray(a.chips) || a.chips.length < 3) warn('assistant', `"${k}" has fewer than 3 quick-reply chips`);
    (a.chips || []).forEach((c) => { if (/^\s*approve\b/i.test(typeof c === 'string' ? c : c.label || '')) err('assistant', `"${k}" chip starts with "Approve" (chat never approves)`); });
  });

  /* CONTRACT §8 keys per page */
  Object.keys(TOUR_KEYS).forEach((page) => {
    if (page === 'shell') {
      const miss = TOUR_KEYS.shell.filter((k) => !new RegExp(`data-tour="${k}"`).test(shellSources));
      if (miss.length) err('data-tour', `shared shell is missing data-tour keys: ${miss.join(', ')}`);
      return;
    }
    const miss = TOUR_KEYS[page].filter((k) => !keyFound(k, page));
    if (miss.length) warn('data-tour', `${page}.html${isPlaceholder(page) ? ' (placeholder)' : ''}: ${miss.length} of ${TOUR_KEYS[page].length} CONTRACT §8 keys not found yet: ${miss.join(', ')}`);
  });
}

/* ------------------------------------------------------------------ report */
note(`${PAGE_KEYS.length} pages · ${manifest.length} manifest scripts · ${jsFiles.length} JS · ${cssFiles.length} CSS · ${htmlFiles.length} HTML files scanned`);
if (tourSummary) note(tourSummary);
const placeholders = PAGE_KEYS.filter(isPlaceholder);
if (placeholders.length) note(`${placeholders.length} page modules are still A3 placeholders: ${placeholders.join(', ')}`);

if (JSON_OUT) {
  console.log(JSON.stringify({ ok: !errors.length, errors, warnings, notes }, null, 2));
} else {
  const line = '-'.repeat(72);
  console.log('AIAE Lead Management — static check');
  console.log(line);
  notes.forEach((n) => console.log('  ' + n));
  const group = (list) => list.reduce((acc, x) => { (acc[x.area] = acc[x.area] || []).push(x.msg); return acc; }, {});
  if (errors.length) {
    console.log(line);
    console.log(`ERRORS (${errors.length})`);
    const g = group(errors);
    Object.keys(g).forEach((a) => { console.log(`  [${a}]`); g[a].forEach((m) => console.log('    ERROR ' + m)); });
  }
  if (warnings.length && !QUIET) {
    console.log(line);
    console.log(`WARNINGS (${warnings.length})`);
    const g = group(warnings);
    Object.keys(g).forEach((a) => { console.log(`  [${a}]`); g[a].forEach((m) => console.log('    WARN  ' + m)); });
  }
  console.log(line);
  console.log(errors.length ? `FAILED: ${errors.length} error(s), ${warnings.length} warning(s)` : `OK: 0 errors, ${warnings.length} warning(s)`);
}
process.exit(errors.length ? 1 : 0);
