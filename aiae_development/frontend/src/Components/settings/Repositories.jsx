import { useState } from "react";
import { Link } from "react-router-dom";
import { PencilSquareIcon, ShareIcon } from "@heroicons/react/24/outline";
import Dialog from "../../util/Dialog";
import EmptyState from "../../util/EmptyState";
import { FormField, SettingsPanel } from "./SettingsPanel";

const ICON = { strokeWidth: 1.75 };

export default function Repositories({ connection, onConnectionChange }) {
  const [editing, setEditing] = useState(false);

  if (!connection) {
    return (
      <EmptyState
        icon={ShareIcon}
        title="No repository connected"
        description="Connect a source control repository to let AIAE propose changes for code review. Each system keeps its own repository."
      />
    );
  }

  const repositories = connection.repositories ?? [];

  return (
    <div className="max-w-[620px]">
      <SettingsPanel
        title={connection.provider}
        icon={<ShareIcon className="h-5 w-5" />}
        badges={
          connection.connectionNote && (
            <span className="tag shrink-0">
              <span
                aria-hidden="true"
                className="h-1.5 w-1.5 rounded-full bg-n-500"
              />
              {connection.connectionNote}
            </span>
          )
        }
        actions={
          <button
            type="button"
            className="btn btn--secondary"
            onClick={() => setEditing(true)}
          >
            <PencilSquareIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Edit defaults
          </button>
        }
      >
        <div className="space-y-4 px-5 py-4">
          <p className="text-[13px] leading-5 text-ink-3">
            Organisation{" "}
            <span className="font-semibold text-ink-2">
              {connection.organisation}
            </span>{" "}
            · area{" "}
            <span className="font-semibold text-ink-2">{connection.area}</span>
          </p>

          {connection.note && (
            <p className="max-w-[560px] text-[13px] leading-5 text-ink-2">
              {connection.note}
            </p>
          )}

          <div>
            <h3 className="text-[13px] leading-5 font-semibold text-ink">
              Repositories used by systems here
            </h3>

            {repositories.length === 0 ? (
              <p className="mt-3 text-[13px] leading-5 text-ink-3">
                No repositories connected yet. A repository appears here once a
                system in this workspace links one.
              </p>
            ) : (
              <ul className="mt-2.5 overflow-hidden rounded-ctl border border-line">
                {repositories.map((repo) => (
                  <li
                    key={repo.id}
                    className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5 last:border-0 hover:bg-blue-25"
                  >
                    <code className="text-[13px] text-ink-2">{repo.slug}</code>
                    <Link
                      to="/systems"
                      className="link text-[13px] font-medium"
                    >
                      {repo.systemName}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </SettingsPanel>

      {editing && (
        <ConnectionDialog
          connection={connection}
          onClose={() => setEditing(false)}
          onSave={(patch) => {
            onConnectionChange({ ...connection, ...patch });
            setEditing(false);
          }}
        />
      )}
    </div>
  );
}

/** Where AIAE looks for repositories, and the area new systems are created in. */
function ConnectionDialog({ connection, onClose, onSave }) {
  const [form, setForm] = useState({
    organisation: connection.organisation ?? "",
    area: connection.area ?? "",
  });
  const invalid = !form.organisation.trim() || !form.area.trim();

  return (
    <Dialog
      title="Edit repository defaults"
      description="New systems in this workspace start from these values."
      onClose={onClose}
      footer={
        <>
          <button
            type="button"
            className="btn btn--secondary"
            onClick={onClose}
          >
            Cancel
          </button>
          <button
            type="button"
            className="btn btn--primary"
            disabled={invalid}
            onClick={() => onSave(form)}
          >
            Save changes
          </button>
        </>
      }
    >
      <div className="space-y-4">
        <FormField id="repo-organisation" label="Organisation">
          <input
            id="repo-organisation"
            className="field"
            value={form.organisation}
            onChange={(e) =>
              setForm((f) => ({ ...f, organisation: e.target.value }))
            }
            autoFocus
          />
        </FormField>

        <FormField id="repo-area" label="Area">
          <input
            id="repo-area"
            className="field"
            value={form.area}
            onChange={(e) => setForm((f) => ({ ...f, area: e.target.value }))}
          />
        </FormField>

        <p className="hint">
          Repositories already linked to a system keep their own settings.
        </p>
      </div>
    </Dialog>
  );
}
