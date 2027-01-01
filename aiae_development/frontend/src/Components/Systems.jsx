import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ChatBubbleLeftRightIcon,
  CheckIcon,
  BookOpenIcon,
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
  STAGE_LABELS,
} from "../features/systems/systemMappers";
import EmptyState from "../util/EmptyState";
import Drawer from "../util/Drawer";
import Pagination, { usePagination } from "../util/Pagination";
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

function SystemCard({ system }) {
  return <article className="group relative flex min-w-0 flex-col overflow-hidden rounded-card border border-line bg-surface transition-colors duration-150 hover:border-line-strong focus-within:ring-2 focus-within:ring-focus">
    {system.canOpen !== false && <Link to={`/systems/${system.id}`} aria-label={`Open ${system.name}`} className="absolute inset-0 rounded-card">
      <span className="sr-only">Open {system.name}</span>
    </Link>}
    <div className="min-w-0 flex-1 p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="tag" data-tone={system.projectStatus === "complete" ? "success" : undefined}>{system.projectStatusLabel}</span>
        <span className="type-caption" title={system.note}>{system.note}</span>
      </div>
      <h3 className="mt-3 min-h-10 line-clamp-2 break-words text-sm font-semibold leading-5 text-ink" title={system.name}>{system.name}</h3>
      <p className="type-subtitle mt-1 min-h-10 line-clamp-2" title={system.summary}>{system.summary}</p>
      <p className="mt-3 truncate text-ui text-ink-2" title={system.stage}>Stage · {system.stage}</p>
    </div>
    <div className="flex min-w-0 items-center justify-between gap-2 border-t border-line px-4 py-3">
      <span className="type-caption truncate" title={system.owner}>{system.owner}</span>
      {system.canOpen !== false ? <Link to={`/systems/${system.id}`} className="link-btn relative z-10 shrink-0 text-ui" aria-label={`Open project ${system.name}`}>
        Open project
      </Link> : <span className="type-caption">Access restricted</span>}
    </div>
  </article>;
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
    key: "status",
    type: "select",
    label: "Status",
    options: ["All statuses", "Active", "Complete", "Inactive"],
    defaultValue: "All statuses",
  },
];

const matchField = (system, key, value) => {
  if (key === "stage") return value === "All stages" || system.stage === value;
  if (key === "status") return value === "All statuses" || system.projectStatusLabel === value;

  return true; // free-text queries are matched by the caller
};

function SystemsTable({ rows, resetKey }) {
  const pagination = usePagination(rows.length, resetKey);
  const pageRows = rows.slice(pagination.from, pagination.to);
  return (
    <div className="overflow-hidden rounded-card border border-line bg-surface [&_thead_th:last-child]:text-right">
      <SettingsTable ariaLabel="Projects" head={["Project", "Stage", "Status", "Actions"]} minWidth={620} rowOffset={pagination.from}>
            {pageRows.map((system) => (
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
                  <span className="tag" data-tone={system.projectStatus === "inactive" ? undefined : system.projectStatus === "complete" ? "success" : "info"}>
                    {system.projectStatusLabel}
                  </span>
                </td>

                <td className="px-5 py-3 text-right whitespace-nowrap">
                  {system.canOpen !== false ? <Link to={`/systems/${system.id}`} className="link-btn text-[13px]">Open project</Link>
                    : <span className="type-caption">Access restricted</span>}
                </td>
              </tr>
            ))}
      </SettingsTable>
      {rows.length > 10 && <Pagination {...pagination} total={rows.length} onPage={pagination.setPage}
        onPageSize={pagination.setPageSize} noun="projects" />}
    </div>
  );
}

function SystemsRegistry({ registry, onGettingStarted }) {
  const { systems, isLoading, isError, refetch } = registry;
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
        system.projectStatusLabel,
      ]
        .join(" ")
        .toLowerCase()
        .includes(q);

    return (
      hitText &&
      filterFields.every((f) => matchField(system, f.key, filters[f.key]))
    );
  }).sort((a, b) => {
    const ta = a.updatedAt ? Date.parse(a.updatedAt) : 0;
    const tb = b.updatedAt ? Date.parse(b.updatedAt) : 0;
    return tb - ta;
  });

  const clearFilters = () => {
    setFilters(Object.fromEntries(filterFields.map((field) => [field.key, field.defaultValue])));
  };

  return (
    <section aria-labelledby="systems-registry">
      <header className="flex flex-wrap items-center justify-between gap-4" style={{backgroundColor: "transparent"}}>
        <div>
          <h1 id="systems-registry" className="type-page-title">Projects</h1>
          {!isLoading && <p className="type-subtitle mt-1 text-ink-3">
            {isError ? "Manage the projects in your workspace." :
              `${workspace.workspaceName} · ${systems.length} ${systems.length === 1 ? "project" : "projects"}`}
          </p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {systems.length > 0 && <button type="button" onClick={onGettingStarted} className="btn btn--secondary">
            <BookOpenIcon className="size-4 shrink-0" aria-hidden="true" {...ICON} />
            Getting started
          </button>}
          {!isLoading && !isError && <button onClick={() => navigate("/systems/new")} type="button" className="btn btn--primary">
          <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <span>New project</span>
          </button>}
        </div>
      </header>
      {isLoading ? <div className="mt-5"><LoaderStatus title="Loading your workspace…" /></div>
        : isError ? <div className="mt-5"><EmptyState
          icon={MagnifyingGlassIcon} title="Projects could not be loaded"
          description="Check that the backend is running, then try again."
          action={{ label: "Try again", onClick: () => refetch() }} />
        </div> : <>
          <section className="mt-6" aria-labelledby="projects-list">
            <h2 id="projects-list" className="sr-only">Project list</h2>
            {systems.length > 0 && <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="relative w-full sm:max-w-[320px]">
                <MagnifyingGlassIcon className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-3" aria-hidden="true" />
                <input type="search" aria-label="Search projects" placeholder="Search projects" value={filters.q}
                  onChange={(event) => setFilter("q", event.target.value)} className="field pl-9" />
              </div>
              <div className="flex flex-wrap items-center gap-2.5">
                {visible.length !== systems.length && <span className="type-caption">{visible.length} of {systems.length} projects</span>}
                <FilterBar fields={filterFields.filter((field) => field.key !== "q")} value={filters} onChange={setFilter}
                  onClear={clearFilters} align="end" width={360} />
                <div className="flex rounded-ctl border border-line bg-surface p-0.5" role="group" aria-label="View">
                  {[{ id: "cards", label: "Cards", Icon: Squares2X2Icon }, { id: "table", label: "Table", Icon: TableCellsIcon }].map(({ id, label, Icon }) => (
                    <button key={id} type="button" aria-pressed={view === id} onClick={() => setView(id)}
                      className={`flex h-9 items-center gap-1.5 rounded-ctl px-3 text-ui transition-colors ${view === id ? "bg-blue-25 font-semibold text-primary-ink" : "text-ink-2 hover:text-ink"}`}>
                      <Icon className="size-4" aria-hidden="true" {...ICON} />{label}
                    </button>
                  ))}
                </div>
              </div>
            </div>}
            {visible.length === 0 ? <EmptyState icon={systems.length ? MagnifyingGlassIcon : FolderOpenIcon}
              className="min-h-[280px] justify-center"
              title={systems.length ? "No projects match these filters" : "No projects yet"}
              description={systems.length ? "Clear the search or choose a different stage or status." : "Create your first project to get started."}
              action={!systems.length ? { label: "New project", onClick: () => navigate("/systems/new") } : {
                label: "Clear filters", onClick: clearFilters,
              }} /> : view === "table" ? <SystemsTable rows={visible} resetKey={JSON.stringify(filters)} /> :
              <div className="@container/project-cards">
                <div className="grid auto-rows-fr grid-cols-1 gap-3 @min-[480px]/project-cards:grid-cols-[repeat(var(--columns-2),minmax(0,1fr))] @min-[720px]/project-cards:grid-cols-[repeat(var(--columns-3),minmax(0,1fr))] @min-[940px]/project-cards:grid-cols-[repeat(var(--columns-4),minmax(0,1fr))] @min-[1140px]/project-cards:grid-cols-[repeat(var(--columns-5),minmax(0,1fr))]"
                  style={{ ...Object.fromEntries([2, 3, 4, 5].map((count) => [`--columns-${count}`, Math.min(visible.length, count)])),
                    maxWidth: Math.min(visible.length, 5) * 300 + (Math.min(visible.length, 5) - 1) * 12 }}>
                  {visible.map((system) => <SystemCard key={system.id} system={system} />)}
                </div>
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

function GettingStartedGuide() {
  return <div className="@container/getting-started">
        <section className="border-b border-line pb-6">
          <h3 className="type-section-title">
            How AIAE works
          </h3>
          <div className="mt-5 grid grid-cols-1 gap-x-5 gap-y-5 @min-[520px]/getting-started:grid-cols-2 @min-[860px]/getting-started:grid-cols-3">
            {steps.map((step) => <StepCard key={step.n} {...step} />)}
          </div>
          <p className="type-subtitle mt-5 text-ink-3">
            Named people review Context, Requirements, Design and Handover. MetLife owns formal QA, UAT and acceptance after handover.
          </p>
        </section>

        <section className="pt-7">
          <div className="flex items-start gap-3.5">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600">
              <ListBulletIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </span>
            <div className="min-w-0">
              <h3 className="type-section-title">
                Prepare before you start
              </h3>
              <p className="type-subtitle mt-1 text-ink-3">
                Start with the inputs you have. AIAE asks for what is missing; unresolved required information holds the affected work.
              </p>
            </div>
          </div>
          <div className="mt-6 grid gap-6 @min-[720px]/getting-started:grid-cols-2">
            <PrepareList title="Most useful" checked />
            <PrepareList title="Helpful" checked={false} />
          </div>
        </section>
  </div>;
}

export default function Systems() {
  const navigate = useNavigate();
  const registry = useSystems();
  const [guideOpen, setGuideOpen] = useState(false);
  const hasProjects = registry.systems.length > 0;
  const newWorkspace = !registry.isLoading && !registry.isError && !hasProjects;
  return (
    <div className="min-h-[calc(100dvh-3.5rem)] min-w-0 bg-[var(--bg-review-canvas)] px-5 py-6 sm:px-8">
      {!newWorkspace && <SystemsRegistry registry={registry} onGettingStarted={() => setGuideOpen(true)} />}
      {newWorkspace && <section aria-labelledby="getting-started-title" className="rounded-card border border-line bg-surface p-5">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <h1 id="getting-started-title" className="type-section-title">Getting started with AIAE</h1>
          <button type="button" className="btn btn--primary" onClick={() => navigate("/systems/new")}>
            <PlusIcon className="size-4 shrink-0" aria-hidden="true" {...ICON} />
            New project
          </button>
        </div>
        <GettingStartedGuide />
      </section>}
      {hasProjects && guideOpen && <Drawer title="Getting started with AIAE" width={640} onClose={() => setGuideOpen(false)}
        footer={<button type="button" className="btn btn--secondary" onClick={() => setGuideOpen(false)}>Close</button>}>
        <GettingStartedGuide />
      </Drawer>}
    </div>
  );
}
