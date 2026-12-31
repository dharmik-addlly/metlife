// Build only displays saved source. Load the standalone viewer, navigation and
// the grammars exposed by languageFor without the editor and compiler suite.
import * as monaco from "monaco-editor/esm/vs/editor/editor.api.js";
import "monaco-editor/esm/vs/base/browser/ui/codicons/codiconStyles.js";
import "monaco-editor/esm/vs/editor/browser/coreCommands.js";
import "monaco-editor/esm/vs/editor/contrib/bracketMatching/browser/bracketMatching.js";
import "monaco-editor/esm/vs/editor/contrib/clipboard/browser/clipboard.js";
import "monaco-editor/esm/vs/editor/contrib/contextmenu/browser/contextmenu.js";
import "monaco-editor/esm/vs/editor/contrib/find/browser/findController.js";
import "monaco-editor/esm/vs/editor/contrib/folding/browser/folding.js";
import "monaco-editor/esm/vs/editor/contrib/readOnlyMessage/browser/contribution.js";
import "monaco-editor/esm/vs/editor/contrib/stickyScroll/browser/stickyScrollContribution.js";
import "monaco-editor/esm/vs/editor/contrib/tokenization/browser/tokenization.js";
import "monaco-editor/esm/vs/editor/contrib/unicodeHighlighter/browser/unicodeHighlighter.js";
import "monaco-editor/esm/vs/editor/contrib/wordOperations/browser/wordOperations.js";
import "monaco-editor/esm/vs/editor/standalone/browser/quickAccess/standaloneGotoLineQuickAccess.js";
import "monaco-editor/esm/vs/basic-languages/css/css.contribution.js";
import "monaco-editor/esm/vs/basic-languages/html/html.contribution.js";
import "monaco-editor/esm/vs/basic-languages/javascript/javascript.contribution.js";
import "monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution.js";
import "monaco-editor/esm/vs/basic-languages/python/python.contribution.js";
import "monaco-editor/esm/vs/basic-languages/shell/shell.contribution.js";
import "monaco-editor/esm/vs/basic-languages/sql/sql.contribution.js";
import "monaco-editor/esm/vs/basic-languages/typescript/typescript.contribution.js";
import "monaco-editor/esm/vs/basic-languages/yaml/yaml.contribution.js";
import "monaco-editor/esm/vs/language/json/monaco.contribution.js";
import { loader } from "@monaco-editor/react";
import editorWorker from "monaco-editor/esm/vs/editor/editor.worker.js?worker";
import jsonWorker from "monaco-editor/esm/vs/language/json/json.worker.js?worker";

// JSON includes a local tokenizer service. All other grammars load on demand.
self.MonacoEnvironment = {
  getWorker(_moduleId, label) {
    return label === "json" ? new jsonWorker() : new editorWorker();
  },
};

loader.config({ monaco });

const LIGHT_THEME = "aiae-light";
const DARK_THEME = "aiae-dark";

const token = (name, fallback) => {
  if (typeof document === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(name)
    .trim();

  return value || fallback;
};

/**
 * The editor's own colours, read from the app's tokens.
 *
 * The chrome around the editor is styled like the rest of the app; the code
 * inside it is given the same neutrals so the two do not look like separate
 * products. The palette changes with the workspace theme and with light/dark.
 */
function themes() {
  const dark = document.documentElement.classList.contains("dark");

  return dark
    ? {
        id: DARK_THEME,
        base: "vs-dark",
        colors: {
          "editor.background": token("--n-25", "#172438"),
          "editor.foreground": token("--n-700", "#d9e2ee"),
          "editorLineNumber.foreground": token("--n-500", "#a8b8cd"),
          "editorLineNumber.activeForeground": token("--n-900", "#f8fafd"),
          "editorGutter.background": token("--n-25", "#172438"),
          "editor.selectionBackground": token("--ai-200", "#224270"),
          "editor.lineHighlightBackground": token("--n-50", "#1c2c43"),
          "editorCursor.foreground": token("--ai-500", "#5aa0f5"),
          "editorIndentGuide.background1": token("--n-200", "#384f70"),
          "editorWidget.background": token("--n-50", "#1c2c43"),
          "editorWidget.border": token("--n-200", "#384f70"),
          "editorSuggestWidget.background": token("--n-50", "#1c2c43"),
          "editorSuggestWidget.selectedBackground": token("--n-100", "#233550"),
          "scrollbarSlider.background": token("--n-300", "#4f698d"),
          "scrollbarSlider.hoverBackground": token("--n-200", "#384f70"),
          "editor.lineHighlightBorder": "#00000000",
          "editorBracketMatch.background": token("--ai-100", "#224270"),
          "editorBracketMatch.border": token("--ai-200", "#2a5a98"),
          "editorBracketHighlight.foreground1": token("--blue-500", "#5aa0f5"),
          "editorBracketHighlight.foreground2": token("--ai-500", "#5aa0f5"),
          "editorBracketHighlight.foreground3": token("--success-600", "#3fd489"),
          "editorStickyScroll.background": token("--n-50", "#1c2c43"),
          "editorStickyScrollHover.background": token("--n-100", "#233550"),
          "minimap.background": token("--n-25", "#172438"),
          "minimapSlider.background": token("--n-300", "#4f698d") + "44",
          "editorOverviewRuler.border": "#00000000",
        },
        rules: [
          { token: "comment", foreground: token("--n-500", "#a8b8cd") },
          { token: "keyword", foreground: token("--ai-500", "#5aa0f5") },
          { token: "string", foreground: token("--success-600", "#3fd489") },
          { token: "number", foreground: token("--blue-500", "#5aa0f5") },
          { token: "type", foreground: token("--blue-300", "#7fb0ef") },
          { token: "function", foreground: token("--blue-500", "#5aa0f5") },
        ],
      }
    : {
        id: LIGHT_THEME,
        base: "vs",
        colors: {
          "editor.background": token("--n-0", "#ffffff"),
          "editor.foreground": token("--n-900", "#16202b"),
          "editorLineNumber.foreground": token("--n-400", "#8493a6"),
          "editorLineNumber.activeForeground": token("--n-700", "#333f4e"),
          "editorGutter.background": token("--n-0", "#ffffff"),
          "editor.selectionBackground": token("--ai-100", "#d2e5fb"),
          "editor.lineHighlightBackground": token("--n-25", "#fbfcfd"),
          "editorCursor.foreground": token("--ai-600", "#0f6bd1"),
          "editorIndentGuide.background1": token("--n-100", "#edf0f5"),
          "editorWidget.background": token("--n-0", "#ffffff"),
          "editorWidget.border": token("--n-200", "#d2d9e4"),
          "editorSuggestWidget.background": token("--n-0", "#ffffff"),
          "editorSuggestWidget.selectedBackground": token("--n-25", "#fbfcfd"),
          "scrollbarSlider.background": token("--n-200", "#d2d9e4"),
          "scrollbarSlider.hoverBackground": token("--n-300", "#b7c2d2"),
          "editor.lineHighlightBorder": "#00000000",
          "editorBracketMatch.background": token("--ai-100", "#d2e5fb"),
          "editorBracketMatch.border": token("--ai-200", "#b0cff6"),
          "editorBracketHighlight.foreground1": token("--blue-600", "#0f6bd1"),
          "editorBracketHighlight.foreground2": token("--ai-600", "#0f6bd1"),
          "editorBracketHighlight.foreground3": token("--success-700", "#116a38"),
          "editorStickyScroll.background": token("--n-0", "#ffffff"),
          "editorStickyScrollHover.background": token("--n-25", "#fbfcfd"),
          "minimap.background": token("--n-0", "#ffffff"),
          "minimapSlider.background": token("--n-300", "#b7c2d2") + "44",
          "editorOverviewRuler.border": "#00000000",
        },
        rules: [
          { token: "comment", foreground: token("--n-400", "#8493a6") },
          { token: "keyword", foreground: token("--ai-600", "#0f6bd1") },
          { token: "string", foreground: token("--success-700", "#116a38") },
          { token: "number", foreground: token("--blue-600", "#0f6bd1") },
          { token: "type", foreground: token("--blue-700", "#0b57ae") },
          { token: "function", foreground: token("--blue-600", "#0f6bd1") },
        ],
      };
}

/** Define both themes and apply the one the app is currently in. */
export function applyMonacoTheme() {
  const current = themes();

  monaco.editor.defineTheme(current.id, current);
  monaco.editor.setTheme(current.id);

  return current.id;
}

/**
 * Keeps the editor in step with the app: a workspace palette or a light/dark
 * change repaints the code area with the new tokens.
 */
export function watchAppTheme(onChange) {
  if (typeof document === "undefined") return () => {};

  const observer = new MutationObserver(() => {
    const id = applyMonacoTheme();
    onChange?.(id);
  });

  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["class", "data-theme", "style"],
  });

  return () => observer.disconnect();
}

const LANGUAGES = {
  py: "python",
  ts: "typescript",
  tsx: "typescript",
  js: "javascript",
  jsx: "javascript",
  json: "json",
  sql: "sql",
  html: "html",
  css: "css",
  md: "markdown",
  yml: "yaml",
  yaml: "yaml",
  sh: "shell",
};

/** The language Monaco should use for a file name. */
export const languageFor = (name = "") => {
  const extension = name.split(".").pop()?.toLowerCase() ?? "";

  return LANGUAGES[extension] ?? "plaintext";
};
