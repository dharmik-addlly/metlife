import { useEffect, useRef, useState } from "react";
import { LockClosedIcon } from "@heroicons/react/24/outline";
import {
  approverDecisions,
  dataResidency,
  keyDates,
  outOfScope,
  regionDetails,
  repositoryConnection,
  workspace,
  workspacePeople,
} from "../../data/mockData";
import AboutRegion from "./AboutRegion";
import ApproversSubstitutes from "./ApproversSubstitutes";
import PeopleAccess from "./PeopleAccess";
import Repositories from "./Repositories";
import ThemePanel from "./ThemePanel";

const ICON = { strokeWidth: 1.75 };

const tabs = [
  { id: "people", label: "People & access", Panel: PeopleAccess },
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

  // The tabs scroll sideways on a phone, so keep the chosen one in view.
  useEffect(() => {
    tabList.current
      ?.querySelector('[aria-selected="true"]')
      ?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [tab]);

  const [people, setPeople] = useState(() => workspacePeople ?? []);
  const [decisions] = useState(() => approverDecisions ?? []);
  const [connection, setConnection] = useState(() => repositoryConnection);
  const [details, setDetails] = useState(() => regionDetails);

  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-[26px] leading-9 font-semibold tracking-[-0.022em] text-ink">
            Workspace settings <span className="text-ink-3">·</span>{" "}
            {workspace.regionName} <span className="text-ink-3">·</span>{" "}
            {workspace.workspaceName}
          </h1>
          <p className="mt-2 text-[15px] leading-6 text-ink-2">
            Manage access, approvers and repository defaults.
          </p>
        </div>

        <span className="tag shrink-0" data-tone="info">
          <LockClosedIcon
            className="h-3.5 w-3.5 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          {workspace.regionName} workspace · region locked
        </span>
      </header>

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
      >
        {tab === "people" && (
          <PeopleAccess people={people} onPeopleChange={setPeople} />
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
    </div>
  );
}
