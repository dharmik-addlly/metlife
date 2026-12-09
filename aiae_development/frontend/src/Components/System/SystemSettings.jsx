import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArchiveBoxIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import Repository from "../NewSystem/Repository";
import ProjectVersions from "./ProjectVersions";
import ProjectPeople from "./ProjectPeople";
import ReviewPolicy from "./ReviewPolicy";
import { reviewStages } from "./reviewPolicyStages";
import Dialog from "../../util/Dialog";
import {
  connectProjectRepository,
  useDeleteSystemMutation,
  useGetRepositoryConnectionQuery,
  useUpdateSystemMutation,
} from "../../features/systems/systemsApi";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { mapSystemMember } from "../../features/systems/systemMappers";
import { selectAuthUser } from "../../features/auth/authSlice";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const sectionId = (id) => `system-settings-${id}`;
const settingsSections = [
  { id: "general", label: "General" },
  { id: "reviews", label: "Review policy" },
  { id: "people", label: "People and approvals" },
  { id: "versions", label: "Versions" },
  { id: "repository", label: "Code repository" },
  { id: "archive", label: "Archive and deletion" },
];

const sectionLocation = (id) => ({ hash: `#${sectionId(id)}` });

export default function SystemSettings({ system }) {
  const navigate = useNavigate();
  const { hash } = useLocation();
  const active = settingsSections.find(({ id }) => hash === `#${sectionId(id)}`)?.id ?? "general";
  const user = useSelector(selectAuthUser);
  const repositoryQuery = useGetRepositoryConnectionQuery(system.id);
  const connection = unwrapApi(repositoryQuery.data);
  const [connecting, setConnecting] = useState(false);
  const [repositoryError, setRepositoryError] = useState("");
  const [generalError, setGeneralError] = useState("");
  const [general, setGeneral] = useState({
    name: system.name,
    description: system.description,
  });

  const [updateSystem, updateState] = useUpdateSystemMutation();
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archiveError, setArchiveError] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deleteProject, deleting] = useDeleteSystemMutation();
  const { notify } = useToast();
  const canDelete = user?.is_workspace_admin || system.raw?.owners?.some((owner) =>
    owner.user_id === user?.user_id && owner.is_primary && owner.status === "active" &&
    ["business_owner", "technical_owner"].includes(owner.role_key));
  const [reviewError, setReviewError] = useState(null);
  const [pendingGate, setPendingGate] = useState(null);
  const [policySaved, setPolicySaved] = useState(false);
  const [saveGate, savingGate] = useUpdateSystemMutation();
  const members = (system.raw?.owners ?? []).filter(({ status }) => status === "active");
  const people = Array.from(new Map(members.map((member) => {
    const person = mapSystemMember(member);
    return [person.userId, { ...person, id: person.userId }];
  })).values());
  const getStage = (gate) => {
    const assigned = system.raw?.review_gate_approvers?.[gate];
    const legacyPool = Array.isArray(assigned) && assigned.length > 1;
    const roles = system.raw?.review_gate_roles?.[gate] ?? [];
    const eligible = new Set(members.filter((person) => roles.includes(person.role_key)).map((person) => person.user_id));
    return {
      required: pendingGate === gate || (system.raw?.review_gates?.[gate] ?? (system.raw?.require_human_reviews !== false)),
      reviewerId: Array.isArray(assigned) ? (legacyPool ? null : assigned[0]) : assigned,
      legacyPool,
      eligible: people.filter(({ id }) => eligible.has(id)),
    };
  };

  const savePolicy = async (gate, changes) => {
    if (savingGate.isLoading) return;
    setReviewError(null);
    setPolicySaved(false);
    try {
      await saveGate({ systemId: system.id, ...changes }).unwrap();
      setPendingGate(null);
      setPolicySaved(true);
    } catch (error) {
      setReviewError({ gate, message: getErrorMessage(error, "Could not save the review policy. Try again.") });
    }
  };

  const toggleReview = (gate, required) => {
    if (required || pendingGate === gate) {
      setReviewError(null);
      setPolicySaved(false);
      setPendingGate(required ? gate : null);
    } else {
      void savePolicy(gate, { review_gates: { [gate]: false }, review_gate_approvers: { [gate]: null } });
    }
  };

  const changeReviewer = (gate, userId) => void savePolicy(gate, {
    review_gates: { [gate]: true },
    review_gate_approvers: { [gate]: userId },
  });

  const useReviewer = (userId) => {
    const eligible = reviewStages.filter(([gate]) => {
      const { required, eligible } = getStage(gate);
      return required && eligible.some(({ id }) => id === userId);
    });
    if (eligible.length) void savePolicy("all", {
      review_gate_approvers: Object.fromEntries(eligible.map(([gate]) => [gate, userId])),
    });
  };

  const confirmDelete = async () => {
    setDeleteError("");
    try {
      await deleteProject(system.id).unwrap();
      notify({ level: "success", category: "System", title: "Project deleted" });
      navigate("/systems", { replace: true });
    } catch (error) {
      setDeleteError(getErrorMessage(error, "Could not delete this project."));
    }
  };

  const saveGeneral = async (event) => {
    event.preventDefault();
    setGeneralError("");
    try {
      await updateSystem({
        systemId: system.id,
        display_name: general.name.trim(),
        description: general.description.trim() || null,
      }).unwrap();
      notify({ level: "success", category: "System", title: "Project details saved" });
    } catch (error) {
      setGeneralError(getErrorMessage(error, "Could not save project details."));
    }
  };

  const connect = async (repository, token) => {
    setConnecting(true);
    setRepositoryError("");
    try {
      await connectProjectRepository(system.id, repository, token);
      await repositoryQuery.refetch();
      return true;
    } catch (error) {
      setRepositoryError(error);
      return false;
    } finally {
      setConnecting(false);
    }
  };

  const archiveSystem = async () => {
    setArchiveError("");
    try {
      await updateSystem({ systemId: system.id, status: "archived" }).unwrap();
      notify({
        level: "warning",
        category: "System",
        title: "System archived",
        detail: `${system.name} is now archived for this workspace.`,
      });
      setArchiveOpen(false);
    } catch (error) {
      setArchiveError(
        getErrorMessage(error, "The system could not be archived."),
      );
    }
  };

  const nameChanged = general.name.trim() !== system.name;
  const descriptionChanged = general.description.trim() !== (system.description ?? "").trim();

  return (
    <div className="min-h-[calc(100dvh-7rem)] bg-surface">
    <div className="@container/settings-shell mx-auto w-full max-w-[1120px] px-5 pt-6 pb-10 sm:px-8 sm:pt-8">
      <header className="mb-5 border-b border-line pb-5 sm:mb-6">
        <h2 className="text-2xl font-semibold tracking-[-0.02em] text-ink sm:text-[28px]">Project settings</h2>
        <p className="mt-1.5 break-words text-sm text-ink-2">{system.name}</p>
      </header>

      <div className="grid min-w-0 grid-cols-1 gap-5 @min-[780px]/settings-shell:grid-cols-[180px_minmax(0,1fr)] @min-[780px]/settings-shell:gap-7">
        <nav aria-label="Settings sections" className="min-w-0 self-start">
          <label className="block @min-[780px]/settings-shell:hidden">
            <span className="sr-only">Settings section</span>
            <select className="field" value={active} onChange={(event) => navigate(sectionLocation(event.target.value))}>
              {settingsSections.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          <ul className="hidden space-y-1 @min-[780px]/settings-shell:block">
            {settingsSections.map(({ id, label }) => <li key={id}>
              <Link to={sectionLocation(id)} aria-current={id === active ? "page" : undefined}
                className={`block rounded-ctl px-3 py-2.5 text-sm leading-5 transition-colors motion-reduce:transition-none ${
                  id === active ? "bg-blue-25 font-semibold text-primary-ink"
                    : "font-medium text-ink-2 hover:bg-n-100 hover:text-ink"
                }`}>
                {label}
              </Link>
            </li>)}
          </ul>
        </nav>

        <div className="min-w-0">
          {active === "general" && <SettingsPanel id="general" title="General" description="Update the name and description shown to everyone on the project.">
            <form className="max-w-[590px] space-y-4 px-4 py-5 sm:px-5" onSubmit={saveGeneral}>
              <Field id="system-name" label="Project name">
                <input id="system-name" required maxLength={160} className="field" value={general.name}
                  onChange={(event) => setGeneral((form) => ({ ...form, name: event.target.value }))} />
              </Field>
              <Field id="system-description" label="Description">
                <textarea id="system-description" maxLength={4000} className="field min-h-24 resize-y" rows={3}
                  value={general.description} onChange={(event) => setGeneral((form) => ({ ...form, description: event.target.value }))} />
              </Field>
              {generalError && <p role="alert" className="text-sm text-danger-700">{generalError}</p>}
              <button type="submit" className="btn btn--primary"
                disabled={updateState.isLoading || !general.name.trim() || !(nameChanged || descriptionChanged)}>
                {updateState.isLoading ? "Saving…" : "Save changes"}
              </button>
            </form>
          </SettingsPanel>}

          {active === "reviews" && <SettingsPanel id="reviews" title="Review policy"
            description="Choose one reviewer per required stage. Changes apply to new versions."
            meta={<p role="status" className="text-xs leading-6 text-ink-2">
              {savingGate.isLoading ? "Saving…" : policySaved ? "Changes saved" : null}
            </p>}>
            <ReviewPolicy getStage={getStage} people={people} disabled={!canDelete} saving={savingGate.isLoading}
              pendingGate={pendingGate} error={reviewError} onToggle={toggleReview}
              onReviewer={changeReviewer} onUseReviewer={useReviewer} />
            <div className="border-t border-line px-4 py-3">
              <p className="hint">Pending reviews and required checks stay in place.</p>
              {canDelete && <p className="hint mt-1">Add reviewers under <Link className="link" to={sectionLocation("people")}>People and approvals</Link>.</p>}
              {!canDelete && <p className="hint mt-1">Only a primary project owner or workspace admin can change these settings.</p>}
            </div>
          </SettingsPanel>}

          {active === "people" && <SettingsPanel id="people" title="People and approvals"
            description="See who holds each project role and who can approve its stages.">
            <ProjectPeople system={system} canManage={canDelete} />
          </SettingsPanel>}

          {active === "versions" && <SettingsPanel id="versions" title="Versions"
            description="Browse saved versions and choose which one your team works on.">
            <ProjectVersions system={system} />
          </SettingsPanel>}

          {active === "repository" && <SettingsPanel id="repository" title="Code repository"
            description="Manage the GitHub repository and development branch used by AIAE.">
            <div className="px-4 py-5 sm:px-5">
              {repositoryQuery.isLoading && <p className="hint" role="status">Loading repository…</p>}
              {repositoryQuery.isError && <button type="button" className="btn btn--secondary" onClick={repositoryQuery.refetch}>Retry loading repository</button>}
              {connection && <Repository embedded error={repositoryError} connection={connection} disabled={!connection.pat_enabled}
                authorizing={connecting} onConnect={connect} />}
            </div>
          </SettingsPanel>}

          {active === "archive" && <SettingsPanel id="archive" title="Archive and deletion"
            description="Manage whether this project remains in the workspace.">
            <div className="divide-y divide-line px-4 sm:px-5">
              <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold">Archive project</h4>
                  <p className="hint mt-1">Remove it from active work while keeping its history and files.</p>
                </div>
                <button type="button" className="btn btn--secondary" disabled={system.status === "archived"} onClick={() => setArchiveOpen(true)}>
                  {system.status === "archived" ? "Archived" : "Archive project"}
                </button>
              </div>
              {canDelete && <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold">Delete project</h4>
                  <p className="hint mt-1">Remove it for everyone in the workspace. Audit records are retained.</p>
                </div>
                <button type="button" className="btn btn--danger" onClick={() => {
                  setDeleteError("");
                  setDeleteOpen(true);
                }}>
                  <TrashIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> Delete project
                </button>
              </div>}
            </div>
          </SettingsPanel>}
        </div>
      </div>

      {archiveOpen && (
        <Dialog
          title="Archive this system"
          description={`${system.name} will leave active work for everyone in the workspace.`}
          onClose={() => setArchiveOpen(false)}
          footer={
            <>
              <button
                type="button"
                className="btn btn--secondary"
                onClick={() => setArchiveOpen(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--primary"
                disabled={updateState.isLoading}
                onClick={archiveSystem}
              >
                <ArchiveBoxIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {updateState.isLoading ? "Archiving…" : "Archive system"}
              </button>
            </>
          }
        >
          {archiveError && (
            <p
              role="alert"
              className="rounded-ctl border border-danger-200 bg-danger-50 px-3 py-2 text-[13px] leading-5 text-danger-700"
            >
              {archiveError}
            </p>
          )}
          <p className="text-[13px] leading-5 text-ink-2">
            You can still read its history. To continue work later, ask a
            workspace admin to reactivate it.
          </p>
        </Dialog>
      )}
      {deleteOpen && <Dialog title="Delete project" description={system.name}
        onClose={() => { if (!deleting.isLoading) setDeleteOpen(false); }}
        footer={<>
          <button type="button" className="btn btn--secondary" disabled={deleting.isLoading}
            onClick={() => setDeleteOpen(false)}>Cancel</button>
          <button type="button" className="btn btn--danger" disabled={deleting.isLoading} onClick={confirmDelete}>
            {deleting.isLoading ? "Deleting…" : "Delete project"}
          </button>
        </>}>
        <p className="text-sm leading-6">This removes the project from the workspace for everyone. You can reuse its name. Its records are retained for audit.</p>
        {deleteError && <p role="alert" className="mt-3 text-sm text-danger-700">{deleteError}</p>}
      </Dialog>}
    </div>
    </div>
  );
}

function SettingsPanel({ id, title, description, meta, children }) {
  const panelId = sectionId(id);
  return <section id={panelId} aria-labelledby={`${panelId}-title`}
    className="@container/settings overflow-hidden rounded-card border border-line bg-surface">
    <header className="flex flex-wrap items-start justify-between gap-2 border-b border-line px-4 py-4 sm:px-5">
      <div>
        <h3 id={`${panelId}-title`} className="text-lg font-semibold leading-6 text-ink">{title}</h3>
        <p className="mt-1 max-w-prose text-sm leading-5 text-ink-2">{description}</p>
      </div>
      {meta}
    </header>
    {children}
  </section>;
}

function Field({ id, label, children }) {
  return <div className="min-w-0">
    <label htmlFor={id} className="label">{label}</label>
    <div className="mt-1.5">{children}</div>
  </div>;
}
