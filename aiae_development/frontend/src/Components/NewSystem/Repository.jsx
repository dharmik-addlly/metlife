import { useState } from "react";
import { ExclamationCircleIcon, ShareIcon } from "@heroicons/react/24/outline";
import Dialog from "../../util/Dialog";


const repositoryHint = "Enter the repository as owner/repository, for example your-team/todo-app.";
const tokenHint = "Enter a valid GitHub personal access token starting with github_pat_ or ghp_.";


function validateRepository(repository, token) {
  const errors = {};
  if (repository.length > 255 || !/^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(repository)) errors.repository_full_name = repositoryHint;
  if (token.length < 20 || token.length > 512 || !/^(github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]{36})$/.test(token)) errors.token = tokenHint;
  return errors;
}

function repositoryErrors(error) {
  if (!error) return {};
  const data = error.response?.data ?? error.data;
  const errors = {};
  if (Array.isArray(data?.detail)) {
    for (const issue of data.detail) {
      const field = issue.loc?.at(-1);
      if (field === "repository_full_name") errors[field] = repositoryHint;
      else if (field === "token") errors[field] = tokenHint;
    }
    if (Object.keys(errors).length) return errors;
  }
  errors.connection = typeof data?.detail === "string" ? data.detail
    : typeof data?.message === "string" ? data.message
      : error.code === "ECONNABORTED" ? "The connection timed out. Please try again."
        : !error.response && !error.status ? "Could not reach the server. Check your connection and try again."
          : "The repository could not be connected. Check the repository name and token permissions, then try again.";
  return errors;
}

export default function Repository({
  connection,
  disabled,
  authorizing,
  onConnect,
  error,
  footer,
  formId,
  embedded = false,
}) {
  const [repository, setRepository] = useState("");
  const [token, setToken] = useState("");
  const [editing, setEditing] = useState(false);
  const [confirmChange, setConfirmChange] = useState(false);
  const [validationErrors, setValidationErrors] = useState({});
  const [changedFields, setChangedFields] = useState({});
  const serverErrors = repositoryErrors(error);
  const errors = Object.fromEntries(Object.entries({
    ...Object.fromEntries(Object.entries(serverErrors).filter(([field]) => !changedFields[field])),
    ...validationErrors,
  }).filter(([, message]) => Boolean(message)));
  const showForm = !connection?.connected || editing;

  const connect = async (event) => {
    event.preventDefault();
    const credential = token.trim();
    const validation = validateRepository(repository.trim(), credential);
    setValidationErrors(validation);
    if (Object.keys(validation).length) return;
    setChangedFields({});
    if (await onConnect(repository.trim(), credential)) {
      setToken("");
      setEditing(false);
    }
  };

  return (
    <section aria-label="Code repository" className={`@container/repository ${embedded ? "" : "card px-6 py-6"}`}>
      {!formId && <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <ShareIcon className="h-5 w-5 shrink-0 text-primary" aria-hidden="true" />
          <h2 className="type-section-title">GitHub</h2>
          <span className="tag" data-tone={connection?.connected ? "success" : undefined}>
            {connection?.connected ? "Connected" : "Not connected"}
          </span>
        </div>
        {connection?.connected && !editing && !disabled && <button type="button" className="btn btn--secondary" disabled={authorizing}
          onClick={() => setConfirmChange(true)}>
          Change repository
        </button>}
      </div>}

      {connection?.connected && <dl className="mt-4 grid min-w-0 gap-4 border-y border-line bg-n-25 px-4 py-3 @min-[600px]/repository:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <div className="min-w-0">
          <dt className="type-caption">Repository</dt>
          <dd className="mt-1 break-words text-ui font-semibold text-ink">{connection.repository_full_name}</dd>
        </div>
        <div className="min-w-0">
          <dt className="type-caption">Development branch</dt>
          <dd className="mt-1 break-words text-ui text-ink">{connection.base_branch || "—"}</dd>
        </div>
        <div className="min-w-0">
          <dt className="type-caption">Commit</dt>
          <dd className="mt-1 text-ui text-ink"><code title={connection.base_sha || undefined}>{connection.base_sha?.slice(0, 8) || "—"}</code></dd>
        </div>
      </dl>}

      {showForm && (disabled ? (
        <p className="hint mt-4">This workspace has GitHub token connections disabled.</p>
      ) : (
        <form id={formId} className={`space-y-4 ${formId ? "" : "mt-4"}`} onSubmit={connect} noValidate>
          {Object.keys(errors).length > 0 && <div role="alert" className="flex items-start gap-2 rounded-ctl border border-line bg-surface px-3 py-3 text-[13px]">
            <ExclamationCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-danger-700" aria-hidden="true" />
            <div><p className="font-semibold text-ink">{connection?.connected ? "Repository change failed" : "Repository not connected"}</p>
              <p className="mt-1 text-ink-2">{errors.connection || "Review the highlighted fields and try again."}</p></div>
          </div>}
          <div className="grid items-start gap-4 @min-[600px]/repository:grid-cols-2">
          <div>
            <label className="label" htmlFor="repo-full-name">Repository</label>
            <input id="repo-full-name" required className="field mt-1.5 aria-[invalid=true]:border-danger-700" value={repository}
              placeholder="owner/repository" autoComplete="off" disabled={authorizing}
              aria-invalid={Boolean(errors.repository_full_name)} aria-describedby="repo-name-hint repo-name-error"
              onChange={(event) => {
                setRepository(event.target.value);
                setChangedFields((fields) => ({ ...fields, repository_full_name: true, connection: true }));
                setValidationErrors((fields) => ({ ...fields, repository_full_name: undefined }));
              }} />
            <p id="repo-name-hint" className="hint mt-1.5">Use owner/repository, for example your-team/todo-app.</p>
            <p id="repo-name-error" className="mt-1 text-[13px] text-danger-700">{errors.repository_full_name}</p>
          </div>
          <div>
            <label className="label" htmlFor="repo-pat">GitHub personal access token</label>
            <input id="repo-pat" type="password" required className="field mt-1.5 aria-[invalid=true]:border-danger-700"
              value={token} autoComplete="off" disabled={authorizing}
              onChange={(event) => {
                setToken(event.target.value);
                setChangedFields((fields) => ({ ...fields, token: true, connection: true }));
                setValidationErrors((fields) => ({ ...fields, token: undefined }));
              }} aria-invalid={Boolean(errors.token)} aria-describedby="repo-pat-hint repo-pat-error" />
            <p id="repo-pat-hint" className="hint mt-1.5">
              Use a token with access to this repository.
            </p>
            <p id="repo-pat-error" className="mt-1 text-[13px] text-danger-700">{errors.token}</p>
          </div>
          </div>
          {!formId && <div className="flex flex-wrap items-center justify-end gap-2 border-t border-line pt-4">
            <button type="submit" className="btn btn--primary" disabled={authorizing}>
              {authorizing ? "Connecting…" : "Connect with PAT"}
            </button>
            {connection?.connected && editing && <button type="button" className="btn btn--secondary" disabled={authorizing}
              onClick={() => {
                setRepository(connection.repository_full_name);
                setToken("");
                setValidationErrors({});
                setChangedFields({ repository_full_name: true, token: true, connection: true });
                setEditing(false);
              }}>
              Cancel
            </button>}
          </div>}
        </form>
      ))}
      {confirmChange && connection?.connected && <Dialog
        title="Change repository?"
        description={connection.repository_full_name}
        onClose={() => setConfirmChange(false)}
        footer={<>
          <button type="button" className="btn btn--secondary" onClick={() => setConfirmChange(false)}>Cancel</button>
          <button type="button" className="btn btn--primary" onClick={() => {
            setRepository(connection.repository_full_name);
            setToken("");
            setValidationErrors({});
            setChangedFields({ repository_full_name: true, token: true, connection: true });
            setConfirmChange(false);
            setEditing(true);
          }}>Continue</button>
        </>}>
        <p className="type-subtitle">You’ll be able to enter a different repository and access token. The current connection stays active until you connect successfully.</p>
      </Dialog>}
      {footer && <div className="mt-6 border-t border-line pt-4">{footer}</div>}
    </section>
  );
}
