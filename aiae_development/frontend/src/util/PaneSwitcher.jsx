import { useSyncExternalStore } from "react";
import { getDockSnapshot, showDockPane, subscribeDock } from "./dockedPanels";

export default function PaneSwitcher() {
  const { hasDetails, hasChat, front, chatLabel } = useSyncExternalStore(subscribeDock, getDockSnapshot, getDockSnapshot);
  if (!hasDetails || !hasChat) return null;
  return (
    <div data-pane-switcher className="shrink-0 border-b border-line px-4 py-2.5">
      <div role="group" aria-label="Workspace pane" className="flex gap-1 rounded-ctl bg-n-100 p-1">
        {[["details", "Details"], ["chat", chatLabel]].map(([pane, label]) => (
          <button key={pane} type="button" data-dock-tab={pane} aria-pressed={front === pane}
            onClick={() => showDockPane(pane)}
            className={`min-h-9 flex-1 rounded-sm px-3 text-[13px] font-medium transition-colors ${front === pane
              ? "bg-surface text-ink shadow-xs" : "text-ink-2 hover:bg-surface hover:text-ink"}`}>
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}
