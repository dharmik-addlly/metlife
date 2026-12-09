import NumberedTable from "../../util/NumberedTable";
import StatusIndicator from "../../util/StatusIndicator";
import { useMemo, useState } from "react";
import {
  ArrowPathIcon,
  CheckCircleIcon,
  PlusIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import {
  useAddSystemMemberMutation,
  useGetSystemMembersQuery,
  useGetWorkspaceMembersQuery,
} from "../../features/systems/systemsApi";
import {
  SYSTEM_ROLE_LABELS,
  mapSystemMember,
  mapWorkspaceMember,
  roleLabel,
} from "../../features/systems/systemMappers";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";
import PersonCell from "../settings/PersonCell";
import Dropdown from "../../util/Dropdown";

const ICON = { strokeWidth: 1.75 };

const STATUS_LABELS = {
  active: "Active",
  pending: "Pending",
  revoked: "Revoked",
};

const roleOptions = Object.entries(SYSTEM_ROLE_LABELS);

export default function ProjectPeople({ system, canManage }) {
  const { data, isLoading, isError, refetch } = useGetSystemMembersQuery(
    system.id,
  );
  const { data: workspaceData } = useGetWorkspaceMembersQuery(undefined, { skip: !canManage });
  const [addMember, addState] = useAddSystemMemberMutation();
  const { notify } = useToast();

  const [adding, setAdding] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    userId: "",
    roleKey: "reviewer",
    isPrimary: false,
  });

  const members = useMemo(
    () => (unwrapApi(data) ?? []).map(mapSystemMember),
    [data],
  );

  const candidates = useMemo(() => {
    const assigned = new Set(
      members.map((member) => `${member.userId}:${member.roleKey}`),
    );
    return (workspaceData?.items ?? [])
      .map(mapWorkspaceMember)
      .filter(
        (person) =>
          person.status === "active" &&
          person.roleKey !== "workspace_admin" &&
          !assigned.has(`${person.userId}:${form.roleKey}`),
      );
  }, [workspaceData, members, form.roleKey]);

  const reset = () => {
    setForm({ userId: "", roleKey: "reviewer", isPrimary: false });
    setAdding(false);
    setError("");
  };

  const save = async () => {
    setError("");
    try {
      await addMember({
        systemId: system.id,
        user_id: form.userId,
        role_key: form.roleKey,
        is_primary: form.isPrimary,
      }).unwrap();
      notify({
        level: "success",
        category: "System",
        title: "Project member added",
        detail: `${roleLabel(form.roleKey)} was assigned on this project.`,
      });
      reset();
    } catch (requestError) {
      setError(
        getErrorMessage(requestError, "The project member could not be added."),
      );
    }
  };

  return (
    <div className="px-5 py-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[13px] leading-5 text-ink-2">
          {members.length} {members.length === 1 ? "person" : "people"} hold a
          project role. Roles are additive; a person can hold more than one.
        </p>

        <span className="flex items-center gap-2">
          <button
            type="button"
            className="icon-btn"
            aria-label="Refresh project people"
            onClick={() => refetch()}
          >
            <ArrowPathIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
          </button>
          {canManage && <button
            type="button"
            className="btn btn--secondary"
            onClick={() => setAdding((value) => !value)}
          >
            <PlusIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
            Add member
          </button>}
        </span>
      </div>

      {canManage && adding && (
        <div className="mt-4 rounded-ctl border border-line bg-n-25 p-4">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <label className="min-w-0">
              <span className="label">Workspace person</span>
              <div className="mt-1.5"><Dropdown field full ariaLabel="Workspace person" selected={form.userId}
                label={candidates.find((person) => person.userId === form.userId)?.name ?? "Choose a person…"}
                items={[
                  { id: "", label: "Choose a person…", onSelect: () => setForm((current) => ({ ...current, userId: "" })) },
                  ...candidates.map((person) => ({ id: person.userId, label: person.name, detail: person.email,
                    onSelect: () => setForm((current) => ({ ...current, userId: person.userId })) })),
                ]} /></div>
            </label>

            <label className="min-w-0">
              <span className="label">Project role</span>
              <div className="mt-1.5"><Dropdown field full ariaLabel="Project role" selected={form.roleKey}
                label={SYSTEM_ROLE_LABELS[form.roleKey]}
                items={roleOptions.map(([id, label]) => ({ id, label,
                  onSelect: () => setForm((current) => ({ ...current, roleKey: id, userId: "" })) }))} /></div>
            </label>
          </div>

          <label className="mt-3 flex items-center gap-2 text-[13px] leading-5 text-ink-2">
            <input
              type="checkbox"
              className="check"
              checked={form.isPrimary}
              onChange={(event) =>
                setForm((current) => ({
                  ...current,
                  isPrimary: event.target.checked,
                }))
              }
            />
            Primary contact for this role
          </label>

          {error && (
            <p
              role="alert"
              className="mt-3 rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2 text-[13px] leading-5 text-danger-700"
            >
              {error}
            </p>
          )}

          {candidates.length === 0 && (
            <p className="mt-3 text-[13px] leading-5 text-ink-3">
              Everyone in the workspace already holds this role. Choose another
              role or add the person to the workspace first.
            </p>
          )}

          <div className="mt-3 flex justify-end gap-2">
            <button
              type="button"
              className="btn btn--secondary"
              onClick={reset}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn--primary"
              disabled={addState.isLoading || !form.userId}
              onClick={save}
            >
              {addState.isLoading ? "Adding…" : "Add member"}
            </button>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="mt-4 h-24 animate-pulse rounded-ctl bg-n-50" />
      ) : isError ? (
        <p className="mt-4 text-[13px] leading-5 text-ink-3">
          Project people could not be loaded.
        </p>
      ) : members.length === 0 ? (
        <div className="mt-4 flex items-center gap-3 rounded-ctl border border-dashed border-line-strong bg-n-25 px-4 py-5">
          <UserGroupIcon
            className="h-5 w-5 shrink-0 text-ink-3"
            aria-hidden="true"
            {...ICON}
          />
          <p className="text-[13px] leading-5 text-ink-2">
            No project roles yet. The creator is added as technical owner when
            the project is created.
          </p>
        </div>
      ) : (
        <div className="mt-4 overflow-x-auto">
          <NumberedTable className="w-full min-w-[520px] border-collapse text-left">
            <thead>
              <tr className="border-b border-line bg-n-25">
                {["Person", "Role", "Primary", "Status"].map((heading) => (
                  <th
                    key={heading}
                    scope="col"
                    className="eyebrow px-3 py-2.5 whitespace-nowrap"
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {members.map((member) => (
                <tr
                  key={member.id}
                  className="border-b border-line last:border-0"
                >
                  <td className="px-3 py-3">
                    <PersonCell
                      person={member}
                      note={member.email}
                      compact
                    />
                  </td>
                  <td className="px-3 py-3">
                    <span className="tag" data-tone="info">
                      {member.role}
                    </span>
                  </td>
                  <td className="px-3 py-3 text-[13px] whitespace-nowrap text-ink-2">
                    {member.isPrimary ? (
                      <span className="inline-flex items-center gap-1 text-success-700">
                        <CheckCircleIcon
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                          {...ICON}
                        />
                        Primary
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-3 py-3 text-[13px] whitespace-nowrap text-ink-2">
                    <StatusIndicator status={member.status} label={STATUS_LABELS[member.status] ?? member.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </NumberedTable>
        </div>
      )}

      <p className="hint mt-3">
        Project roles cannot be removed or edited in this release. Add another
        role if a person needs different approval rights.
      </p>
    </div>
  );
}
