import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRightIcon, CheckBadgeIcon, InboxIcon } from "@heroicons/react/24/outline";
import { useGetApprovalInboxQuery } from "../features/systems/approvalInboxApi";
import EmptyState from "../util/EmptyState";
import Pagination, { usePagination } from "../util/Pagination";
import { SettingsTable } from "./settings/SettingsPanel";

const tabs = [
  { id: "for_you", label: "For you", empty: "No approvals assigned to you" },
  { id: "waiting", label: "Waiting for others", empty: "No approvals waiting for others" },
  { id: "completed", label: "Completed", empty: "No decisions recorded yet" },
];
const states = {
  approved: "Approved",
  changes_requested: "Changes requested",
  rejected: "Rejected",
};
const dateFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
});

function ReviewRow({ item, tab, rowNumber }) {
  const completed = tab === "completed";
  const person = completed ? item.decided_by?.name
    : tab === "waiting" ? item.reviewers.map(({ name }) => name).join(", ") || "No eligible reviewer"
      : item.requested_by?.name;
  const action = tab === "for_you" ? "Review" : completed ? "View" : "Open";
  return (
    <tr className="border-b border-line last:border-0 hover:bg-blue-25">
      <td className="w-14 px-4 py-3 text-xs tabular-nums text-ink-3">{rowNumber}</td>
      <td className="px-5 py-3">
        <p className="font-semibold text-ink">{item.section}</p>
        <p className="mt-0.5 text-xs text-ink-3">Version {item.revision}</p>
      </td>
      <td className="px-5 py-3">
        <p className="font-medium text-ink">{item.project_name}</p>
        {!item.href && completed && <p className="mt-0.5 text-xs text-ink-3">Project version {item.project_version}</p>}
      </td>
      <td className="px-5 py-3 text-ink-2">
        {person && <p>{person}</p>}
        <time className="text-xs text-ink-3 whitespace-nowrap" dateTime={item.occurred_at}>
          {dateFormat.format(new Date(item.occurred_at))}
        </time>
      </td>
      {completed && <td className="px-5 py-3">
        <span className={item.status === "approved" ? "text-success-700" : "text-ink-2"}>
          {states[item.status]}
        </span>
      </td>}
      <td className="px-5 py-3 text-right whitespace-nowrap">
        {item.href ? (
          <Link to={item.href} className="btn btn--sm btn--secondary"
            aria-label={`${action} ${item.section}, version ${item.revision}, ${item.project_name}`}>
            {action}
            <ArrowRightIcon className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
          </Link>
        ) : <span className="text-xs text-ink-3">Previous project version</span>}
      </td>
    </tr>
  );
}

export default function Approvals() {
  const [active, setActive] = useState("for_you");
  const [project, setProject] = useState("");
  const [search, setSearch] = useState("");
  const { data, isError, isFetching, refetch } = useGetApprovalInboxQuery(undefined, {
    refetchOnMountOrArgChange: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    pollingInterval: 30000,
    skipPollingIfUnfocused: true,
  });
  const tab = tabs.find(({ id }) => id === active);
  const rows = data?.[active] ?? [];
  const projects = [...new Map(
    tabs.flatMap(({ id }) => (data?.[id] ?? []).map((item) => [item.project_id, item.project_name])),
  )].sort(([, a], [, b]) => a.localeCompare(b));
  const selectedProject = projects.some(([id]) => id === project) ? project : "";
  const query = search.trim().toLowerCase();
  const filtered = rows.filter((item) => (
    (!selectedProject || item.project_id === selectedProject) &&
    (!query || [item.section, item.project_name, `version ${item.revision}`,
      item.requested_by?.name, item.decided_by?.name, ...item.reviewers.map(({ name }) => name),
    ].join(" ").toLowerCase().includes(query))
  ));
  const pagination = usePagination(filtered.length, JSON.stringify([active, selectedProject, query]));
  const { page, pageCount, from, to, pageSize, setPage, setPageSize } = pagination;
  const completed = active === "completed";
  const head = [
    "Review", "Project",
    completed ? "Decided by" : active === "waiting" ? "Waiting for" : "Requested by",
    ...(completed ? ["Decision"] : []), "Actions",
  ];

  return (
    <article className="card overflow-hidden">
      <header className="border-b border-line px-5 py-5 sm:px-8">
        <h1 className="type-page-title">Approvals</h1>
        <p className="type-subtitle mt-1">Review requests and decisions across the projects you can access.</p>
      </header>
      <section className="px-5 py-5 sm:px-8">
        <div role="group" aria-label="Approval views" className="flex flex-wrap gap-x-2 border-b border-line">
          {tabs.map(({ id, label }) => (
            <button key={id} type="button" aria-pressed={active === id} onClick={() => setActive(id)}
              className={`-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm ${
                active === id ? "border-primary font-semibold text-ink" : "border-transparent font-medium text-ink-2 hover:text-ink"
              }`}>
              {label}
              {data && <span className={`rounded-full px-1.5 py-0.5 text-xs tabular-nums ${
                active === id ? "bg-primary text-on-solid" : "bg-n-100 text-ink-2"
              }`}>{data[id].length}</span>}
            </button>
          ))}
        </div>

        {isError && (
          <div role="alert" className="my-4 flex flex-wrap items-center justify-between gap-3 rounded-card border border-line px-4 py-3 text-sm">
            <p className="text-ink-2">{data ? "Couldn’t refresh approvals. Showing the last loaded results." : "Couldn’t load approvals."}</p>
            <button type="button" className="btn btn--sm btn--secondary" onClick={refetch} disabled={isFetching}>
              {isFetching ? "Refreshing…" : "Retry"}
            </button>
          </div>
        )}
        {!data && !isError && <p role="status" className="px-3 py-6 text-sm text-ink-3">Loading approvals…</p>}

        {data && (rows.length === 0 ? (
          <EmptyState className="mt-4" size="sm" icon={completed ? CheckBadgeIcon : InboxIcon} title={tab.empty}
            action={{ label: "View projects", to: "/systems" }} />
        ) : (
          <div className="mt-4 overflow-hidden rounded-card border border-line">
            <div className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-3">
              <label className="min-w-44 max-w-xs grow text-xs font-medium text-ink-2">
                Search reviews
                <input type="search" className="field mt-1" value={search}
                  onChange={(event) => setSearch(event.target.value)} placeholder="Search by stage or person" />
              </label>
              <div className="min-w-44 max-w-xs grow text-xs font-medium text-ink-2">
                <label htmlFor="approval-project">Project</label>
                <select id="approval-project" className="field mt-1" value={selectedProject} onChange={(event) => setProject(event.target.value)}>
                  <option value="">All projects</option>
                  {projects.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                </select>
              </div>
              {(search || selectedProject) && <button type="button" className="btn btn--secondary"
                onClick={() => { setSearch(""); setProject(""); }}>Clear filters</button>}
            </div>
            <SettingsTable rowOffset={from} head={head} minWidth={680} ariaLabel={tab.label}>
              {filtered.length ? filtered.slice(from, to).map((item) => (
                <ReviewRow key={item.id} item={item} tab={active} />
              )) : <tr><td colSpan={head.length} className="px-5 py-8 text-center text-sm text-ink-3">No approvals match these filters.</td></tr>}
            </SettingsTable>
            {filtered.length > 0 && <Pagination page={page} pageCount={pageCount} from={from} to={to}
              total={filtered.length} pageSize={pageSize} onPage={setPage} onPageSize={setPageSize} noun="reviews" />}
          </div>
        ))}
      </section>
    </article>
  );
}
