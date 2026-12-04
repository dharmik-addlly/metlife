import { useEffect, useState } from "react";
import { useSelector } from "react-redux";
import { useNavigate } from "react-router-dom";
import {
  ArchiveBoxIcon,
  ClockIcon,
  PencilSquareIcon,
  ShareIcon,
  TrashIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import { systemSettings } from "../../data/mockData";
import Repository from "../NewSystem/Repository";
import ProjectVersions from "./ProjectVersions";
import ProjectPeople from "./ProjectPeople";
import Dialog from "../../util/Dialog";
import {
  connectProjectRepository,
  useDeleteSystemMutation,
  useGetRepositoryConnectionQuery,
  useUpdateSystemMutation,
} from "../../features/systems/systemsApi";
import { useGetSystemMembersQuery } from "../../features/systems/systemsApi";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { selectAuthUser } from "../../features/auth/authSlice";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const sectionId = (id) => `system-settings-${id}`;

export default function SystemSettings({ system }) {
  const navigate = useNavigate();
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

  const [active, setActive] = useState(systemSettings.sections[0].id);
  const [updateSystem, updateState] = useUpdateSystemMutation();
  const { data: memberData } = useGetSystemMembersQuery(system.id);
  const projectPeople = unwrapApi(memberData)?.length ?? 0;
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archiveError, setArchiveError] = useState("");
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [deleteProject, deleting] = useDeleteSystemMutation();
  const { notify } = useToast();
  const canDelete = user?.is_workspace_admin || system.raw?.owners?.some((owner) =>
    owner.user_id === user?.user_id && owner.is_primary && owner.status === "active" &&
    ["business_owner", "technical_owner"].includes(owner.role_key));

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

  const saveGeneral = async () => {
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
      setRepositoryError(getErrorMessage(error, "Could not connect the repository."));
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

  useEffect(() => {
    const targets = systemSettings.sections
      .map((section) => document.getElementById(sectionId(section.id)))
      .filter(Boolean);

    const observer = new IntersectionObserver(
      (entries) => {
        const seen = entries
          .filter((entry) => entry.isIntersecting)
          .sort(
            (a, b) => a.boundingClientRect.top - b.boundingClientRect.top,
          )[0];

        if (seen) setActive(seen.target.id.replace("system-settings-", ""));
      },
      { rootMargin: "-176px 0px -55% 0px", threshold: 0 },
    );

    for (const target of targets) observer.observe(target);
    return () => observer.disconnect();
  }, []);

  const jumpTo = (id) => {
    document
      .getElementById(sectionId(id))
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
    setActive(id);
  };

  return (
    <div className="mx-auto flex max-w-[1500px] flex-col gap-5">
      <article className="card overflow-hidden px-0 py-0">
        <header className="flex flex-col gap-5 px-5 py-5 sm:px-6 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0">
            <p className="flex items-center gap-2 text-[12px] leading-4 font-semibold tracking-[0.06em] text-ai-700 uppercase">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-ai-500"
              />
              System settings · {system.name}
            </p>

            <h2 className="mt-2 text-[24px] leading-8 font-semibold tracking-[-0.02em] text-ink">
              Settings
            </h2>
            <p className="mt-1.5 max-w-[720px] text-[13px] leading-5 text-ink-2">
              {systemSettings.intro}
            </p>
          </div>

          <dl className="grid shrink-0 grid-cols-3 gap-2 lg:flex">
            <Stat label="Sections" value={systemSettings.sections.length} />
            <Stat
              label="Project people"
              value={projectPeople}
            />
            <Stat
              label="Repository"
              value={connection?.connected ? "Connected" : "Not connected"}
              tone={connection?.connected ? "approved" : "warning"}
            />
          </dl>
        </header>
      </article>

      <div className="grid grid-cols-[minmax(0,1fr)] gap-5 lg:grid-cols-[180px_minmax(0,1fr)] xl:grid-cols-[200px_minmax(0,1fr)] lg:gap-8">
        <nav
          aria-label="Settings sections"
          className="card px-2 py-2 lg:sticky lg:top-[168px] lg:self-start"
        >
          <ul className="-mx-1 flex gap-1 overflow-x-auto px-1 pb-1 lg:mx-0 lg:flex-col lg:gap-0.5 lg:overflow-visible lg:px-0 lg:pb-0">
            {systemSettings.sections.map((section) => {
              const isActive = section.id === active;

              return (
                <li key={section.id} className="shrink-0 lg:shrink">
                  <button
                    type="button"
                    onClick={() => jumpTo(section.id)}
                    aria-current={isActive ? "true" : undefined}
                    className={`w-full rounded-ctl px-3 py-2.5 text-left text-[13px] whitespace-nowrap lg:py-2 transition-colors duration-150 ${
                      isActive
                        ? "bg-blue-25 font-semibold text-blue-800"
                        : "text-ink-2 hover:bg-n-100 hover:text-ink"
                    }`}
                  >
                    {section.label}
                  </button>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="flex min-w-0 flex-col gap-5">
          <Card
            id="general"
            icon={PencilSquareIcon}
            title="General"
            description={systemSettings.general.blurb}
          >
            <div className="space-y-4 px-5 py-5">
              <Field
                id="system-name"
                label="System name"
                hint={systemSettings.general.nameHint}
              >
                <input
                  id="system-name"
                  maxLength={160}
                  className="field"
                  value={general.name}
                  onChange={(event) =>
                    setGeneral((form) => ({
                      ...form,
                      name: event.target.value,
                    }))
                  }
                />
              </Field>

              <Field id="system-description" label="Description">
                <textarea
                  id="system-description"
                  maxLength={4000}
                  className="field min-h-[120px] resize-y"
                  rows={5}
                  value={general.description}
                  onChange={(event) =>
                    setGeneral((form) => ({
                      ...form,
                      description: event.target.value,
                    }))
                  }
                />
              </Field>

              {generalError && <p role="alert" className="text-danger-700">{generalError}</p>}
              <button type="button" className="btn btn--primary"
                disabled={updateState.isLoading || !general.name.trim()} onClick={saveGeneral}>
                Save changes
              </button>
            </div>
          </Card>

          <Card
            id="people"
            icon={UserGroupIcon}
            title="People and approvals"
            description="Who holds each project role, and who approves its stages."
          >
            <ProjectPeople system={system} />
          </Card>

          <Card
            id="versions"
            icon={ClockIcon}
            title="Versions"
            description="Every version of this system, and which one the team is working on."
          >
            <ProjectVersions system={system} />
          </Card>

          <Card
            id="repository"
            icon={ShareIcon}
            title="Code repository"
            description={systemSettings.repository.blurb}
          >
            <div className="px-5 py-5">
              {repositoryQuery.isLoading && <p>Loading repository…</p>}
              {repositoryQuery.isError && (
                <button className="btn btn--secondary" onClick={repositoryQuery.refetch}>Retry loading repository</button>
              )}
              {repositoryError && <p role="alert" className="mb-3 text-danger-700">{repositoryError}</p>}
              {connection && <Repository
                connection={connection}
                disabled={!connection.pat_enabled}
                authorizing={connecting}
                onConnect={connect}
              />}
            </div>
          </Card>

          <Card
            id="archive"
            icon={ArchiveBoxIcon}
            title="Archive"
            description={systemSettings.archive.blurb}
          >
            <div className="px-5 py-5">
              <button
                type="button"
                className="btn btn--secondary"
                disabled={system.status === "archived"}
                onClick={() => setArchiveOpen(true)}
              >
                <ArchiveBoxIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                {system.status === "archived"
                  ? "System archived"
                  : "Archive this system"}
              </button>
              <p className="hint mt-2">
                Archiving keeps every version and source, but removes the system
                from active work in this workspace.
              </p>
              {canDelete && <div className="mt-5 border-t border-line pt-4">
                <button type="button" className="btn btn--danger" onClick={() => {
                  setDeleteError("");
                  setDeleteOpen(true);
                }}>
                  <TrashIcon className="h-4 w-4" aria-hidden="true" /> Delete project
                </button>
              </div>}
            </div>
          </Card>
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
        <p className="text-sm leading-6">This removes the project from the workspace for everyone. Its records are retained for audit.</p>
        {deleteError && <p role="alert" className="mt-3 text-sm text-danger-700">{deleteError}</p>}
      </Dialog>}
    </div>
  );
}

function Stat({ label, value, tone = false }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line bg-n-25 px-2 py-2 text-center sm:px-3 lg:min-w-[86px]">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1">
        {tone ? (
          <span
            className={`inline-flex items-center gap-1 text-[12px] leading-5 font-semibold sm:gap-1.5 sm:text-[13px] ${
              tone === "approved" ? "text-success-700" : "text-warning-700"
            }`}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                tone === "approved" ? "bg-success-600" : "bg-warning-500"
              }`}
            />
            {value}
          </span>
        ) : (
          <span className="text-[15px] leading-5 font-semibold text-ink tabular-nums">
            {value}
          </span>
        )}
      </dd>
    </div>
  );
}

function Card({ id, icon: Icon, title, description, children }) {
  return (
    <section
      id={sectionId(id)}
      aria-labelledby={`${sectionId(id)}-title`}
      className="card scroll-mt-20 overflow-hidden md:scroll-mt-[176px]"
    >
      <div className="flex items-start gap-3 border-b border-line px-5 py-4">
        <span
          aria-hidden="true"
          className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-ai-50 text-ai-600"
        >
          <Icon className="h-[18px] w-[18px]" {...ICON} />
        </span>

        <div className="min-w-0">
          <h3
            id={`${sectionId(id)}-title`}
            className="text-[15px] leading-5 font-semibold text-ink"
          >
            {title}
          </h3>
          <p className="mt-0.5 max-w-[720px] text-[13px] leading-5 text-ink-3">
            {description}
          </p>
        </div>
      </div>

      {children}
    </section>
  );
}

function Field({ id, label, hint, children }) {
  return (
    <div className="min-w-0">
      {id ? (
        <label htmlFor={id} className="label">
          {label}
        </label>
      ) : (
        <span className="label">{label}</span>
      )}

      <div className="mt-1.5">{children}</div>
      {hint && <p className="hint mt-1.5">{hint}</p>}
    </div>
  );
}
