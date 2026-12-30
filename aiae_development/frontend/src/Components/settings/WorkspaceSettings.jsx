import { useEffect, useRef, useState } from "react";
import { useSelector } from "react-redux";
import { Link } from "react-router-dom";
import { useGetWorkflowAlertsQuery } from "../../features/auth/authApi";
import { selectAuthUser } from "../../features/auth/authSlice";
import { unwrapApi } from "../../features/auth/authUtils";
import AboutRegion from "./AboutRegion";
import WorkspacePeople from "./WorkspacePeople";
import WorkspaceRoleAccess from "./WorkspaceRoleAccess";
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
  const principal = useSelector(selectAuthUser);
  const admin = principal?.is_workspace_admin === true;
  const visibleTabs = admin ? [...tabs, { id: "roles", label: "Role access" }] : tabs;
  const selectedTab = tab === "roles" && !admin ? "people" : tab;
  const onTabKey = (event, index) => {
    const { key } = event;
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(key)) return;
    event.preventDefault();
    const count = visibleTabs.length;
    const next = key === "Home" ? 0 : key === "End" ? count - 1
      : (index + (key === "ArrowRight" ? 1 : -1) + count) % count;
    setTab(visibleTabs[next].id);
    tabList.current?.children[next]?.focus({ preventScroll: true });
  };
  const alertsQuery = useGetWorkflowAlertsQuery(principal?.user_id, {
    skip: !admin,
    pollingInterval: 30000,
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnMountOrArgChange: true,
    refetchOnReconnect: true,
  });
  const alerts = admin ? unwrapApi(alertsQuery.currentData) : null;

  // The tabs scroll sideways on a phone, so keep the chosen one in view.
  useEffect(() => {
    tabList.current
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [selectedTab]);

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
          {Array.isArray(alerts) && alerts.length > 0 && (
            <section aria-label="Workflows requiring engineering review" className="mb-2 max-h-32 shrink-0 overflow-y-auto rounded-ctl border border-line bg-surface px-4 py-2 text-ui">
              <h2 className="font-semibold text-ink">Workflows requiring engineering review</h2>
              <ul className="mt-1 space-y-1">
                {alerts.map((alert) => (
                  <li key={alert.run_id}>
                    <Link className="link" to={`/systems/${alert.system_id}/${alert.path}`}>
                      {alert.project} · {alert.section}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
          <div
            ref={tabList}
            role="tablist"
            aria-label="Workspace settings"
            className="flex shrink-0 gap-1 overflow-x-auto border-b border-line [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          >
            {visibleTabs.map(({ id, label }, index) => {
              const active = selectedTab === id;

              return (
                <button
                  key={id}
                  id={`settings-tab-${id}`}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  aria-controls={`settings-panel-${id}`}
                  tabIndex={active ? 0 : -1}
                  onKeyDown={(event) => onTabKey(event, index)}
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
            id={`settings-panel-${selectedTab}`}
            role="tabpanel"
            aria-labelledby={`settings-tab-${selectedTab}`}
            tabIndex={-1}
            data-lifecycle-scroll
            className="mt-4 min-h-0 flex-1 overflow-y-auto"
          >
            {selectedTab === "people" && (
              <WorkspacePeople />
            )}
            {selectedTab === "region" && (
              <AboutRegion />
            )}
            {selectedTab === "roles" && <WorkspaceRoleAccess key={workspace.workspaceKey} workspace={workspace} />}
          </div>
        </section>
      </article>
    </div>
  );
}
