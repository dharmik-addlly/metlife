import { useEffect, useRef, useState } from "react";
import {
  ArchiveBoxIcon,
  CheckIcon,
  ClockIcon,
  PencilSquareIcon,
  ShareIcon,
  UserGroupIcon,
} from "@heroicons/react/24/outline";
import { repositoryBaseline, systemSettings } from "../../data/mockData";
import {
  connectRepository,
  repositoryProgress,
} from "./Requirement/repositoryProgress";
import ProjectVersions from "./ProjectVersions";
import ProjectPeople from "./ProjectPeople";
import Dialog from "../../util/Dialog";
import { useUpdateSystemMutation } from "../../features/systems/systemsApi";
import { useGetSystemMembersQuery } from "../../features/systems/systemsApi";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";
import { useToast } from "../ToastNotifications";

const ICON = { strokeWidth: 1.75 };

const sectionId = (id) => `system-settings-${id}`;

export default function SystemSettings({ system }) {
  const repo = repositoryProgress.use(system.id);
  const [general, setGeneral] = useState({
    name: system.name,
    shortName: systemSettings.general.shortName,
    description: system.summary ?? "",
    mainGoal: systemSettings.general.mainGoal,
  });

  const [active, setActive] = useState(systemSettings.sections[0].id);
  const [updateSystem, updateState] = useUpdateSystemMutation();
  const { data: memberData } = useGetSystemMembersQuery(system.id);
  const projectPeople = unwrapApi(memberData)?.length ?? 0;
  const [archiveOpen, setArchiveOpen] = useState(false);
  const [archiveError, setArchiveError] = useState("");
  const { notify } = useToast();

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
              value={repo.status === "connected" ? "Connected" : "Not connected"}
              tone={repo.status === "connected" ? "approved" : "warning"}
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

              <Field id="system-short-name" label="Short name">
                <input
                  id="system-short-name"
                  className="field"
                  value={general.shortName}
                  onChange={(event) =>
                    setGeneral((form) => ({
                      ...form,
                      shortName: event.target.value,
                    }))
                  }
                />
              </Field>

              <Field id="system-description" label="Description">
                <textarea
                  id="system-description"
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

              <Field id="system-main-goal" label="Main goal">
                <input
                  id="system-main-goal"
                  className="field"
                  placeholder="What does a good outcome look like?"
                  value={general.mainGoal}
                  onChange={(event) =>
                    setGeneral((form) => ({
                      ...form,
                      mainGoal: event.target.value,
                    }))
                  }
                />
              </Field>
            </div>

            <SaveBar label="Save changes" onSave={() => setGeneral(general)} />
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
            <div className="space-y-4 px-5 py-5">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-ctl border border-line bg-n-25 px-4 py-3">
                <span
                  aria-hidden="true"
                  className="grid h-9 w-9 shrink-0 place-items-center rounded-ctl bg-blue-50 text-blue-600"
                >
                  <ShareIcon className="h-[18px] w-[18px]" {...ICON} />
                </span>

                <div className="min-w-0 flex-1">
                  <p className="text-[13px] leading-5 font-semibold text-ink">
                    {systemSettings.repository.provider}
                  </p>
                  <p className="truncate font-mono text-[12px] leading-4 text-ink-3">
                    {systemSettings.repository.organisation}/
                    {systemSettings.repository.area}/
                    {systemSettings.repository.repository}
                  </p>
                </div>

                <span
                  className="tag shrink-0"
                  data-tone={repo.status === "connected" ? undefined : "warning"}
                >
                  <span
                    aria-hidden="true"
                    className={`h-1.5 w-1.5 rounded-full ${repo.status === "connected" ? "bg-success-600" : "bg-n-400"}`}
                  />
                  {repo.status === "connected"
                    ? systemSettings.repository.connectionNote
                    : "Not connected"}
                </span>
              </div>

              <dl>
                <Row label="Organisation">
                  {systemSettings.repository.organisation}
                </Row>
                <Row label="Azure area">{systemSettings.repository.area}</Row>
                <Row label="Repository" mono>
                  {systemSettings.repository.repository}
                </Row>
                <Row label="Main branch" mono>
                  {systemSettings.repository.mainBranch}
                </Row>
                <Row label="Development branch" mono>
                  {systemSettings.repository.workingBranch}
                </Row>
                <Row label="Connected">{repo.connectedAt ?? "Not connected yet"}</Row>
                <Row label="Baseline">
                  {repo.baselineVerified
                    ? repo.scope === "new"
                      ? `Not applicable · ${repo.naReason}`
                      : `Verified · ${repo.verifiedAt}`
                    : repositoryBaseline.overviewStatus.pending}
                </Row>
              </dl>
            </div>

            <div className="flex justify-end border-t border-line bg-n-25 px-5 py-3">
              {repo.status !== "connected" && (
                <button
                  type="button"
                  className="btn btn--primary mr-2"
                  onClick={() => connectRepository(system.id)}
                >
                  {repositoryBaseline.connectBanner.action}
                </button>
              )}
              <button type="button" className="btn btn--secondary">
                Change repository
              </button>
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

function Row({ label, mono = false, children }) {
  return (
    <div className="grid grid-cols-1 gap-x-4 border-b border-line py-2.5 last:border-0 sm:grid-cols-[170px_minmax(0,1fr)]">
      <dt className="text-[13px] leading-5 text-ink-3">{label}</dt>
      <dd
        className={`min-w-0 break-words text-[13px] leading-5 text-ink-2 ${
          mono ? "font-mono text-[12px]" : ""
        }`}
      >
        {children}
      </dd>
    </div>
  );
}

function SaveBar({ label, onSave }) {
  const [saved, setSaved] = useState(false);
  const timer = useRef(null);

  useEffect(() => () => clearTimeout(timer.current), []);

  return (
    <div className="flex flex-wrap items-center justify-end gap-3 border-t border-line bg-n-25 px-5 py-3">
      <span
        aria-live="polite"
        className={`flex items-center gap-1.5 text-[13px] font-medium text-success-700 transition-opacity duration-150 ${
          saved ? "opacity-100" : "opacity-0"
        }`}
      >
        <CheckIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        Saved
      </span>

      <button
        type="button"
        className="btn btn--primary"
        onClick={() => {
          onSave();
          setSaved(true);
          clearTimeout(timer.current);
          timer.current = setTimeout(() => setSaved(false), 2500);
        }}
      >
        {label}
      </button>
    </div>
  );
}
