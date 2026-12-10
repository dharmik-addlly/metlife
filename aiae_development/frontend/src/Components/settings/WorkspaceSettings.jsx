import { useEffect, useRef, useState } from "react";
import AboutRegion from "./AboutRegion";
import WorkspacePeople from "./WorkspacePeople";
import InfoButton from "../../util/InfoButton";
import { useWorkspaceInfo } from "../../features/systems/useSystems";

const tabs = [
  { id: "people", label: "People & access" },
  { id: "region", label: "About this region" },
];

export default function WorkspaceSettings() {
  const [tab, setTab] = useState(tabs[0].id);
  const tabList = useRef(null);
  const workspace = useWorkspaceInfo();

  // The tabs scroll sideways on a phone, so keep the chosen one in view.
  useEffect(() => {
    tabList.current
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [tab]);

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-[1500px] flex-1 flex-col">
      <article className="card flex min-h-0 flex-1 flex-col overflow-hidden px-0 py-0">
        <header className="flex min-w-0 shrink-0 flex-wrap items-center justify-between gap-x-6 gap-y-3 border-b border-line px-5 py-4 sm:px-8">
          <div className="flex min-w-0 items-center gap-2">
            <h1 className="type-page-title">Workspace settings</h1>
            <InfoButton title="Workspace settings"
              what={`Manage people and regional information for ${workspace.workspaceName}.`} />
          </div>
        </header>

        <section className="flex min-h-0 flex-1 flex-col bg-[var(--bg-review-canvas)] px-5 pt-3 pb-4 sm:px-8">
          <div
            ref={tabList}
            role="tablist"
            aria-label="Workspace settings"
            className="flex shrink-0 gap-1 overflow-x-auto border-b border-line [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          >
            {tabs.map(({ id, label }) => {
              const active = tab === id;

              return (
                <button
                  key={id}
                  id={`settings-tab-${id}`}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  aria-controls={`settings-panel-${id}`}
                  onClick={() => setTab(id)}
                  className={`-mb-px shrink-0 border-b-2 px-3 py-3 text-sm whitespace-nowrap transition-colors sm:py-2.5 duration-150 ${
                    active
                      ? "border-primary font-semibold text-ink"
                      : "border-transparent font-medium text-ink-2 hover:text-ink"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>

          <div
            id={`settings-panel-${tab}`}
            role="tabpanel"
            aria-labelledby={`settings-tab-${tab}`}
            tabIndex={-1}
            data-lifecycle-scroll
            className="mt-4 min-h-0 flex-1 overflow-y-auto"
          >
            {tab === "people" && (
              <WorkspacePeople />
            )}
            {tab === "region" && (
              <AboutRegion />
            )}
          </div>
        </section>
      </article>
    </div>
  );
}
