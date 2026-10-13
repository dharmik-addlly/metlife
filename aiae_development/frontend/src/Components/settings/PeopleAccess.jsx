import { useState } from "react";
import {
  PencilSquareIcon,
  PlusIcon,
  TrashIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import {
  accessGroups,
  directoryUsers,
  workspaceRoles,
} from "../../data/mockData";
import Dialog from "../../util/Dialog";
import FilterBar from "../../util/FilterBar";
import Dropdown from "../../util/Dropdown";
import EmptyState from "../../util/EmptyState";
import Pagination, { usePagination } from "../../util/Pagination";
import PersonCell from "./PersonCell";
import { FormField, SettingsPanel, SettingsTable } from "./SettingsPanel";

const ICON = { strokeWidth: 1.75 };

// Long pickers scroll inside the menu, so a long list is never clipped by the
// dialog body it sits in.
const MENU = "max-h-[248px] overflow-y-auto";

const defaults = { q: "", group: "All access groups", role: "All roles" };

const filterFields = [
  {
    key: "q",
    type: "search",
    label: "Search people",
    placeholder: "Search by name or job title…",
  },
  {
    key: "group",
    type: "select",
    label: "All access groups",
    options: ["All access groups", ...accessGroups],
  },
  {
    key: "role",
    type: "select",
    label: "All roles",
    options: ["All roles", ...workspaceRoles],
  },
];

const head = ["Person", "Roles", "Access group", "Actions"];

export default function PeopleAccess({ people, onPeopleChange }) {
  const [editing, setEditing] = useState(null); // person | "new" | null
  const [removing, setRemoving] = useState(null);
  const [filters, setFilters] = useState(defaults);

  const visible = people.filter((person) => {
    const q = filters.q.trim().toLowerCase();
    if (
      q &&
      ![person.name, person.title, ...(person.roles ?? [])]
        .join(" ")
        .toLowerCase()
        .includes(q)
    )
      return false;
    if (
      filters.group !== defaults.group &&
      person.accessGroup !== filters.group
    )
      return false;
    if (
      filters.role !== defaults.role &&
      !(person.roles ?? []).includes(filters.role)
    )
      return false;
    return true;
  });

  const { page, pageCount, pageSize, setPageSize, from, to, setPage } =
    usePagination(visible.length, filters);
  const rows = visible.slice(from, to);

  const save = (form) => {
    const user = directoryUsers.find((u) => u.id === form.directoryId);
    if (!user) return;

    // Reuse the existing record when this directory user is already here, so
    // their id — and any decision pointing at it — survives the edit.
    const existing = people.find(
      (p) => p.directoryId === user.id || p.name === user.name,
    );

    const next = {
      id: existing?.id ?? `per-${String(people.length + 1).padStart(3, "0")}`,
      directoryId: user.id,
      initials: user.initials,
      name: user.name,
      title: user.title,
      personaNote: existing?.personaNote ?? "Sample persona",
      roles: form.roles,
      accessGroup: form.accessGroup,
      isCurrentUser: existing?.isCurrentUser,
    };

    onPeopleChange(
      existing
        ? people.map((p) => (p.id === next.id ? next : p))
        : [...people, next],
    );
    setEditing(null);
  };

  const remove = (person) => {
    onPeopleChange(people.filter((p) => p.id !== person.id));
    setRemoving(null);
  };

  if (people.length === 0) {
    return (
      <>
        <EmptyState
          icon={UserGroupIcon}
          title="No people in this workspace yet"
          description="Access is granted through Microsoft Entra ID. People appear here once they join, with the roles and access group you assign."
        />

        {editing && (
          <PersonDialog
            person={{}}
            isNew
            onSave={save}
            onClose={() => setEditing(null)}
          />
        )}
      </>
    );
  }

  return (
    <>
      <SettingsPanel
        title="People"
        description={`${people.length} ${people.length === 1 ? "person" : "people"} · access is managed through Microsoft Entra ID.`}
        actions={
          <>
            <FilterBar
              fields={filterFields}
              value={filters}
              onChange={(key, value) =>
                setFilters((f) => ({ ...f, [key]: value }))
              }
              onClear={() => setFilters(defaults)}
              label="Filter"
              width={360}
            />

            <button
              type="button"
              className="btn btn--secondary"
              onClick={() => setEditing("new")}
            >
              <PlusIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Add person
            </button>
          </>
        }
      >
        <SettingsTable head={head}>
          {rows.length === 0 ? (
            <tr>
              <td
                colSpan={head.length}
                className="px-5 py-10 text-center text-[13px] text-ink-3"
              >
                No people match these filters.
              </td>
            </tr>
          ) : (
            rows.map((person) => (
              <tr
                key={person.id}
                className="border-b border-line last:border-0 hover:bg-blue-25"
              >
                <td className="px-5 py-3">
                  <PersonCell person={person} note={person.title} compact />
                </td>

                <td className="px-5 py-3">
                  {(person.roles ?? []).length === 0 ? (
                    <span className="text-[13px] text-ink-3">No roles</span>
                  ) : (
                    <span className="flex flex-wrap gap-1.5">
                      {person.roles.map((role) => (
                        <span key={role} className="tag" data-tone="info">
                          {role}
                        </span>
                      ))}
                    </span>
                  )}
                </td>

                <td className="px-5 py-3 text-[13px] whitespace-nowrap text-ink-2">
                  {person.accessGroup ?? "—"}
                </td>

                <td className="px-5 py-3">
                  <span className="flex items-center justify-end gap-1">
                    <button
                      type="button"
                      aria-label={`Edit ${person.name}`}
                      className="icon-btn"
                      onClick={() => setEditing(person)}
                    >
                      <PencilSquareIcon
                        className="h-4 w-4"
                        aria-hidden="true"
                        {...ICON}
                      />
                    </button>
                    <button
                      type="button"
                      aria-label={`Remove ${person.name}`}
                      className="icon-btn"
                      onClick={() => setRemoving(person)}
                    >
                      <TrashIcon
                        className="h-4 w-4"
                        aria-hidden="true"
                        {...ICON}
                      />
                    </button>
                  </span>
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
          noun="people"
        />
      </SettingsPanel>

      {editing && (
        <PersonDialog
          person={editing === "new" ? {} : editing}
          isNew={editing === "new"}
          onSave={save}
          onClose={() => setEditing(null)}
        />
      )}

      {removing && (
        <Dialog
          title="Remove person"
          description={`${removing.name} loses their roles and any decision they approve or cover for.`}
          onClose={() => setRemoving(null)}
          footer={
            <>
              <button
                type="button"
                className="btn btn--secondary"
                onClick={() => setRemoving(null)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--danger"
                onClick={() => remove(removing)}
              >
                <TrashIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Remove
              </button>
            </>
          }
        >
          <p className="text-[13px] leading-5 text-ink-2">
            Approvers and substitutes that point at this person show as
            unassigned until you choose someone else.
          </p>
        </Dialog>
      )}
    </>
  );
}

/**
 * Add or edit one person.
 *
 * The person comes from the directory rather than being typed in, so their name
 * and job title are always the ones the directory already holds. Roles are
 * toggles because a person can hold several; the access group is a single pick.
 */
function PersonDialog({ person, isNew, onSave, onClose }) {
  const [form, setForm] = useState(() => ({
    directoryId:
      person.directoryId ??
      directoryUsers.find((u) => u.name === person.name)?.id ??
      "",
    roles: person.roles ?? [],
    accessGroup: person.accessGroup ?? "",
  }));

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }));

  const chosen = directoryUsers.find((u) => u.id === form.directoryId);
  const person_label = chosen
    ? `${chosen.name} · ${chosen.title}`
    : "Select an approved directory user";

  const toggleRole = (role) =>
    setForm((f) => ({
      ...f,
      roles: f.roles.includes(role)
        ? f.roles.filter((r) => r !== role)
        : [...f.roles, role],
    }));

  const invalid = !form.directoryId;

  return (
    <Dialog
      title={isNew ? "Add person" : `Edit ${person.name}`}
      description={
        isNew
          ? "Choose an approved India directory user, their roles and access group."
          : "Change their roles or move them to another access group."
      }
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={invalid}
            onClick={() => onSave(form)}
          >
            {isNew ? "Add person" : "Save changes"}
          </button>
        </>
      }
    >
      <div className="space-y-5">
        <FormField label="Person">
          <Dropdown
            label={person_label}
            ariaLabel="Person"
            field
            full
            disabled={!isNew}
            selected={form.directoryId}
            panelClassName={MENU}
            items={[
              {
                id: "",
                label: "Select an approved directory user",
                onSelect: () => set("directoryId", ""),
              },
              ...directoryUsers.map((user) => ({
                id: user.id,
                label: `${user.name} · ${user.title}`,
                onSelect: () => set("directoryId", user.id),
              })),
            ]}
          />
        </FormField>

        <fieldset>
          <legend className="label">Roles</legend>

          {workspaceRoles.length === 0 ? (
            <p className="hint mt-1.5">
              No roles are defined for this workspace yet.
            </p>
          ) : (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {workspaceRoles.map((role) => {
                const on = form.roles.includes(role);

                return (
                  <label
                    key={role}
                    className={`flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-[13px] transition-colors duration-150 ${
                      on
                        ? "border-blue-200 bg-blue-50 text-blue-700"
                        : "border-line bg-surface text-ink-2 hover:bg-n-50"
                    }`}
                  >
                    <input
                      type="checkbox"
                      className="check"
                      checked={on}
                      onChange={() => toggleRole(role)}
                    />
                    {role}
                  </label>
                );
              })}
            </div>
          )}
        </fieldset>

        <FormField label="Access group">
          <Dropdown
            label={form.accessGroup || "Select a Microsoft Entra group"}
            ariaLabel="Access group"
            field
            full
            selected={form.accessGroup}
            panelClassName={MENU}
            items={[
              {
                id: "",
                label: "Select a Microsoft Entra group",
                onSelect: () => set("accessGroup", ""),
              },
              ...accessGroups.map((group) => ({
                id: group,
                label: group,
                onSelect: () => set("accessGroup", group),
              })),
            ]}
          />
        </FormField>
      </div>
    </Dialog>
  );
}
