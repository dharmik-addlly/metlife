import { textError } from "../../util/textValidation";
import { MIN_PROJECT_NAME_LENGTH, MAX_PROJECT_NAME_LENGTH, projectNameError } from "../../util/projectName";
import { useState } from "react";
import { useSelector } from "react-redux";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  ArchiveBoxIcon,
  TrashIcon,
} from "@heroicons/react/24/outline";
import Repository from "../NewSystem/Repository";
import { DefaultReviewer, ReviewerModeChoices } from "../NewSystem/ProjectApprovalOptions";
import ProjectTokenUsage from "./ProjectTokenUsage";
import ProjectActivity from "./ProjectActivity";
import ReviewPolicy from "./ReviewPolicy";
import { reviewStages } from "./reviewPolicyStages";
import Dialog from "../../util/Dialog";
import Dropdown from "../../util/Dropdown";
import {
  connectProjectRepository,
  useDeleteSystemMutation,
  useGetRepositoryConnectionQuery,
  useGetProjectTokenUsageQuery,
  useGetWorkspaceMembersQuery,
  useUpdateSystemMutation,
} from "../../features/systems/systemsApi";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { mapSystemMember, workspaceReviewers } from "../../features/systems/systemMappers";
import { selectAuthUser } from "../../features/auth/authSlice";
import { canManageProjectRepository } from "../../features/systems/projectPermissions";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const sectionId = (id) => `system-settings-${id}`;
const settingsSections = [
  { id: "general", label: "General" },
  { id: "token-usage", label: "Token usage" },
  { id: "activity", label: "Activity", ownerOnly: true },
  { id: "reviews", label: "Review policy", ownerOnly: true },
  { id: "repository", label: "Code repository" },
  { id: "archive", label: "Archive and deletion", ownerOnly: true },
];

const sectionLocation = (id) => ({ hash: `#${sectionId(id)}` });

export default function SystemSettings({ system }) {
  const navigate = useNavigate();
  const { hash } = useLocation();
  const user = useSelector(selectAuthUser);
  const isAdmin = user?.is_workspace_admin === true;
  const isArchived = system.status === "archived";
  const archiveAction = isArchived ? "Reactivate" : "Archive";
  const canManageProject = isAdmin || (system.raw?.owners ?? []).some(({ role_key, user_id, status }) =>
    role_key === "project_owner" && user_id === user?.user_id && status === "active");
  const canManageRepository = canManageProjectRepository(system, user);
  const visibleSections = settingsSections.filter(({ adminOnly, ownerOnly }) => (!adminOnly || isAdmin) && (!ownerOnly || canManageProject));
  const active = visibleSections.find(({ id }) => hash === `#${sectionId(id)}`)?.id ?? "general";
  const tokenUsageQuery = useGetProjectTokenUsageQuery(system.id, {
    skip: active !== "token-usage", pollingInterval: 30000, refetchOnMountOrArgChange: true,
  });
  const hasTokenUsage = Boolean(tokenUsageQuery.currentData?.totals.requests);
  const standaloneUsage = active === "token-usage" && !hasTokenUsage;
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
  const [archiveName, setArchiveName] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deleteName, setDeleteName] = useState("");
  const [deleteProject, deleting] = useDeleteSystemMutation();
  const { notify } = useToast();
  const canEditReviews = canManageProject;
  const workspacePeopleQuery = useGetWorkspaceMembersQuery(undefined, { skip: active !== "reviews" || !canEditReviews });
  const [reviewError, setReviewError] = useState(null);
  const [reviewDraft, setReviewDraft] = useState(null);
  const [reviewConfirmOpen, setReviewConfirmOpen] = useState(false);
  const [policySaved, setPolicySaved] = useState(false);
  const [saveGate, savingGate] = useUpdateSystemMutation();
  const members = (system.raw?.owners ?? []).filter(({ status }) => status === "active");
  const owner = members.find(({ role_key }) => role_key === "project_owner");
  const reviewCandidates = workspaceReviewers(workspacePeopleQuery.currentData?.items);
  const people = Array.from(new Map([...members.map(mapSystemMember), ...reviewCandidates]
    .map((person) => [person.userId, { ...person, id: person.userId }])).values());
  const savedStage = (gate) => {
    const assigned = system.raw?.review_gate_approvers?.[gate];
    const legacyPool = Array.isArray(assigned) && assigned.length > 1;
    return {
      required: system.raw?.review_gates?.[gate] ?? (system.raw?.require_human_reviews !== false),
      reviewerId: Array.isArray(assigned) ? (legacyPool ? null : assigned[0]) : assigned,
      legacyPool,
      eligible: reviewCandidates,
    };
  };
  const commonPeople = reviewCandidates;
  const soleReviewer = savedStage(reviewStages[0][0]).reviewerId;
  const sharedReviewer = soleReviewer && reviewStages.every(([gate]) => savedStage(gate).reviewerId === soleReviewer)
    ? soleReviewer : null;
  const savedPolicy = {
    mode: sharedReviewer ? "same" : "individual",
    commonReviewer: sharedReviewer ?? "",
    reviewers: Object.fromEntries(reviewStages.map(([gate]) => [gate, savedStage(gate).reviewerId ?? ""])),
  };
  const policy = reviewDraft ?? savedPolicy;
  const byStage = policy.mode === "individual";
  const getStage = (gate) => ({
    ...savedStage(gate),
    required: true,
    legacyPool: false,
    reviewerId: byStage ? policy.reviewers[gate] : policy.commonReviewer,
  });
  const missingReviewers = reviewStages.filter(([gate]) => {
    const stage = getStage(gate);
    return !stage.eligible.some(({ id }) => id === stage.reviewerId);
  }).length;
  const changedStages = reviewStages.filter(([gate]) =>
    !savedStage(gate).required || getStage(gate).reviewerId !== savedStage(gate).reviewerId);
  const policyChanged = changedStages.length > 0;
  const newReviewers = people.filter((person) => reviewStages.some(([gate]) =>
    getStage(gate).reviewerId === person.id && !members.some((member) =>
      member.user_id === person.id && (system.raw?.review_gate_roles?.[gate] ?? []).includes(member.role_key))));
  const editPolicy = (change) => {
    setReviewDraft((draft) => change(draft ?? savedPolicy));
    setReviewError(null);
    setPolicySaved(false);
  };
  const savePolicy = async () => {
    if (savingGate.isLoading || workspacePeopleQuery.isFetching || workspacePeopleQuery.isError || !canEditReviews || missingReviewers || !policyChanged) return;
    setReviewError(null);
    try {
      await saveGate({
        systemId: system.id,
        ...(isAdmin && { review_gates: Object.fromEntries(reviewStages.map(([gate]) => [gate, true])) }),
        review_gate_approvers: Object.fromEntries(reviewStages.map(([gate]) => [gate, getStage(gate).reviewerId])),
      }).unwrap();
      setReviewDraft(null);
      setReviewConfirmOpen(false);
      setPolicySaved(true);
      notify({ level: "success", category: "System", title: "Review policy saved" });
    } catch (error) {
      setReviewError(getErrorMessage(error, "Could not save the review policy. Try again."));
    }
  };

  const confirmDelete = async () => {
    if (!canManageProject || deleteName !== system.name || deleting.isLoading) return;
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
    if (general.name.trim() !== system.name && projectNameError(general.name)) {
      setGeneralError(projectNameError(general.name));
      return;
    }
    if (textError(general.description, "Description", { required: false })) {
      setGeneralError(textError(general.description, "Description", { required: false }));
      return;
    }
    try {
      await updateSystem({
        systemId: system.id,
        ...(general.name.trim() !== system.name ? { display_name: general.name.trim() } : {}),
        description: general.description.trim() || null,
      }).unwrap();
      notify({ level: "success", category: "System", title: "Project details saved" });
    } catch (error) {
      setGeneralError(getErrorMessage(error, "Could not save project details."));
    }
  };

  const connect = async (repository, token) => {
    if (!canManageRepository) return false;
    setConnecting(true);
    setRepositoryError("");
    try {
      await connectProjectRepository(system.id, repository, token, { title: connection?.status === "connected" ? "Repository changed" : "Repository connected" });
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
    if (!canManageProject || archiveName !== system.name || updateState.isLoading) return;
    setArchiveError("");
    try {
      await updateSystem({ systemId: system.id, status: isArchived ? "active" : "archived" }).unwrap();
      notify({
        level: isArchived ? "success" : "warning",
        category: "Project",
        title: isArchived ? "Project reactivated" : "Project archived",
        detail: isArchived ? `${system.name} is active again.` : `${system.name} is now archived for this workspace.`,
      });
      setArchiveOpen(false);
    } catch (error) {
      setArchiveError(
        getErrorMessage(error, `The project could not be ${isArchived ? "reactivated" : "archived"}.`),
      );
    }
  };

  const nameChanged = general.name.trim() !== system.name;
  const descriptionChanged = general.description.trim() !== (system.description ?? "").trim();

  return (
    <div className="@container/settings-shell flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden bg-[var(--bg-review-canvas)]">
    <article className="flex min-h-0 min-w-0 flex-1 flex-col">
      <h2 className="sr-only">Project settings</h2>

      <div className="flex min-h-0 flex-1 flex-col">
        <nav aria-label="Settings sections" className="shrink-0 bg-panel px-5 pt-3 sm:px-8">
          <div className="py-3 @min-[1050px]/settings-shell:hidden">
            <Dropdown field full ariaLabel="Settings section" selected={active}
              label={visibleSections.find((section) => section.id === active)?.label ?? "Settings section"}
              items={visibleSections.map(({ id, label }) => ({ id, label,
                onSelect: () => navigate(sectionLocation(id)) }))} />
          </div>
          <ul className="hidden gap-1 border-b border-line @min-[1050px]/settings-shell:flex">
            {visibleSections.map(({ id, label }) => <li key={id}>
              <Link to={sectionLocation(id)} aria-current={id === active ? "page" : undefined}
                className={`-mb-px flex min-h-11 items-center whitespace-nowrap border-b-2 px-3 text-sm focus-visible:outline-offset-[-3px] motion-safe:transition-colors ${
                  id === active ? "border-primary font-semibold text-ink"
                    : "border-transparent text-ink-2 hover:border-line-strong hover:text-ink"
                }`}>
                {label}
              </Link>
            </li>)}
          </ul>
        </nav>

        <div key={active} className={`min-h-0 flex-1 px-5 sm:px-8 ${standaloneUsage ? "flex flex-col overflow-y-auto py-3" : active === "activity" ? "flex flex-col overflow-hidden py-3" : active === "reviews" ? "overflow-y-auto py-3" : "overflow-y-auto py-5"}`}>
        <div className={active === "activity" || standaloneUsage ? "flex min-h-0 min-w-0 flex-1 flex-col" : "grid min-w-0 items-start gap-5 @min-[1050px]/settings-shell:grid-cols-[minmax(0,1fr)_240px]"}>
        <div className={standaloneUsage ? "flex min-h-0 min-w-0 flex-1 flex-col" : `card min-w-0 p-4 ${active === "activity" ? "flex min-h-0 flex-1 flex-col sm:p-5" : active === "reviews" ? "" : "sm:p-5"}`}>
          {active === "general" && <SettingsPanel id="general" title="Project details" description="Update the name and description shown to everyone on the project.">
            <form id="project-details-form" className="space-y-5" onSubmit={saveGeneral}>
              <Field id="system-name" label="Project name">
                <input id="system-name" required minLength={MIN_PROJECT_NAME_LENGTH} maxLength={MAX_PROJECT_NAME_LENGTH} className="field" value={general.name}
                  onChange={(event) => setGeneral((form) => ({ ...form, name: event.target.value }))} />
                {nameChanged && projectNameError(general.name) && <p role="status" className="mt-1 text-ui text-danger-700">{projectNameError(general.name)}</p>}
              </Field>
              <Field id="system-description" label="Description">
                <textarea id="system-description" maxLength={2000} className="field min-h-24 resize-y" rows={3}
                  value={general.description} onChange={(event) => setGeneral((form) => ({ ...form, description: event.target.value }))} />
                {textError(general.description, "Description", { required: false }) && <p role="status" className="mt-1 text-ui text-danger-700">{textError(general.description, "Description", { required: false })}</p>}
              </Field>
              {generalError && <p role="alert" className="text-sm text-danger-700">{generalError}</p>}
            </form>
          </SettingsPanel>}

          {active === "reviews" && <SettingsPanel id="reviews" title="Review policy"
            description="All 12 stages require approval. Save and confirm to apply reviewer changes.">
            {workspacePeopleQuery.isLoading && <p className="hint mb-3" role="status">Loading workspace reviewers…</p>}
            {workspacePeopleQuery.isError && <p className="mb-3 text-ui text-danger-700" role="alert">Could not load workspace members. <button type="button" className="link" onClick={workspacePeopleQuery.refetch}>Retry</button></p>}
            <div className="@container/approval-options space-y-4">
              <ReviewerModeChoices mode={policy.mode} onChange={(mode) => editPolicy((draft) => ({ ...draft, mode }))}
                disabled={!canEditReviews || savingGate.isLoading} />
              {!byStage && <DefaultReviewer reviewerId={policy.commonReviewer}
                people={commonPeople} onChange={(commonReviewer) => editPolicy((draft) => ({ ...draft, commonReviewer }))}
                disabled={!canEditReviews || savingGate.isLoading || !commonPeople.length}>
                {!commonPeople.length && <p className="hint mt-2">No active workspace members are available to review this project.</p>}
              </DefaultReviewer>}
              <div className="border-t border-line">
                <ReviewPolicy getStage={getStage} disabled={!canEditReviews} saving={savingGate.isLoading}
                  requiredOnly compact missingReviewers={byStage ? missingReviewers : undefined}
                  onReviewer={(gate, reviewerId) => editPolicy((draft) => ({ ...draft, reviewers: { ...draft.reviewers, [gate]: reviewerId } }))}
                  showReviewers={byStage} />
              </div>
            </div>
          </SettingsPanel>}

          {active === "activity" && canManageProject && <SettingsPanel id="activity" title="Project activity"
            description="Review human conversations, approvals, and other saved actions in this project.">
            <ProjectActivity key={system.id} systemId={system.id} />
          </SettingsPanel>}

          {standaloneUsage && <ProjectTokenUsage key={system.id} usageQuery={tokenUsageQuery} />}
          {active === "token-usage" && hasTokenUsage && <SettingsPanel id="token-usage" title="Token usage"
            description="Recorded AI workflow requests across all versions of this project.">
            <ProjectTokenUsage key={system.id} usageQuery={tokenUsageQuery} />
          </SettingsPanel>}

          {active === "repository" && <SettingsPanel id="repository" title="Code repository"
            description="Manage the GitHub repository and development branch used by AIAE.">
            <div>
              {repositoryQuery.isLoading && <p className="hint" role="status">Loading repository…</p>}
              {repositoryQuery.isError && <button type="button" className="btn btn--secondary" onClick={repositoryQuery.refetch}>Retry loading repository</button>}
              {connection && <Repository embedded error={repositoryError} connection={connection} disabled={!connection.pat_enabled}
                readOnly={!canManageRepository}
                authorizing={connecting} onConnect={connect} />}
            </div>
          </SettingsPanel>}

          {active === "archive" && <SettingsPanel id="archive" title="Archive and deletion"
            description="Manage whether this project remains in the workspace.">
            <div className="divide-y divide-line border-t border-line">
              <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold">{isArchived ? "Reactivate project" : "Archive project"}</h4>
                  <p className="hint mt-1">{isArchived ? "Restore active work and access for assigned project members." : "Remove it from active work while keeping its history and files."}</p>
                </div>
                <button type="button" className="btn btn--secondary" disabled={updateState.isLoading} onClick={() => { setArchiveName(""); setArchiveError(""); setArchiveOpen(true); }}>
                  {archiveAction} project
                </button>
              </div>
              {canManageProject && <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="min-w-0">
                  <h4 className="text-sm font-semibold">Delete project</h4>
                  <p className="hint mt-1">Remove it for everyone in the workspace. Audit records are retained.</p>
                </div>
                <button type="button" className="btn btn--danger" onClick={() => {
                  setDeleteError("");
                  setDeleteName("");
                  setDeleteOpen(true);
                }}>
                  <TrashIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> Delete project
                </button>
              </div>}
            </div>
          </SettingsPanel>}
        </div>

        {active !== "activity" && !standaloneUsage && <aside aria-label="Project summary" className={`card min-w-0 p-4 sm:p-5 ${active === "reviews" ? "@min-[1050px]/settings-shell:sticky @min-[1050px]/settings-shell:top-0" : ""}`}>
          <div>
            <h2 className="type-section-title">Project summary</h2>
            <dl className="mt-3 grid grid-cols-[repeat(auto-fit,minmax(min(100%,8rem),1fr))] gap-3 @min-[1050px]/settings-shell:grid-cols-1">
              <div><dt className="type-caption">Project</dt><dd className="mt-0.5 break-words text-sm font-medium text-ink">{system.name}</dd></div>
              {owner && <div><dt className="type-caption">Owner</dt><dd className="mt-0.5 break-words text-sm text-ink">{mapSystemMember(owner).name}</dd></div>}
            </dl>
            {active === "reviews" && <div className="mt-4 border-t border-line pt-3">
              <h3 className="text-sm font-semibold text-ink">What stays in place</h3>
              <p className="type-caption mt-1">Pending reviews and required checks are unchanged.</p>
            </div>}
          </div>
        </aside>}
        </div>
        </div>
      </div>
      {active === "general" && <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-panel px-5 py-3 sm:px-8">
        <p className="type-caption" role="status">{nameChanged || descriptionChanged ? "You have unsaved changes." : "All changes saved."}</p>
        <button type="submit" form="project-details-form" className="btn btn--primary"
          disabled={updateState.isLoading || Boolean(textError(general.description, "Description", { required: false })) || (nameChanged && Boolean(projectNameError(general.name))) || !(nameChanged || descriptionChanged)}>
          {updateState.isLoading ? "Saving…" : "Save changes"}
        </button>
      </footer>}

      {active === "reviews" && canEditReviews && <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-panel px-5 py-3 sm:px-8">
        <p className="type-caption" role="status">{missingReviewers ? byStage ? `${missingReviewers} stages need a reviewer.` : "Choose one reviewer for all stages."
          : policyChanged ? "You have unsaved reviewer changes." : policySaved ? "Review policy saved." : "No unsaved changes."}</p>
        <div className="flex items-center gap-2">
          <button type="button" className="btn btn--secondary" disabled={!reviewDraft || savingGate.isLoading}
            onClick={() => { setReviewDraft(null); setReviewError(null); }}>Discard changes</button>
          <button type="button" className="btn btn--primary" disabled={!policyChanged || missingReviewers > 0 || savingGate.isLoading || workspacePeopleQuery.isFetching || workspacePeopleQuery.isError}
            onClick={() => { setReviewError(null); setReviewConfirmOpen(true); }}>Save review policy</button>
        </div>
      </footer>}
      {canEditReviews && reviewConfirmOpen && <Dialog title="Confirm reviewer changes" description={system.name}
        onClose={() => { if (!savingGate.isLoading) setReviewConfirmOpen(false); }}
        footer={<>
          <button type="button" className="btn btn--secondary" disabled={savingGate.isLoading} onClick={() => setReviewConfirmOpen(false)}>Cancel</button>
          <button type="button" className="btn btn--primary" disabled={savingGate.isLoading} onClick={savePolicy}>
            {savingGate.isLoading ? "Saving…" : "Confirm changes"}
          </button>
        </>}>
        <p className="text-ui text-ink-2">{byStage ? "Save the following stage assignments?"
          : `${people.find(({ id }) => id === policy.commonReviewer)?.name ?? "The selected reviewer"} will review all ${reviewStages.length} stages.`}</p>
        {byStage && <dl className="mt-4 divide-y divide-line rounded-ctl border border-line px-3">
          {changedStages.map(([gate, label]) => <div key={gate} className="flex flex-wrap justify-between gap-2 py-2 text-ui">
            <dt className="text-ink-2">{label}</dt><dd className="font-medium text-ink">{people.find(({ id }) => id === getStage(gate).reviewerId)?.name}</dd>
          </div>)}  
        </dl>}
        {newReviewers.length > 0 && <p className="text-ui mt-3 text-ink-2">{newReviewers.map(({ name }) => name).join(", ")} will receive project Reviewer access to approve the assigned stages.</p>}
        <p className="type-caption mt-3">Changes apply to new versions. Pending reviews and required checks stay in place.</p>
        {reviewError && <p role="alert" className="mt-3 text-ui text-danger-700">{reviewError}</p>}
      </Dialog>}

      {canManageProject && archiveOpen && (
        <Dialog
          title={`${archiveAction} project`}
          description={isArchived ? `${system.name} will become active again.` : `${system.name} will leave active work for everyone in the workspace.`}
          onClose={() => { if (!updateState.isLoading) setArchiveOpen(false); }}
          footer={
            <>
              <button
                type="button"
                className="btn btn--secondary"
                disabled={updateState.isLoading}
                onClick={() => setArchiveOpen(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn--primary"
                disabled={updateState.isLoading || archiveName !== system.name}
                onClick={archiveSystem}
              >
                <ArchiveBoxIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {updateState.isLoading ? isArchived ? "Reactivating…" : "Archiving…" : `${archiveAction} project`}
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
            {isArchived ? "Assigned members will be able to open the project and continue their work."
              : "Its history and files stay available to the project owner and workspace admins. They can reactivate it here."}
          </p>
          <div className="mt-4"><Field id="archive-project-name" label={<>Type <strong>{system.name}</strong> to confirm</>}>
            <input id="archive-project-name" className="field" autoComplete="off" spellCheck={false} value={archiveName}
              disabled={updateState.isLoading} onChange={(event) => setArchiveName(event.target.value)} />
          </Field></div>
        </Dialog>
      )}
      {canManageProject && deleteOpen && <Dialog title="Delete project" description={system.name}
        onClose={() => { if (!deleting.isLoading) setDeleteOpen(false); }}
        footer={<>
          <button type="button" className="btn btn--secondary" disabled={deleting.isLoading}
            onClick={() => setDeleteOpen(false)}>Cancel</button>
          <button type="button" className="btn btn--danger" disabled={deleting.isLoading || deleteName !== system.name} onClick={confirmDelete}>
            {deleting.isLoading ? "Deleting…" : "Delete project"}
          </button>
        </>}>
        <p className="text-sm leading-6">This removes the project from the workspace for everyone. You can reuse its name. Its records are retained for audit.</p>
        <div className="mt-4"><Field id="delete-project-name" label={<>Type <strong>{system.name}</strong> to confirm</>}>
          <input id="delete-project-name" className="field" autoComplete="off" spellCheck={false} value={deleteName}
            disabled={deleting.isLoading} onChange={(event) => setDeleteName(event.target.value)} />
        </Field></div>
        {deleteError && <p role="alert" className="mt-3 text-sm text-danger-700">{deleteError}</p>}
      </Dialog>}
    </article>
    </div>
  );
}

function SettingsPanel({ id, title, description, meta, children }) {
  const panelId = sectionId(id);
  return <section id={panelId} aria-labelledby={`${panelId}-title`} className={id === "activity" ? "flex min-h-0 flex-1 flex-col" : undefined}>
    <header className={`${id === "reviews" ? "mb-3" : "mb-5"} flex shrink-0 flex-wrap items-start justify-between gap-2`}>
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
