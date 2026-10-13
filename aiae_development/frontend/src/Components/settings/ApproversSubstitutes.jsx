import { useState } from "react";
import { CheckBadgeIcon } from "@heroicons/react/24/outline";
import { accessGroups } from "../../data/mockData";
import EmptyState from "../../util/EmptyState";
import FilterBar from "../../util/FilterBar";
import Pagination, { usePagination } from "../../util/Pagination";
import PersonCell from "./PersonCell";
import { SettingsPanel, SettingsTable } from "./SettingsPanel";

const head = ["Decision", "Approver", "Substitute"];

const description =
  "New lead nurturing systems start with these approvers. A substitute can approve while the approver is away. Each system can change its own approvers in its settings.";

const defaults = {
  q: "",
  group: "Any access group",
  substitute: "Any substitute",
};

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search decisions",
    placeholder: "Search by decision or scope…",
  },
  {
    key: "group",
    type: "select",
    label: "Any access group",
    options: ["Any access group", ...accessGroups],
  },
  {
    key: "substitute",
    type: "select",
    label: "Any substitute",
    options: ["Any substitute", "With a substitute", "Without a substitute"],
  },
];

/**
 * Approvers are read-only here: a system picks its own approvers in its own
 * settings, so this list is the workspace default and only reflects the people
 * currently in the workspace.
 */
export default function ApproversSubstitutes({ decisions, people }) {
  const [filters, setFilters] = useState(defaults);
  const rows = decisions ?? [];

  const byId = (id) => (id ? people.find((p) => p.id === id) : undefined);

  const resolved = rows.map((row) => ({
    row,
    approver: byId(row.approverId),
    substitute: byId(row.substituteId),
  }));

  const visible = resolved.filter(({ row, approver, substitute }) => {
    const q = filters.q.trim().toLowerCase();
    if (q && ![row.decision, row.scope].join(" ").toLowerCase().includes(q))
      return false;

    if (filters.group !== defaults.group) {
      const groups = [approver?.accessGroup, substitute?.accessGroup];
      if (!groups.includes(filters.group)) return false;
    }

    if (filters.substitute === "With a substitute" && !substitute) return false;
    if (filters.substitute === "Without a substitute" && substitute)
      return false;

    return true;
  });

  const { page, pageCount, pageSize, setPageSize, from, to, setPage } =
    usePagination(visible.length, filters);
  const current = visible.slice(from, to);

  if (rows.length === 0) {
    return (
      <EmptyState
        icon={CheckBadgeIcon}
        title="No approval decisions yet"
        description="Decisions such as business owner, data owner and security owner appear here. Each one names the approver and, if they have one, a substitute."
      />
    );
  }

  return (
    <SettingsPanel
      title="Approvers and substitutes"
      description={description}
      actions={
        <FilterBar
          fields={filterFields}
          value={filters}
          onChange={(key, value) => setFilters((f) => ({ ...f, [key]: value }))}
          onClear={() => setFilters(defaults)}
          width={360}
        />
      }
    >
      <SettingsTable head={head}>
        {current.length === 0 ? (
          <tr>
            <td
              colSpan={head.length}
              className="px-5 py-10 text-center text-[13px] text-ink-3"
            >
              No decisions match these filters.
            </td>
          </tr>
        ) : (
          current.map(({ row, approver, substitute }) => (
            <tr
              key={row.id}
              className="border-b border-line last:border-0 hover:bg-blue-25"
            >
              <td className="px-5 py-3">
                <p className="text-[13px] leading-5 font-semibold tracking-[0.01em] text-ink uppercase">
                  {row.decision}
                </p>
                <p className="mt-0.5 text-xs leading-4 text-ink-3">
                  {row.scope}
                </p>
              </td>

              <td className="px-5 py-3">
                {approver ? (
                  <PersonCell person={approver} note={personaNote(approver)} />
                ) : (
                  <span className="text-[13px] text-ink-3">No approver</span>
                )}
              </td>

              <td className="px-5 py-3">
                {substitute ? (
                  <PersonCell
                    person={substitute}
                    note={personaNote(substitute)}
                  />
                ) : (
                  <span className="text-[13px] text-ink-3">No substitute</span>
                )}
              </td>
            </tr>
          ))
        )}
      </SettingsTable>

      <Pagination
        page={page}
        pageCount={pageCount}
        from={from}
        to={to}
        total={visible.length}
        pageSize={pageSize}
        onPage={setPage}
        onPageSize={setPageSize}
        noun="decisions"
      />
    </SettingsPanel>
  );
}

/** Sample personas are labelled as such, the way the approver list shows them. */
function personaNote(person) {
  return person.personaNote
    ? `${person.personaNote} · ${person.title}`
    : person.title;
}
