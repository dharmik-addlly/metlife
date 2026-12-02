import { useEffect, useRef, useState } from "react";
import { LockClosedIcon } from "@heroicons/react/24/outline";
import {
  approverDecisions,
  dataResidency,
  keyDates,
  outOfScope,
  regionDetails,
  repositoryConnection,
  workspacePeople,
} from "../../data/mockData";
import AboutRegion from "./AboutRegion";
import ApproversSubstitutes from "./ApproversSubstitutes";
import WorkspacePeople from "./WorkspacePeople";
import { useGetWorkspaceMembersQuery } from "../../features/systems/systemsApi";
import { useWorkspaceInfo } from "../../features/systems/useSystems";
import Repositories from "./Repositories";
import ThemePanel from "./ThemePanel";

const ICON = { strokeWidth: 1.75 };

const tabs = [
  { id: "people", label: "People & access", Panel: WorkspacePeople },
  {
    id: "approvers",
    label: "Approvers & substitutes",
    Panel: ApproversSubstitutes,
  },
  { id: "repositories", label: "Repositories", Panel: Repositories },
  { id: "region", label: "About this region", Panel: AboutRegion },
  { id: "theme", label: "Theme", Panel: ThemePanel },
];

/**
 * Workspace settings — one page, five tabs.
 *
 * mockData.js seeds what is shown; the editable parts (people, repository
 * defaults, workspace details) are copied into state here so the dialogs have
 * something real to change. In the full app this is where the settings query
 * and its mutations would live.
 */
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

  const [people] = useState(() => workspacePeople ?? []);
  const [decisions] = useState(() => approverDecisions ?? []);
  const { data: memberData } = useGetWorkspaceMembersQuery();
  const memberCount = memberData?.items?.length ?? people.length;
  const [connection, setConnection] = useState(() => repositoryConnection);
  const [details, setDetails] = useState(() => regionDetails);

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 border-b border-line px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              Workspace settings · {workspace.regionName}
            </p>

            <h1 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Workspace settings
            </h1>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              Manage access, approvers and repository defaults for{" "}
              {workspace.regionName} · {workspace.workspaceName}.
            </p>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span className="tag shrink-0" data-tone="info">
                <LockClosedIcon
                  className="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {workspace.regionName} workspace · region locked
              </span>
            </div>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="People" value={memberCount} />
            <Stat label="Approver roles" value={decisions.length} />
            <Stat
              label="Repositories"
              value={connection.repositories.length}
            />
          </dl>
        </header>

        <section className="border-t border-line px-5 pt-5 pb-6 sm:px-8">
          <div
            ref={tabList}
            role="tablist"
            aria-label="Workspace settings"
            className="flex gap-1 overflow-x-auto border-b border-line [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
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
            className="mt-4"
          >
            {tab === "people" && (
              <WorkspacePeople />
            )}
            {tab === "approvers" && (
              <ApproversSubstitutes decisions={decisions} people={people} />
            )}
            {tab === "repositories" && (
              <Repositories
                connection={connection}
                onConnectionChange={setConnection}
              />
            )}
            {tab === "region" && (
              <AboutRegion
                details={details}
                onDetailsChange={setDetails}
                residency={dataResidency}
                dates={keyDates}
                excluded={outOfScope}
              />
            )}
            {tab === "theme" && <ThemePanel />}
          </div>
        </section>
      </article>
    </div>
  );
}

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}
