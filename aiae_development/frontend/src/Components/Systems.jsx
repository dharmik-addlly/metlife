import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ChatBubbleLeftRightIcon,
  CheckIcon,
  ClipboardDocumentCheckIcon,
  ComputerDesktopIcon,
  DocumentArrowUpIcon,
  FolderOpenIcon,
  ListBulletIcon,
  MagnifyingGlassIcon,
  PlusIcon,
  ShareIcon,
  Squares2X2Icon,
  TableCellsIcon,
} from "@heroicons/react/24/outline";
import { useSystems, useWorkspaceInfo } from "../features/systems/useSystems";
import {
  ROLE_LABELS,
  STAGE_LABELS,
} from "../features/systems/systemMappers";
import EmptyState from "../util/EmptyState";
import FilterBar from "../util/FilterBar";
import { LoaderStatus } from "../util/Loader";
import { SettingsTable } from "./settings/SettingsPanel";

const ICON = { strokeWidth: 1.75 };

const steps = [
  { n: 1, phase: "Define", title: "Context", icon: DocumentArrowUpIcon, tone: "blue" },
  { n: 2, phase: "Define", title: "Requirements", icon: ClipboardDocumentCheckIcon, tone: "success" },
  { n: 3, phase: "Create", title: "Design & plan", icon: ShareIcon, tone: "ai" },
  { n: 4, phase: "Create", title: "Build", icon: ComputerDesktopIcon, tone: "ai" },
  { n: 5, phase: "Review", title: "Development checks", icon: ChatBubbleLeftRightIcon, tone: "success" },
  { n: 6, phase: "Review", title: "Handover", icon: FolderOpenIcon, tone: "warning" },
];

const tileTone = {
  blue: "bg-blue-50 text-blue-600",
  ai: "bg-ai-50 text-ai-600",
  warning: "bg-warning-50 text-warning-600",
  success: "bg-success-50 text-success-600",
};

const prepareMostUseful = [
  { label: "Business requirements and workflows", detail: "Goals, scope, journeys and expected results." },
  { label: "Permitted sources and field mappings", detail: "Approved test data, source fields and their meanings." },
  { label: "Consent and business rules", detail: "Consent by channel, contact limits and routing decisions." },
  { label: "Supplied API contracts", detail: "Interfaces and data contracts where relevant." },
];

const prepareHelpful = [
  "Meeting notes, call transcripts and chat exports",
  "Approved message templates",
  "KPIs and baseline",
  "Existing test cases and expected outcomes",
];

/** Headline tiles for projects that exist in the backend today. */
function registryStats(systems) {
  return [
    {
      label: "In progress",
      value: systems.filter(
        (system) => system.status === "active" && !["live", "monitoring"].includes(system.currentStage),
      ).length,
      foot: "Active work",
    },
    {
      label: "Live",
      value: systems.filter((system) => ["live", "monitoring"].includes(system.currentStage)).length,
      foot: "In production",
    },
    {
      label: "Paused",
      value: systems.filter((system) => system.status === "paused").length,
      foot: "Not being worked on",
    },
    {
      label: "Archived",
      value: systems.filter((system) => system.status === "archived").length,
      foot: "Read-only history",
    },
  ];
}

function SystemCard({ system, compact = false }) {
  return (
    <article className={`group relative overflow-hidden rounded-card border border-line bg-surface transition-colors duration-150 hover:border-line-strong focus-within:ring-2 focus-within:ring-focus ${compact ? "md:grid md:grid-cols-[minmax(0,1fr)_minmax(240px,0.45fr)]" : "flex flex-col"}`}>
      <Link to={`/systems/${system.id}`} aria-label={`Open ${system.name}`} className="absolute inset-0 rounded-card">
        <span className="sr-only">Open {system.name}</span>
      </Link>
      <div className="min-w-0 p-5">
        <div className="flex items-start justify-between gap-3">
          <h3 className="min-w-0 break-words text-[15px] font-semibold leading-5 tracking-[-0.01em] text-ink">{system.name}</h3>
          <span className="tag shrink-0">{system.release}</span>
        </div>
        <p className="mt-2.5 line-clamp-2 text-[13px] leading-5 text-ink-2">{system.summary}</p>
        <p className="mt-3 flex items-center gap-2 text-[13px] font-semibold text-ink-2">
          <span aria-hidden="true" className="h-2 w-2 shrink-0 rounded-full bg-success-600" />
          {system.health} · {system.stage}
        </p>
      </div>
      <div className={`flex min-w-0 flex-col border-line px-5 pb-4 ${compact ? "border-t pt-4 md:border-t-0 md:border-l md:pt-5" : "mt-auto border-t pt-4"}`}>
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-[24px] font-semibold leading-7 tracking-[-0.02em] text-ink">{system.workingVersionNo ?? 1}</p>
            <p className="mt-0.5 text-[13px] text-ink-3">working version</p>
          </div>
          <p className="max-w-[160px] break-words text-right text-[13px] leading-5 text-ink-3">{system.note}</p>
        </div>
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3.5">
          <Link to={`/systems/${system.id}`} className="link-btn relative z-10 text-[13px]" aria-label={`Open project ${system.name}`}>
            Open project
          </Link>
          <span className="text-[13px] text-ink-3">{system.owner}</span>
        </div>
      </div>
    </article>
  );
}

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search projects",
    placeholder: "Search projects",
    defaultValue: "",
  },
  {
    key: "stage",
    type: "select",
    label: "Stage",
    options: ["All stages", ...Object.values(STAGE_LABELS)],
    defaultValue: "All stages",
  },
  {
    key: "health",
    type: "select",
    label: "Health",
    options: ["All health", "Healthy", "Paused", "Archived"],
    defaultValue: "All health",
  },
  {
    key: "owner",
    type: "select",
    label: "Your role",
    options: ["All roles", ...Object.values(ROLE_LABELS)],
    defaultValue: "All roles",
  },
];

const matchField = (system, key, value) => {
  if (key === "stage") return value === "All stages" || system.stage === value;
  if (key === "health") return value === "All health" || system.health === value;
  if (key === "owner") {
    return value === "All roles" || system.ownerRoles.includes(value);
  }

  return true; // free-text queries are matched by the caller
};

function SystemsTable({ rows }) {
  return (
    <div className="overflow-hidden rounded-card border border-line [&_thead_th:last-child]:text-right">
      <SettingsTable ariaLabel="Projects" head={["Project", "Stage", "Health", "Version", "Actions"]} minWidth={720}>
            {rows.map((system) => (
              <tr
                key={system.id}
                className="border-b border-line last:border-0 hover:bg-blue-25"
              >
                <td className="px-5 py-3">
                  <p className="text-sm leading-5 font-semibold text-ink">
                    {system.name}
                  </p>
                  <p className="mt-0.5 max-w-[420px] truncate text-xs leading-5 text-ink-3">
                    {system.summary}
                  </p>
                </td>

                <td className="px-5 py-3 whitespace-nowrap">
                  <span className="tag">{system.stage}</span>
                </td>

                <td className="px-5 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-2 text-[13px] text-ink-2">
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 rounded-full bg-success-600"
                    />
                    {system.health}
                  </span>
                </td>

                <td className="px-5 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-3">
                    <span className="text-sm font-semibold tabular-nums text-ink">
                      {system.workingVersionNo ?? 1}
                    </span>
                    <span className="text-xs text-ink-3">working</span>
                  </span>
                </td>

                <td className="px-5 py-3 text-right whitespace-nowrap">
                  <Link to={`/systems/${system.id}`} className="link-btn text-[13px]">Open project</Link>
                </td>
              </tr>
            ))}
      </SettingsTable>
    </div>
  );
}

function SystemsRegistry() {
  const { systems, isLoading, isError, refetch } = useSystems();
  const workspace = useWorkspaceInfo();
  const [view, setView] = useState("cards");
  const [filters, setFilters] = useState(() =>
    Object.fromEntries(filterFields.map((f) => [f.key, f.defaultValue])),
  );
  const navigate = useNavigate();
  const setFilter = (key, value) =>
    setFilters((prev) => ({ ...prev, [key]: value }));

  const visible = systems.filter((system) => {
    const q = filters.q.trim().toLowerCase();
    const hitText =
      !q ||
      [
        system.name,
        system.summary,
        system.stage,
        system.health,
        ...system.ownerRoles,
      ]
        .join(" ")
        .toLowerCase()
        .includes(q);

    return (
      hitText &&
      filterFields.every((f) => matchField(system, f.key, filters[f.key]))
    );
  });

  return (
    <section aria-labelledby="systems-registry">
      <header className="flex flex-wrap items-center justify-between gap-4 px-5 py-6 sm:px-8 sm:py-7">
        <div>
          <h1 id="systems-registry" className="text-[22px] font-semibold leading-7 tracking-[-0.02em] text-ink sm:text-[24px] sm:leading-8">Your projects</h1>
          {!isLoading && <p className="mt-1 text-[13px] leading-5 text-ink-3">
            {isError ? "Manage the projects in your workspace." :
              `${workspace.regionName} · ${workspace.workspaceName} · ${systems.length} ${systems.length === 1 ? "project" : "projects"}`}
          </p>}
        </div>
        {!isLoading && !isError && <button onClick={() => navigate("/systems/new")} type="button" className="btn btn--primary">
          <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <span>New project</span>
        </button>}
      </header>
      {isLoading ? <div className="border-t border-line px-5 py-6 sm:px-8"><LoaderStatus title="Loading your workspace…" /></div>
        : isError ? <div className="border-t border-line px-5 py-6 sm:px-8"><EmptyState
          icon={MagnifyingGlassIcon} title="Projects could not be loaded"
          description="Check that the backend is running, then try again."
          action={{ label: "Try again", onClick: () => refetch() }} />
        </div> : <>
          <dl className="grid grid-cols-2 border-y border-line lg:grid-cols-4">
            {registryStats(systems).map((item, index) => <div key={item.label}
              className={`px-5 py-4 sm:px-8 ${index % 2 ? "border-l border-line" : ""} ${index > 1 ? "border-t border-line lg:border-t-0 lg:border-l" : ""}`}>
              <dt className="text-[13px] font-medium leading-5 text-ink-2">{item.label}</dt>
              <dd className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                <span className="text-[26px] font-semibold leading-8 tracking-[-0.02em] text-ink">{item.value}</span>
                <span className="text-[12px] leading-5 text-ink-3">{item.foot}</span>
              </dd>
            </div>)}
          </dl>
          <section className="px-5 py-6 sm:px-8" aria-labelledby="projects-list">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <h2 id="projects-list" className="text-[15px] font-semibold leading-5 text-ink">Projects</h2>
              <div className="flex flex-wrap items-center gap-2.5">
                <FilterBar fields={filterFields} value={filters} onChange={setFilter}
                  onClear={() => setFilters(Object.fromEntries(filterFields.map((f) => [f.key, f.defaultValue])))} align="end" width={360} />
                <div className="flex rounded-ctl bg-n-100 p-0.5" role="group" aria-label="View">
                  {[{ id: "cards", label: "Cards", Icon: Squares2X2Icon }, { id: "table", label: "Table", Icon: TableCellsIcon }].map(({ id, label, Icon }) => (
                    <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)}
                      className={`flex h-10 items-center gap-1.5 rounded-[5px] px-3 text-[13px] transition-colors duration-150 pointer-fine:md:h-8 ${view === id ? "bg-surface font-semibold text-ink shadow-xs" : "font-medium text-ink-2 hover:text-ink"}`}>
                      <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />{label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            {visible.length === 0 ? <EmptyState icon={MagnifyingGlassIcon}
              title={systems.length ? "No projects match these filters" : "No projects yet"}
              description={systems.length ? "Clear the search or pick a different stage, health or role." : "Create your first project to get started."}
              action={!systems.length ? { label: "New project", onClick: () => navigate("/systems/new") } : {
                label: "Clear filters", onClick: () => setFilters(Object.fromEntries(filterFields.map((f) => [f.key, f.defaultValue]))),
              }} /> : view === "table" ? <SystemsTable rows={visible} /> :
              <div className={`grid grid-cols-1 gap-4 ${visible.length > 1 ? "md:grid-cols-2 xl:grid-cols-3" : ""}`}>
                {visible.map((system) => <SystemCard key={system.id} system={system} compact={visible.length === 1} />)}
              </div>}
          </section>
        </>}
    </section>
  );
}

function StepCard({ n, phase, title, icon: Icon, tone }) {
  return (
    <article className="flex min-w-0 items-start gap-3.5 border-l-2 border-line py-1 pl-4">
      <span
        className={`grid h-10 w-10 shrink-0 place-items-center rounded-ctl ${tileTone[tone]}`}
      >
        <Icon className="h-[21px] w-[21px]" aria-hidden="true" {...ICON} />
      </span>

      <div className="min-w-0 flex-1">
        <p className="text-xs leading-4 text-ink-3">{phase}</p>
        <p className="mt-1 flex items-center gap-2 text-sm leading-5 font-semibold tracking-[-0.008em] text-ink">
          <span
            aria-hidden="true"
            className="grid h-[19px] w-[19px] shrink-0 place-items-center rounded-full bg-primary text-[11px] leading-none font-bold text-on-solid"
          >
            {n}
          </span>
          <span className="min-w-0">{title}</span>
        </p>
      </div>

    </article>
  );
}

function PrepareList({ title, checked }) {
  const items = checked ? prepareMostUseful : prepareHelpful;

  return (
    <div>
      <p className="text-[13px] leading-4 font-semibold text-ink-2">{title}</p>
      <ul className="mt-3.5 flex list-none flex-col gap-4 p-0">
        {items.map((item) => {
          const label = checked ? item.label : item;
          const detail = checked ? item.detail : null;

          return (
            <li key={label} className="flex items-start gap-2.5">
              <span
                aria-hidden="true"
                className={`mt-[1px] grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full ${
                  checked
                    ? "border-[1.5px] border-blue-600 text-blue-600"
                    : "border-[1.5px] border-dashed border-line-strong"
                }`}
              >
                {checked && <CheckIcon className="h-3 w-3" {...ICON} />}
              </span>

              <span className="min-w-0">
                <span className="block text-sm leading-5 font-semibold tracking-[-0.006em] text-ink">
                  {label}
                </span>
                {detail && (
                  <span className="mt-0.5 block text-[13px] leading-5 text-ink-3">
                    {detail}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export default function Systems() {
  return (
    <div className="card min-w-0 overflow-hidden">
      <SystemsRegistry />

      <section aria-labelledby="getting-started" className="border-t border-line px-5 py-6 sm:px-8 sm:py-7">
        <h2 id="getting-started" className="eyebrow text-ink-3">Getting started</h2>

        <section className="mt-5 border-b border-line pb-7">
          <h3 className="text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
            How AIAE works
          </h3>
          <div className="mt-5 grid grid-cols-1 gap-x-6 gap-y-5 sm:grid-cols-2 xl:grid-cols-3">
            {steps.map((step) => <StepCard key={step.n} {...step} />)}
          </div>
          <p className="mt-5 text-[13px] leading-5 text-ink-3">
            Named people review Context, Requirements, Design and Handover. MetLife owns formal QA, UAT and acceptance after handover.
          </p>
        </section>

        <section className="pt-7">
          <div className="flex items-start gap-3.5">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600">
              <ListBulletIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <h3 className="text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
                Prepare before you start
              </h3>
              <p className="mt-1 text-[13px] leading-5 text-ink-3">
                Start with the inputs you have. AIAE asks for what is missing; unresolved required information holds the affected work.
              </p>
            </div>
          </div>
          <div className="mt-6 grid grid-cols-1 gap-7 md:grid-cols-2 md:gap-10 [&>div+div]:border-t [&>div+div]:border-line [&>div+div]:pt-6 md:[&>div+div]:border-t-0 md:[&>div+div]:border-l md:[&>div+div]:pt-0 md:[&>div+div]:pl-10">
            <PrepareList title="Most useful" checked />
            <PrepareList title="Helpful" checked={false} />
          </div>
        </section>
      </section>
    </div>
  );
}