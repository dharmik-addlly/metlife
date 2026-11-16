import {
  CheckIcon,
  KeyIcon,
  PlayCircleIcon,
  ShareIcon,
  UserIcon,
} from "@heroicons/react/24/outline";
import {
  directoryUsers,
  newSystemRepository as defaults,
} from "../../data/mockData";
import Dropdown from "../../util/Dropdown";
import { Spinner } from "../../util/Loader";

const ICON = { strokeWidth: 1.75 };

function RepositoryTimeline() {
  return (
    <section aria-labelledby="whats-next" className="card px-5 py-5">
      <h3 id="whats-next" className="text-[13px] font-semibold text-ink">
        What happens next
      </h3>

      <ol className="mt-4">
        {defaults.whatHappensNext.map((item, i) => {
          const last = i === defaults.whatHappensNext.length - 1;

          return (
            <li key={item.id} className="relative flex gap-3 pb-4 last:pb-0">
              {!last && (
                <span
                  aria-hidden="true"
                  className="absolute top-[19px] bottom-0 left-[9px] w-px bg-n-200"
                />
              )}

              <PlayCircleIcon
                className={`relative z-10 h-[19px] w-[19px] shrink-0 ${item.first ? "text-primary-ink" : "text-n-300"}`}
                aria-hidden="true"
                {...ICON}
              />

              <span className="min-w-0">
                <span
                  className={`block text-[13px] leading-5 font-medium ${item.first ? "text-ink" : "text-ink-2"}`}
                >
                  {item.title}
                </span>
                <span className="mt-0.5 block text-xs leading-4 text-ink-3">
                  {item.note}
                </span>
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function SystemSummary({ name, owner, docCount }) {
  const rows = [
    { label: "Name", value: name || "Not named yet" },
    {
      label: "System owner",
      value: directoryUsers.find((u) => u.id === owner)?.name ?? "Not chosen",
    },
    { label: "Usable documents", value: docCount },
  ];

  return (
    <section aria-labelledby="your-system" className="card px-5 py-5">
      <h3 id="your-system" className="text-[13px] font-semibold text-ink">
        Your system
      </h3>

      <dl className="mt-3 space-y-2.5">
        {rows.map((row) => (
          <div key={row.label}>
            <dt className="text-xs leading-4 text-ink-3">{row.label}</dt>
            <dd className="text-[13px] leading-5 text-ink">{row.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function Repository({
  repo,
  onRepoChange,
  connected,
  authorizing,
  connectedAs,
  onConnect,
  summary,
  footer,
}) {
  const set = (key, value) => onRepoChange({ ...repo, [key]: value });

  const field = (id, label, key, hint) => (
    <div>
      <label htmlFor={id} className="label">
        {label}
      </label>
      <input
        id={id}
        className="field mt-1.5"
        value={repo[key]}
        onChange={(e) => set(key, e.target.value)}
      />
      {hint && <p className="hint mt-1.5">{hint}</p>}
    </div>
  );

  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
      <section
        aria-labelledby="repo-heading"
        className="card order-2 px-6 py-6 xl:order-1"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <h2
            id="repo-heading"
            className="text-[15px] leading-5 font-semibold text-ink"
          >
            Connect your code repository
          </h2>

          <span
            className="tag shrink-0"
            data-tone={connected ? "success" : undefined}
          >
            <span
              aria-hidden="true"
              className={`h-1.5 w-1.5 rounded-full ${connected ? "bg-success-600" : "bg-n-400"}`}
            />
            {connected ? "Connected" : "Not connected"}
          </span>
        </div>

        <p className="mt-1.5 max-w-[620px] text-[13px] leading-5 text-ink-2">
          The repository holds this system's code. AIAE works on a separate
          branch and sends changes to your team for review.
        </p>

        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-ctl border border-line bg-n-25 px-4 py-3">
          <span className="flex min-w-0 items-center gap-3">
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600">
              <ShareIcon
                className="h-[18px] w-[18px]"
                aria-hidden="true"
                {...ICON}
              />
            </span>

            <span className="min-w-0">
              <span className="block text-[13px] font-semibold text-ink">
                {defaults.provider}
              </span>

              {connected ? (
                <span className="flex items-center gap-1.5 text-xs leading-4 text-ink-3">
                  <UserIcon
                    className="h-3.5 w-3.5 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  Connected as {connectedAs}
                </span>
              ) : (
                <span className="block text-xs leading-4 text-ink-3">
                  {defaults.pendingNote}
                </span>
              )}
            </span>
          </span>

          {connected ? (
            <span className="tag shrink-0" data-tone="success">
              <CheckIcon
                className="h-3.5 w-3.5 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
              Authorized
            </span>
          ) : (
            <button
              type="button"
              className="btn btn--secondary btn--sm"
              onClick={onConnect}
              disabled={authorizing}
            >
              {authorizing ? (
                <>
                  <Spinner size={14} />
                  Authorizing…
                </>
              ) : (
                <>
                  <KeyIcon
                    className="h-4 w-4 shrink-0"
                    aria-hidden="true"
                    {...ICON}
                  />
                  {defaults.connectAction}
                </>
              )}
            </button>
          )}
        </div>

        <div className="mt-5 grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
          {field("repo-organisation", "Organisation", "organisation")}
          {field("repo-project", "Azure DevOps project", "project")}
          {connected ? (
            <div>
              <span className="label">Repository</span>
              <div className="mt-1.5">
                <Dropdown
                  label={repo.repository}
                  ariaLabel="Repository"
                  field
                  full
                  width={320}
                  items={defaults.repositories.map((name) => ({
                    id: name,
                    label: name,
                    onSelect: () => set("repository", name),
                  }))}
                />
              </div>
              <p className="hint mt-1.5">{defaults.repositoryHint}</p>
            </div>
          ) : (
            field(
              "repo-repository",
              "Repository",
              "repository",
              defaults.repositoryHint,
            )
          )}
          {field("repo-branch", "Default branch", "defaultBranch")}
        </div>

        <p className="mt-4 flex items-start gap-2.5 rounded-ctl bg-ai-25 px-3.5 py-3 text-[13px] leading-5 text-ai-700">
          <ShareIcon
            className="mt-0.5 h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
          <span>
            Development branch:{" "}
            <span className="font-medium">{defaults.workingBranch}</span>.{" "}
            {defaults.branchNote}
          </span>
        </p>

        <div className="rule my-6" />

        <h3 className="text-[13px] font-semibold text-ink">
          Proposed permissions
        </h3>

        <ul className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
          {defaults.permissions.map((permission) => (
            <li
              key={permission}
              className="flex items-start gap-2 text-[13px] leading-5 text-ink-2"
            >
              <CheckIcon
                className="mt-0.5 h-4 w-4 shrink-0 text-success-600"
                aria-hidden="true"
                {...ICON}
              />
              {permission}
            </li>
          ))}
        </ul>

        {footer && (
          <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
            {footer}
          </div>
        )}
      </section>

      <div className="order-1 flex flex-col gap-5 xl:order-2">
        <RepositoryTimeline />
        <SystemSummary {...summary} />
      </div>
    </div>
  );
}
