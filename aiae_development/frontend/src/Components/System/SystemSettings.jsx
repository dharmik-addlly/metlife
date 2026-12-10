import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArchiveBoxIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import Repository from "../NewSystem/Repository";
import { DefaultReviewer, ManualApprovals, ReviewerModeChoices } from "../NewSystem/ProjectApprovalOptions";
import ProjectTokenUsage from "./ProjectTokenUsage";
import ProjectVersions from "./ProjectVersions";
import ProjectPeople from "./ProjectPeople";
import ReviewPolicy from "./ReviewPolicy";
import { reviewStages } from "./reviewPolicyStages";
import Dialog from "../../util/Dialog";
import Dropdown from "../../util/Dropdown";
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
  { id: "token-usage", label: "Token usage" },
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
    description: system.description ?? "",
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
  const [reviewMode, setReviewMode] = useState(null);
  const [policySaved, setPolicySaved] = useState(false);
  const [saveGate, savingGate] = useUpdateSystemMutation();
  const members = (system.raw?.owners ?? []).filter(({ status }) => status === "active");
  const owner = members.find(({ role_key, is_primary }) => role_key === "business_owner" && is_primary);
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
  const enabledStages = reviewStages.filter(([gate]) => getStage(gate).required);
  const commonPeople = people.filter((person) => enabledStages.every(([gate]) =>
    getStage(gate).eligible.some(({ id }) => id === person.id)));
  const soleReviewer = enabledStages.length ? getStage(enabledStages[0][0]).reviewerId : null;
  const sharedReviewer = soleReviewer && enabledStages.every(([gate]) => getStage(gate).reviewerId === soleReviewer)
    ? soleReviewer : null;
  const mode = reviewMode ?? (sharedReviewer || !enabledStages.length ? "same" : "individual");
  const byStage = mode === "individual";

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
      if (required && !byStage && sharedReviewer && getStage(gate).eligible.some(({ id }) => id === sharedReviewer)) {
        changeReviewer(gate, sharedReviewer);
        return;
      }
      setReviewMode(mode);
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
    if (enabledStages.length && commonPeople.some(({ id }) => id === userId)) void savePolicy("all", {
      ...(pendingGate && { review_gates: { [pendingGate]: true } }),
      review_gate_approvers: Object.fromEntries(enabledStages.map(([gate]) => [gate, userId])),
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
    <div className="@container/settings-shell min-h-full bg-[var(--bg-review-canvas)] px-4 pt-4 pb-6 sm:px-8 sm:pt-8">
    <article className="mx-auto w-full max-w-[1056px]">
      <header className="mb-4 sm:mb-6">
        <h1 className="text-2xl leading-tight font-semibold tracking-tight text-ink sm:text-[26px]">Project settings</h1>
        <p className="type-subtitle mt-1 break-words">{system.name}</p>
      </header>

      <div className="overflow-clip rounded-[var(--radius-card)] border border-line bg-panel">
        <nav aria-label="Settings sections" className="border-b border-line px-4 sm:px-6">
          <div className="py-3 @min-[790px]/settings-shell:hidden">
            <Dropdown field full ariaLabel="Settings section" selected={active}
              label={settingsSections.find((section) => section.id === active)?.label ?? "Settings section"}
              items={settingsSections.map(({ id, label }) => ({ id, label,
                onSelect: () => navigate(sectionLocation(id)) }))} />
          </div>
          <ul className="hidden flex-wrap gap-x-4 @min-[790px]/settings-shell:flex">
            {settingsSections.map(({ id, label }) => <li key={id}>
              <Link to={sectionLocation(id)} aria-current={id === active ? "page" : undefined}
                className={`flex min-h-12 items-center border-b-2 px-1 text-sm focus-visible:outline-offset-[-3px] motion-safe:transition-colors ${
                  id === active ? "border-primary font-semibold text-primary-ink"
                    : "border-transparent text-ink-2 hover:border-line-strong hover:text-ink"
                }`}>
                {label}
              </Link>
            </li>)}
          </ul>
        </nav>

        <div className="grid min-w-0 @min-[820px]/settings-shell:grid-cols-[minmax(0,1fr)_minmax(200px,24%)]">
        <div className="min-w-0 px-4 py-5 sm:px-6 sm:py-6">
          {active === "general" && <SettingsPanel id="general" title="Project details" description="Update the name and description shown to everyone on the project.">
            <form className="max-w-[590px] space-y-4" onSubmit={saveGeneral}>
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
            description="Choose which stages wait for approval. Changes apply to new versions."
            meta={<p role="status" className="type-caption">
              {savingGate.isLoading ? "Saving…" : policySaved ? "Changes saved" : null}
            </p>}>
            {!canDelete && <p className="hint mb-3">Only a primary project owner or workspace admin can change these settings.</p>}
            <div className="@container/approval-options space-y-4">
              <ReviewerModeChoices mode={mode} onChange={setReviewMode} disabled={savingGate.isLoading} />
              {!byStage && enabledStages.length > 0 && <DefaultReviewer reviewerId={sharedReviewer}
                people={commonPeople} onChange={useReviewer} disabled={!canDelete || savingGate.isLoading || !commonPeople.length}>
                {!commonPeople.length && <p className="hint mt-2">No reviewer can cover every enabled stage. Assign by stage to choose eligible reviewers.</p>}
                {canDelete && commonPeople.length > 0 && pendingGate && <p className="hint mt-2">Choose a reviewer to enable this approval, or turn the switch off to cancel.</p>}
                {reviewError?.gate === "all" && <p role="alert" className="mt-2 text-sm text-danger-700">{reviewError.message}</p>}
              </DefaultReviewer>}
              <ManualApprovals count={enabledStages.length} byStage={byStage}>
                <ReviewPolicy getStage={getStage} disabled={!canDelete} saving={savingGate.isLoading}
                  pendingGate={pendingGate} error={reviewError} onToggle={toggleReview}
                  onReviewer={changeReviewer} showReviewers={byStage} />
              </ManualApprovals>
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

          {active === "token-usage" && <SettingsPanel id="token-usage" title="Token usage"
            description="Recorded AI workflow requests across all versions of this project.">
            <ProjectTokenUsage key={system.id} systemId={system.id} />
          </SettingsPanel>}

          {active === "repository" && <SettingsPanel id="repository" title="Code repository"
            description="Manage the GitHub repository and development branch used by AIAE.">
            <div>
              {repositoryQuery.isLoading && <p className="hint" role="status">Loading repository…</p>}
              {repositoryQuery.isError && <button type="button" className="btn btn--secondary" onClick={repositoryQuery.refetch}>Retry loading repository</button>}
              {connection && <Repository embedded error={repositoryError} connection={connection} disabled={!connection.pat_enabled}
                authorizing={connecting} onConnect={connect} />}
            </div>
          </SettingsPanel>}

          {active === "archive" && <SettingsPanel id="archive" title="Archive and deletion"
            description="Manage whether this project remains in the workspace.">
            <div className="divide-y divide-line border-t border-line">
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

        <aside aria-label="Project summary" className="min-w-0 border-t border-line bg-n-25 px-4 py-4 sm:px-6 sm:py-5 @min-[820px]/settings-shell:border-t-0 @min-[820px]/settings-shell:border-l">
          <div className="@min-[820px]/settings-shell:sticky @min-[820px]/settings-shell:top-5">
            <h2 className="text-sm font-semibold text-ink">Project summary</h2>
            <dl className="mt-3 grid grid-cols-[repeat(auto-fit,minmax(min(100%,8rem),1fr))] gap-3 @min-[820px]/settings-shell:grid-cols-1">
              <div><dt className="type-caption">Project</dt><dd className="mt-0.5 break-words text-sm font-medium text-ink">{system.name}</dd></div>
              {owner && <div><dt className="type-caption">Owner</dt><dd className="mt-0.5 break-words text-sm text-ink">{mapSystemMember(owner).name}</dd></div>}
              {system.workingVersionNo && <div><dt className="type-caption">Working version</dt><dd className="mt-0.5 text-sm text-ink">Version {system.workingVersionNo}</dd></div>}
            </dl>
            {active === "reviews" && <div className="mt-4 border-t border-line pt-3">
              <h3 className="text-sm font-semibold text-ink">What stays in place</h3>
              <p className="type-caption mt-1">Pending reviews and required checks are unchanged.</p>
              {canDelete && <Link className="link mt-2 inline-block text-xs" to={sectionLocation("people")}>Manage project reviewers</Link>}
            </div>}
          </div>
        </aside>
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
          <p className="type-subtitle">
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
    </article>
    </div>
  );
}

function SettingsPanel({ id, title, description, meta, children }) {
  const panelId = sectionId(id);
  return <section id={panelId} aria-labelledby={`${panelId}-title`}>
    <header className="mb-5 flex flex-wrap items-start justify-between gap-2">
      <div>
        <h2 id={`${panelId}-title`} className="type-section-title">{title}</h2>
        <p className="type-subtitle mt-1 max-w-prose">{description}</p>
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
