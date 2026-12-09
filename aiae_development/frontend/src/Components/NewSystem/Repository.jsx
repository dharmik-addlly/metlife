import { useState } from "react";
import { ExclamationCircleIcon, ShareIcon } from "@heroicons/react/24/outline";
import { repositoryErrors, validateRepository } from "./repositoryErrors";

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
    <section aria-label="Code repository" className={embedded ? "" : "card px-6 py-6"}>
      {!formId && <div className="flex items-center gap-2">
        <ShareIcon className="h-5 w-5 text-primary" aria-hidden="true" />
        <h2 className="type-section-title">GitHub repository</h2>
        <span className="tag ml-auto" data-tone={connection?.connected ? "success" : undefined}>
          {connection?.connected ? "Connected" : "Not connected"}
        </span>
      </div>}

      {connection?.connected && (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <p className="min-w-0 flex-1 break-words text-[13px]">
            {connection.repository_full_name} · {connection.base_branch}
            {connection.base_sha && <span className="ml-2 font-mono">{connection.base_sha.slice(0, 8)}</span>}
          </p>
          {!editing && !disabled && (
            <button type="button" className="btn btn--secondary" onClick={() => {
              setRepository(connection.repository_full_name);
              setEditing(true);
            }}>
              Change repository
            </button>
          )}
        </div>
      )}

      {showForm && (disabled ? (
        <p className="hint mt-4">This workspace has GitHub token connections disabled.</p>
      ) : (
        <form id={formId} className={`space-y-4 ${formId ? "" : "mt-4"}`} onSubmit={connect} noValidate>
          {Object.keys(errors).length > 0 && <div role="alert" className="flex items-start gap-2 rounded-ctl border border-line bg-surface px-3 py-3 text-[13px]">
            <ExclamationCircleIcon className="mt-0.5 h-4 w-4 shrink-0 text-danger-700" aria-hidden="true" />
            <div><p className="font-semibold text-ink">Repository not connected</p>
              <p className="mt-1 text-ink-2">{errors.connection || "Review the highlighted fields and try again."}</p></div>
          </div>}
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
            <p id="repo-name-hint" className="hint mt-1.5">Include the GitHub user or organization name, followed by / and the repository name.</p>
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
              Use a token scoped to this repository. AIAE connects to the existing development branch.
            </p>
            <p id="repo-pat-error" className="mt-1 text-[13px] text-danger-700">{errors.token}</p>
          </div>
          {!formId && <button type="submit" className="btn btn--primary" disabled={authorizing}>
            {authorizing ? "Connecting…" : "Connect with PAT"}
          </button>}
        </form>
      ))}
      {footer && <div className="mt-6 border-t border-line pt-4">{footer}</div>}
    </section>
  );
}
