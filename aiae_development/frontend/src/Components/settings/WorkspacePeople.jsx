import { useMemo, useState } from "react";
import { useSelector } from "react-redux";
import {
  ArrowPathIcon,
  PencilSquareIcon,
  PlusIcon,
  TrashIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import {
  useAddWorkspaceMemberMutation,
  useGetWorkspaceMembersQuery,
  useRevokeWorkspaceMemberMutation,
  useUpdateWorkspaceMemberMutation,
} from "../../features/systems/systemsApi";
import {
  ROLE_LABELS,
  mapWorkspaceMember,
} from "../../features/systems/systemMappers";
import { selectAuthUser } from "../../features/auth/authSlice";
import { getErrorMessage } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";
import Dialog from "../../util/Dialog";
import FilterBar from "../../util/FilterBar";
import EmptyState from "../../util/EmptyState";
import Pagination, { usePagination } from "../../util/Pagination";
import PersonCell from "./PersonCell";
import { FormField, SettingsPanel, SettingsTable } from "./SettingsPanel";

const ICON = { strokeWidth: 1.75 };

const defaults = { q: "", role: "All roles", status: "All statuses" };

const STATUS_LABELS = {
  active: "Active",
  pending: "Pending",
  revoked: "Revoked",
};

const roleOptions = Object.entries(ROLE_LABELS);
const head = ["Person", "Role", "Primary", "Status", "Actions"];

function Select({ value, onChange, children, ...props }) {
  return (
    <select className="field" value={value} onChange={onChange} {...props}>
      {children}
    </select>
  );
}

export default function WorkspacePeople() {
  const principal = useSelector(selectAuthUser);
  const { notify } = useToast();

  const { data, isLoading, isError, refetch } = useGetWorkspaceMembersQuery();
  const [addMember, addState] = useAddWorkspaceMemberMutation();
  const [updateMember, updateState] = useUpdateWorkspaceMemberMutation();
  const [revokeMember, revokeState] = useRevokeWorkspaceMemberMutation();

  const [editing, setEditing] = useState(null); // member | "new" | null
  const [removing, setRemoving] = useState(null);
  const [filters, setFilters] = useState(defaults);

  const people = useMemo(
    () => (data?.items ?? []).map(mapWorkspaceMember),
    [data],
  );

  const visible = people.filter((person) => {
    const q = filters.q.trim().toLowerCase();
    if (
      q &&
      ![person.name, person.email, person.title]
        .join(" ")
        .toLowerCase()
        .includes(q)
    ) {
      return false;
    }
    if (filters.role !== defaults.role && person.roleKey !== filters.role) {
      return false;
    }
    if (
      filters.status !== defaults.status &&
      person.status !== filters.status
    ) {
      return false;
    }
    return true;
  });

  const { page, pageCount, pageSize, setPageSize, from, to, setPage } =
    usePagination(visible.length, filters);
  const rows = visible.slice(from, to);

  const filterFields = [
    {
      key: "q",
      type: "search",
      label: "Search people",
      placeholder: "Search by name or email…",
    },
    {
      key: "role",
      type: "select",
      label: "All roles",
      options: ["All roles", ...roleOptions.map(([, label]) => label)],
    },
    {
      key: "status",
      type: "select",
      label: "All statuses",
      options: ["All statuses", ...Object.values(STATUS_LABELS)],
    },
  ];

  const roleLabelForKey = (key) => ROLE_LABELS[key] ?? key;

  const save = async (form) => {
    try {
      if (editing === "new") {
        await addMember({
          tenant_id: form.tenantId,
          object_id: form.objectId,
          email: form.email.trim().toLowerCase(),
          role_key: form.roleKey,
          is_primary: form.isPrimary,
        }).unwrap();
        notify({
          level: "success",
          category: "Workspace",
          title: "Person added",
          detail: `${form.email} can now access this workspace.`,
        });
      } else if (editing) {
        await updateMember({
          assignmentId: editing.assignmentId,
          role_key: form.roleKey,
          is_primary: form.isPrimary,
          status: form.status,
        }).unwrap();
        notify({
          level: "success",
          category: "Workspace",
          title: "Access updated",
          detail: `${editing.name}'s workspace access changed.`,
        });
      }
      setEditing(null);
    } catch (error) {
      throw new Error(
        getErrorMessage(error, "The workspace membership could not be saved."),
        { cause: error },
      );
    }
  };

  const remove = async (person) => {
    try {
      await revokeMember({ assignmentId: person.assignmentId }).unwrap();
      notify({
        level: "warning",
        category: "Workspace",
        title: "Access revoked",
        detail: `${person.name} can no longer access this workspace.`,
      });
      setRemoving(null);
    } catch (error) {
      notify({
        level: "error",
        category: "Workspace",
        title: "Could not revoke access",
        detail: getErrorMessage(error, "The member could not be revoked."),
      });
    }
  };

  const actions = (
    <>
      <FilterBar
        fields={filterFields}
        value={filters}
        onChange={(key, value) => setFilters((f) => ({ ...f, [key]: value }))}
        onClear={() => setFilters(defaults)}
        label="Filter"
        width={420}
      />
      <button
        type="button"
        className="btn btn--secondary"
        onClick={() => setEditing("new")}
      >
        <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Add person
      </button>
      <button
        type="button"
        className="icon-btn"
        aria-label="Refresh people"
        onClick={() => refetch()}
      >
        <ArrowPathIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
      </button>
    </>
  );

  if (isLoading) {
    return (
      <SettingsPanel title="People" description="Loading workspace members…">
        <div className="h-40 animate-pulse bg-n-50" />
      </SettingsPanel>
    );
  }

  if (isError) {
    return (
      <EmptyState
        icon={UserGroupIcon}
        title="People could not be loaded"
        description="Check that the backend is running, then try again."
        action={{ label: "Try again", onClick: () => refetch() }}
      />
    );
  }

  if (people.length === 0) {
    return (
      <>
        <EmptyState
          icon={UserGroupIcon}
          title="No people in this workspace yet"
          description="Add a directory identity to give someone access to this workspace."
          action={{ label: "Add person", onClick: () => setEditing("new") }}
        />
        {editing && (
          <MemberDialog
            member={null}
            principal={principal}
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
        description={`${people.length} ${people.length === 1 ? "person" : "people"} · workspace access is managed by role.`}
        actions={actions}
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
                  <PersonCell person={person} note={person.email} compact />
                </td>
                <td className="px-5 py-3">
                  <span className="tag" data-tone="info">
                    {roleLabelForKey(person.roleKey)}
                  </span>
                </td>
                <td className="px-5 py-3 text-[13px] whitespace-nowrap text-ink-2">
                  {person.isPrimary ? "Primary" : "—"}
                </td>
                <td className="px-5 py-3">
                  <span
                    className={`tag ${
                      person.status === "active"
                        ? "text-success-700"
                        : person.status === "revoked"
                          ? "text-danger-700"
                          : "text-warning-700"
                    }`}
                  >
                    {STATUS_LABELS[person.status] ?? person.status}
                  </span>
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
                      aria-label={`Revoke ${person.name}`}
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
        <MemberDialog
          member={editing === "new" ? null : editing}
          principal={principal}
          onSave={save}
          onClose={() => setEditing(null)}
          saving={addState.isLoading || updateState.isLoading}
        />
      )}

      {removing && (
        <Dialog
          title="Revoke workspace access"
          description={`${removing.name} will lose access to this workspace and every project in it.`}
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
                disabled={revokeState.isLoading}
                onClick={() => remove(removing)}
              >
                <TrashIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {revokeState.isLoading ? "Revoking…" : "Revoke access"}
              </button>
            </>
          }
        >
          <p className="text-[13px] leading-5 text-ink-2">
            You can add them again later with the same directory identity.
          </p>
        </Dialog>
      )}
    </>
  );
}

function MemberDialog({ member, principal, onSave, onClose, saving = false }) {
  const isNew = !member;
  const [error, setError] = useState("");

  const [form, setForm] = useState(() => ({
    email: member?.email ?? "",
    tenantId: member?.tenantId ?? principal?.tenant_id ?? "",
    objectId: member?.objectId ?? "",
    roleKey: member?.roleKey ?? "reviewer",
    isPrimary: member?.isPrimary ?? false,
    status: member?.status ?? "active",
  }));

  const set = (key, value) => setForm((f) => ({ ...f, [key]: value }));

  const deriveObjectId = (email) =>
    email
      .split("@")[0]
      .toLowerCase()
      .replace(/[^a-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "");

  const invalid = isNew
    ? !form.email.trim() || !form.tenantId.trim() || !form.objectId.trim()
    : false;

  const submit = async () => {
    setError("");
    try {
      await onSave(form);
    } catch (saveError) {
      setError(saveError.message);
    }
  };

  return (
    <Dialog
      title={isNew ? "Add person" : `Edit ${member.name}`}
      description={
        isNew
          ? "Add a directory identity and choose the workspace role it holds."
          : "Change the workspace role, primary flag or access status."
      }
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={invalid || saving}
            onClick={submit}
          >
            {saving ? "Saving…" : isNew ? "Add person" : "Save changes"}
          </button>
        </>
      }
    >
      <div className="space-y-5">
        {error && (
          <div
            role="alert"
            className="rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2 text-[13px] leading-5 text-danger-700"
          >
            {error}
          </div>
        )}

        <FormField label="Email" hint="The directory identity that signs in.">
          <input
            className="field"
            type="email"
            value={form.email}
            disabled={!isNew}
            placeholder="name@metlife.com"
            onChange={(event) => {
              const email = event.target.value;
              setForm((current) => ({
                ...current,
                email,
                objectId:
                  current.objectId || deriveObjectId(email),
              }));
            }}
          />
        </FormField>

        {isNew && (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <FormField label="Tenant ID" hint="Directory tenant for the identity.">
              <input
                className="field"
                value={form.tenantId}
                onChange={(event) => set("tenantId", event.target.value)}
              />
            </FormField>
            <FormField label="Object ID" hint="Directory object identifier.">
              <input
                className="field"
                value={form.objectId}
                onChange={(event) => set("objectId", event.target.value)}
              />
            </FormField>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <FormField label="Workspace role">
            <Select
              value={form.roleKey}
              onChange={(event) => set("roleKey", event.target.value)}
            >
              {roleOptions.map(([key, label]) => (
                <option key={key} value={key}>
                  {label}
                </option>
              ))}
            </Select>
          </FormField>

          {!isNew && (
            <FormField label="Access status">
              <Select
                value={form.status}
                onChange={(event) => set("status", event.target.value)}
              >
                {Object.entries(STATUS_LABELS).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </Select>
            </FormField>
          )}
        </div>

        <label className="flex items-center gap-2 text-[13px] leading-5 text-ink-2">
          <input
            type="checkbox"
            className="check"
            checked={form.isPrimary}
            onChange={(event) => set("isPrimary", event.target.checked)}
          />
          Primary contact for this role
        </label>
      </div>
    </Dialog>
  );
}
