import { useState } from "react";
import { ShareIcon } from "@heroicons/react/24/outline";

export default function Repository({
  connection,
  disabled,
  authorizing,
  onConnect,
  footer,
}) {
  const [repository, setRepository] = useState("");
  const [token, setToken] = useState("");
  const [editing, setEditing] = useState(false);
  const showForm = !connection?.connected || editing;

  const connect = async (event) => {
    event.preventDefault();
    const credential = token.trim();
    setToken("");
    if (await onConnect(repository.trim(), credential)) setEditing(false);
  };

  return (
    <section aria-label="Code repository" className="card px-6 py-6">
      <div className="flex items-center gap-2">
        <ShareIcon className="h-5 w-5 text-primary" aria-hidden="true" />
        <h2 className="text-[15px] font-semibold text-ink">GitHub repository</h2>
        <span className="tag ml-auto" data-tone={connection?.connected ? "success" : undefined}>
          {connection?.connected ? "Connected" : "Not connected"}
        </span>
      </div>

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
        <form className="mt-4 space-y-4" onSubmit={connect}>
          <div>
            <label className="label" htmlFor="repo-full-name">Repository</label>
            <input id="repo-full-name" required className="field mt-1.5" value={repository}
              placeholder="owner/repository" autoComplete="off" disabled={authorizing}
              onChange={(event) => setRepository(event.target.value)} />
          </div>
          <div>
            <label className="label" htmlFor="repo-pat">GitHub personal access token</label>
            <input id="repo-pat" type="password" required className="field mt-1.5"
              value={token} autoComplete="off" disabled={authorizing}
              onChange={(event) => setToken(event.target.value)} aria-describedby="repo-pat-hint" />
            <p id="repo-pat-hint" className="hint mt-1.5">
              Use a token scoped to this repository. AIAE connects to the existing development branch.
            </p>
          </div>
          <button type="submit" className="btn btn--primary" disabled={authorizing}>
            {authorizing ? "Connecting…" : "Connect with PAT"}
          </button>
        </form>
      ))}
      {footer && <div className="mt-6 border-t border-line pt-4">{footer}</div>}
    </section>
  );
}
