import { emailError, passwordError } from "../../util/textValidation";
import StatusIndicator from "../../util/StatusIndicator";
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
import Dropdown from "../../util/Dropdown";
import FilterBar from "../../util/FilterBar";
import EmptyState from "../../util/EmptyState";
import NumberedTable from "../../util/NumberedTable";
import BoundedTable from "../System/Lifecycle/Shared/BoundedTable.jsx";
import PersonCell from "./PersonCell";
import { FormField, SettingsPanel } from "./SettingsPanel";

const ICON = { strokeWidth: 1.75 };

const defaults = { q: "", role: "All roles", status: "All statuses" };

const STATUS_LABELS = {
  active: "Active",
  pending: "Pending",
  revoked: "Revoked",
};

const roleOptions = Object.entries(ROLE_LABELS);
const head = ["Person", "Role", "Status", "Actions"];

export default function WorkspacePeople() {
  const principal = useSelector(selectAuthUser);
  const canManage = principal?.is_workspace_admin === true;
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
    if (!canManage) return;
    try {
      if (editing === "new") {
        await addMember({
          email: form.email.trim().toLowerCase(),
          password: form.password,
          role_key: form.roleKey,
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
      if (error.status !== 422) notify({ level: [403, 409].includes(error.status) ? "warning" : "error", category: "Workspace", title: "Could not save this person", detail: "Review the details and try again." });
      throw new Error(
        getErrorMessage(error, "The workspace membership could not be saved."),
        { cause: error },
      );
    }
  };

  const remove = async (person) => {
    if (!canManage) return;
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
      {canManage && <button
        type="button"
        className="btn btn--secondary"
        onClick={() => setEditing("new")}
      >
        <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Add person
      </button>}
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
          action={canManage ? { label: "Add person", onClick: () => setEditing("new") } : undefined}
        />
        {canManage && editing && (
          <MemberDialog
            member={null}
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
        description="Manage workspace roles and access."
        actions={actions}
        className="flex min-h-full flex-col"
        bodyClass="flex min-h-0 flex-1 flex-col"
      >
        {visible.length > 0 ? <BoundedTable noun="people" resetKey={JSON.stringify(filters)} fillViewport>
        <NumberedTable aria-label="Workspace people and access" className="w-full min-w-[640px] border-collapse text-left">
          <thead><tr className="border-b border-line bg-n-25">
            {head.map((label) => <th key={label} scope="col" className={`eyebrow px-5 py-2.5 whitespace-nowrap ${label === "Actions" ? "w-32 text-center" : label === "Role" ? "w-48" : label === "Status" ? "w-36" : ""}`}>{label}</th>)}
          </tr></thead>
          <tbody>
          {visible.map((person) => (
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
                <td className="px-5 py-3">
                  <StatusIndicator status={person.status} label={STATUS_LABELS[person.status] ?? person.status} />
                </td>
                <td className="w-32 px-5 py-3 align-middle">
                  {canManage ? <span className="flex items-center justify-center gap-1">
                    <button
                      type="button"
                      aria-label={`Edit ${person.name}`}
                      title="Edit person"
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
                      disabled={person.status === "revoked"}
                      aria-label={`Revoke ${person.name}`}
                      title="Revoke access"
                      className="icon-btn"
                      onClick={() => setRemoving(person)}
                    >
                      <TrashIcon
                        className="h-4 w-4"
                        aria-hidden="true"
                        {...ICON}
                      />
                    </button>
                  </span> : <span className="block text-center text-ink-3">—</span>}
                </td>
              </tr>
            ))}
          </tbody>
        </NumberedTable>
        </BoundedTable> : <div className="flex min-h-[200px] flex-1 items-center justify-center p-5">
          <EmptyState icon={UserGroupIcon} size="sm" title="No people match these filters"
            description="Try another name, role, or access status."
            action={{ label: "Clear filters", onClick: () => setFilters(defaults) }} />
        </div>}
      </SettingsPanel>

      {canManage && editing && (
        <MemberDialog
          member={editing === "new" ? null : editing}
          onSave={save}
          onClose={() => setEditing(null)}
          saving={addState.isLoading || updateState.isLoading}
        />
      )}

      {canManage && removing && (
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
          <p className="type-subtitle">
            You can add them again later using the same email address.
          </p>
        </Dialog>
      )}
    </>
  );
}

function MemberDialog({ member, onSave, onClose, saving = false }) {
  const isNew = !member;
  const [error, setError] = useState("");

  const [form, setForm] = useState(() => ({
    email: member?.email ?? "",
    password: "",
    roleKey: member?.roleKey ?? "reviewer",
    status: member?.status ?? "active",
  }));

  const [touched, setTouched] = useState({});
  const set = (key, value) => { setForm((f) => ({ ...f, [key]: value })); setError(""); };
  const fieldErrors = {
    email: isNew ? emailError(form.email) : "",
    password: isNew ? passwordError(form.password) : "",
    roleKey: Object.hasOwn(ROLE_LABELS, form.roleKey) ? "" : "Choose a workspace role.",
    status: Object.hasOwn(STATUS_LABELS, form.status) ? "" : "Choose an access status.",
  };
  const changed = isNew || form.roleKey !== member.roleKey || form.status !== member.status;
  const invalid = Object.values(fieldErrors).some(Boolean) || !changed;

  const submit = async () => {
    if (invalid || saving) {
      setTouched({ email: true, password: true });
      return;
    }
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
          ? "Add a person, set their sign-in password, and choose their workspace role."
          : "Change the workspace role or access status."
      }
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            type="submit"
            form="workspace-person-form"
            className="btn btn--primary"
            disabled={invalid || saving}
          >
            {saving ? "Saving…" : isNew ? "Add person" : "Save changes"}
          </button>
        </>
      }
    >
      <form id="workspace-person-form" className="space-y-5" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
        {error && (
          <div
            role="alert"
            className="rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2 text-[13px] leading-5 text-danger-700"
          >
            {error}
          </div>
        )}

        <FormField id="workspace-person-email" label="Email" hint="Used to sign in to this account.">
          <input
            className="field"
            id="workspace-person-email"
            type="email"
            maxLength={254}
            aria-invalid={Boolean(touched.email && fieldErrors.email)}
            aria-describedby={touched.email && fieldErrors.email ? "workspace-email-error" : undefined}
            onBlur={() => setTouched((fields) => ({ ...fields, email: true }))}
            autoComplete="username"
            required
            value={form.email}
            disabled={saving || !isNew}
            placeholder="name@metlife.com"
            onChange={(event) => set("email", event.target.value)}
          />
          {touched.email && fieldErrors.email && <p id="workspace-email-error" role="status" className="mt-1 text-ui text-danger-700">{fieldErrors.email}</p>}
        </FormField>

        {isNew && <FormField id="workspace-person-password" label="Password" hint="Required. Use 8–128 characters for this person's sign-in password.">
          <input id="workspace-person-password" className="field" type="password" required
            minLength={8} maxLength={128} autoComplete="new-password" value={form.password} disabled={saving}
            aria-invalid={Boolean(touched.password && fieldErrors.password)}
            aria-describedby={touched.password && fieldErrors.password ? "workspace-password-error" : undefined}
            onBlur={() => setTouched((fields) => ({ ...fields, password: true }))}
            onChange={(event) => set("password", event.target.value)} />
          {touched.password && fieldErrors.password && <p id="workspace-password-error" role="status" className="mt-1 text-ui text-danger-700">{fieldErrors.password}</p>}
        </FormField>}

        <div className={`grid grid-cols-1 gap-4 ${isNew ? "" : "sm:grid-cols-2"}`}>
          <FormField label="Workspace role">
            <Dropdown field full disabled={saving} ariaLabel="Workspace role" selected={form.roleKey} label={ROLE_LABELS[form.roleKey]}
              items={roleOptions.map(([id, label]) => ({ id, label, onSelect: () => set("roleKey", id) }))} />
          </FormField>

          {!isNew && (
            <FormField label="Access status">
              <Dropdown field full disabled={saving} ariaLabel="Access status" selected={form.status} label={STATUS_LABELS[form.status]}
                items={Object.entries(STATUS_LABELS).map(([id, label]) => ({ id, label, onSelect: () => set("status", id) }))} />
            </FormField>
          )}
        </div>

      </form>
    </Dialog>
  );
}
