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

function SystemCard({ system }) {
  return (
    <article className="card group relative flex flex-col p-5 transition-colors duration-150 hover:border-line-strong focus-within:ring-2 focus-within:ring-focus">
      <Link
        to={`/systems/${system.id}`}
        aria-label={`Open ${system.name}`}
        className="absolute inset-0 rounded-card"
      >
        <span className="sr-only">Open {system.name}</span>
      </Link>

      <div className="flex items-start justify-between gap-3">
        <h3 className="text-[15px] leading-5 font-semibold tracking-[-0.01em] text-ink">
          {system.name}
        </h3>
        <span className="tag shrink-0">{system.release}</span>
      </div>

      <p className="mt-2.5 line-clamp-2 text-[13px] leading-5 text-ink-2">
        {system.summary}
      </p>

      <p className="mt-3 flex items-center gap-2 text-[13px] font-semibold text-ink-2">
        <span
          aria-hidden="true"
          className="h-2 w-2 rounded-full bg-success-600"
        />
        {system.health} · {system.stage}
      </p>

      <div className="mt-5 flex items-end justify-between gap-4">
        <div>
          <p className="text-[30px] leading-9 font-semibold tracking-[-0.02em] text-ink">
            {system.workingVersionNo ?? 1}
          </p>
          <p className="text-[13px] text-ink-3">working version</p>
        </div>
        <p className="max-w-[140px] text-right text-[13px] leading-5 text-ink-3">
          {system.note}
        </p>
      </div>

      <div className="mt-4 flex items-center justify-between gap-3 border-t border-line pt-3.5">
        <Link
          to={`/systems/${system.id}`}
          className="link-btn relative z-10 text-[13px]"
          aria-label={`Open project ${system.name}`}
        >
          Open project
        </Link>
        <span className="text-[13px] text-ink-3">{system.owner}</span>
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
  const head = ["Project", "Stage", "Health", "Version", ""];

  return (
    <div className="card mt-4 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left">
          <thead>
            <tr className="border-b border-line bg-n-25">
              {head.map((h) => (
                <th
                  key={h}
                  scope="col"
                  className="eyebrow px-4 py-2.5 whitespace-nowrap"
                >
                  {h}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {rows.map((system) => (
              <tr
                key={system.id}
                className="border-b border-line last:border-0 hover:bg-blue-25"
              >
                <td className="px-4 py-3">
                  <p className="text-sm leading-5 font-semibold text-ink">
                    {system.name}
                  </p>
                  <p className="mt-0.5 max-w-[420px] truncate text-xs leading-5 text-ink-3">
                    {system.summary}
                  </p>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="tag">{system.stage}</span>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-2 text-[13px] text-ink-2">
                    <span
                      aria-hidden="true"
                      className="h-2 w-2 rounded-full bg-success-600"
                    />
                    {system.health}
                  </span>
                </td>

                <td className="px-4 py-3 whitespace-nowrap">
                  <span className="flex items-center gap-3">
                    <span className="text-sm font-semibold tabular-nums text-ink">
                      {system.workingVersionNo ?? 1}
                    </span>
                    <span className="text-xs text-ink-3">working</span>
                  </span>
                </td>

                <td className="px-4 py-3 text-right whitespace-nowrap">
                  <Link to={`/systems/${system.id}`} className="link-btn text-[13px]">Open project</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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

  if (isLoading) {
    return (
      <section aria-labelledby="systems-registry">
        <div className="card flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-6">
          <div>
            <h1 id="systems-registry" className="text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink sm:text-[24px] sm:leading-8">
              Your projects
            </h1>
            <p className="mt-1 text-[13px] leading-5 text-ink-3">
              Loading your workspace…
            </p>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((key) => (
            <div key={key} className="card h-[196px] animate-pulse bg-n-50" />
          ))}
        </div>
      </section>
    );
  }

  if (isError) {
    return (
      <section aria-labelledby="systems-registry">
        <header className="card px-5 py-5 sm:px-6">
          <h1 id="systems-registry" className="text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink sm:text-[24px] sm:leading-8">Your projects</h1>
          <p className="mt-1.5 text-[13px] leading-5 text-ink-2">Manage the projects in your workspace.</p>
        </header>
        <EmptyState
          className="mt-4"
          icon={MagnifyingGlassIcon}
          title="Projects could not be loaded"
          description="Check that the backend is running, then try again."
          action={{ label: "Try again", onClick: () => refetch() }}
        />
      </section>
    );
  }

  return (
    <section aria-labelledby="systems-registry">
      <div className="card flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-6">
        <div>
          <h1 id="systems-registry" className="text-[22px] leading-7 font-semibold tracking-[-0.02em] text-ink sm:text-[24px] sm:leading-8">
            Your projects
          </h1>
          <p className="mt-1 text-[13px] leading-5 text-ink-3">
            {workspace.regionName} · {workspace.workspaceName} · {systems.length} {systems.length === 1 ? "project" : "projects"}
          </p>
        </div>
        <button  onClick={() => navigate("/systems/new")} type="button" className="btn btn--primary">
          <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
          <span>New project</span>
        </button>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {registryStats(systems).map((item) => (
          <div key={item.label} className="card px-5 py-4">
            <p className="text-[13px] leading-5 text-ink-2">{item.label}</p>
            <p className="mt-1.5 text-[30px] leading-9 font-semibold tracking-[-0.02em] text-ink">
              {item.value}
            </p>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-3">{item.foot}</p>
          </div>
        ))}
      </div>

      {/* Filter panel + view switch */}
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2.5">
        <FilterBar
          fields={filterFields}
          value={filters}
          onChange={setFilter}
          onClear={() =>
            setFilters(Object.fromEntries(filterFields.map((f) => [f.key, f.defaultValue])))
          }
          align="end"
          width={360}
        />

        {/* Cards / Table view switch */}
        <div
          className="flex rounded-ctl bg-n-100 p-0.5"
          role="group"
          aria-label="View"
        >
          {[
            { id: "cards", label: "Cards", Icon: Squares2X2Icon },
            { id: "table", label: "Table", Icon: TableCellsIcon },
          ].map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              aria-pressed={view === id}
              onClick={() => setView(id)}
              className={`flex h-10 items-center gap-1.5 rounded-[5px] pointer-fine:md:h-8 px-3 text-[13px] transition-colors duration-150 ${
                view === id
                  ? "bg-surface font-semibold text-ink shadow-xs"
                  : "font-medium text-ink-2 hover:text-ink"
              }`}
            >
              <Icon className="h-4 w-4" aria-hidden="true" {...ICON} />
              {label}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <EmptyState
          className="mt-4"
          icon={MagnifyingGlassIcon}
          title={systems.length ? "No projects match these filters" : "No projects yet"}
          description={systems.length ? "Clear the search or pick a different stage, health or role." : "Create your first project to get started."}
          action={!systems.length ? { label: "New project", onClick: () => navigate("/systems/new") } : {
            label: "Clear filters",
            onClick: () =>
              setFilters(
                Object.fromEntries(
                  filterFields.map((f) => [f.key, f.defaultValue]),
                ),
              ),
          }}
        />
      ) : view === "table" ? (
        <SystemsTable rows={visible} />
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {visible.map((system) => (
            <SystemCard key={system.id} system={system} />
          ))}
        </div>
      )}
    </section>
  );
}

function StepCard({ n, phase, title, icon: Icon, tone }) {
  return (
    <article className="card card--flush flex items-start gap-3.5 px-4 py-3.5">
      <span
        className={`grid h-11 w-11 shrink-0 place-items-center rounded-[8px] ${tileTone[tone]}`}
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
    <div className="flex flex-col gap-5">
      <SystemsRegistry />

      <section aria-labelledby="getting-started" className="mt-2 flex flex-col gap-4 border-t border-line pt-5">
        <h2 id="getting-started" className="eyebrow text-ink-3">Getting started</h2>

        <section className="rounded-xl border border-line bg-surface px-6 py-7 sm:px-8 sm:py-8">
          <h3 className="text-[17px] leading-6 font-semibold tracking-[-0.012em] text-ink">
            How AIAE works
          </h3>
          <div className="mt-3.5 grid grid-cols-1 gap-3 xl:grid-cols-2">
            {steps.map((step) => <StepCard key={step.n} {...step} />)}
          </div>
          <p className="mt-3 text-[13px] leading-5 text-ink-3">
            Named people review Context, Requirements, Design and Handover. MetLife owns formal QA, UAT and acceptance after handover.
          </p>
        </section>

        <section className="card px-6 py-6 sm:px-7">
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
          <div className="mt-6 grid grid-cols-1 gap-8 md:grid-cols-2">
            <PrepareList title="Most useful" checked />
            <PrepareList title="Helpful" checked={false} />
          </div>
        </section>
      </section>
    </div>
  );
}