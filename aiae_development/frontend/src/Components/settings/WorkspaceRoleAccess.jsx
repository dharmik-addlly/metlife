import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowsPointingInIcon, ArrowsPointingOutIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { SettingsPanel } from "./SettingsPanel";
import { useExit } from "../../util/useExit";
import { ROLE_LABELS } from "../../features/systems/systemMappers.js";
import { lifecycleSections } from "../System/Lifecycle/navigation.js";
import { useUpdateRoleScreensMutation } from "../../features/systems/systemsApi";
import { getErrorMessage } from "../../features/auth/authUtils";
import { useGetWorkspaceQuery } from "../../features/auth/authApi";

const screenIds = lifecycleSections.flatMap(({ steps }) => steps.map(({ path }) => path));

export default function WorkspaceRoleAccess({ workspace }) {
  const [editing, setEditing] = useState(null);
  const [savedRole, setSavedRole] = useState("");
  const [updateScreens, { isLoading }] = useUpdateRoleScreensMutation();
  const { refetch, isError, isFetching } = useGetWorkspaceQuery();
  const selections = workspace.raw?.role_screens ?? {};
  const save = async (screens) => {
    await updateScreens({
      role: editing.role.id,
      workspace_id: workspace.raw.id,
      expected: editing.selected,
      screens,
    }).unwrap();
    setSavedRole(editing.role.label);
    setEditing(null);
  };

  if (isError) return <p role="alert" className="text-sm text-danger-700">Could not load role access.
    <button type="button" className="link ml-2" onClick={refetch}>Retry</button></p>;
  if (!workspace.raw?.id) return <p role="status" className="hint">Loading workspace roles…</p>;

  return <>
    <SettingsPanel title="Role access" description="Choose which lifecycle screens appear for each workspace role. Project assignments still govern editing and approval.">
      <ul className="divide-y divide-line px-5">
        {Object.entries(ROLE_LABELS).map(([id, label]) => {
          const selected = selections[id] ?? screenIds;
          return <li key={id} className="flex min-w-0 flex-wrap items-center justify-between gap-3 py-3.5">
            <div className="min-w-0">
              <h3 className="text-sm font-semibold text-ink">{label}</h3>
              <p className="mt-1 type-caption">{selected.length} of {screenIds.length} screens visible</p>
            </div>
            <button type="button" className="btn btn--secondary btn--sm" aria-label={`Edit screens for ${label}`}
              disabled={isFetching} onClick={(event) => {
                setSavedRole("");
                setEditing({ role: { id, label }, selected, opener: event.currentTarget });
              }}>Edit screens</button>
          </li>;
        })}
      </ul>
    </SettingsPanel>
    <p className="sr-only" role="status">{savedRole && `Screen visibility saved for ${savedRole}.`}</p>
    {editing && <RoleAccessEditor {...editing} saving={isLoading} onClose={() => setEditing(null)} onSave={save} />}
  </>;
}

const ICON = { strokeWidth: 1.75 };
const focusable = 'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

function RoleAccessEditor({ role, selected, onSave, onClose, opener, saving }) {
  const [error, setError] = useState("");
  const [draft, setDraft] = useState(() => new Set(selected));
  const [maximized, setMaximized] = useState(false);
  const [closing, close] = useExit(onClose);
  const requestClose = () => { if (!saving) close(); };
  const panel = useRef(null);
  const closeRef = useRef(requestClose);
  const original = new Set(selected);
  const changed = draft.size !== original.size || [...draft].some((id) => !original.has(id));

  useEffect(() => { closeRef.current = requestClose; });
  useEffect(() => {
    const previousOverflow = document.body.style.overflow;
    const previousFocus = opener ?? document.activeElement;
    document.body.style.overflow = "hidden";
    panel.current?.querySelector("input")?.focus({ preventScroll: true });
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeRef.current();
      }
      if (event.key === "Tab") {
        const controls = [...panel.current.querySelectorAll(focusable)].filter((element) => element.getClientRects().length);
        const first = controls[0], last = controls.at(-1);
        if (event.shiftKey && (document.activeElement === first || !panel.current.contains(document.activeElement))) {
          event.preventDefault(); last?.focus();
        } else if (!event.shiftKey && (document.activeElement === last || !panel.current.contains(document.activeElement))) {
          event.preventDefault(); first?.focus();
        }
      }
    };
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.body.style.overflow = previousOverflow;
      document.removeEventListener("keydown", onKey, true);
      if (previousFocus?.isConnected) previousFocus.focus({ preventScroll: true });
    };
  }, [opener]);

  const save = async () => {
    setError("");
    try {
      await onSave([...draft]);
    } catch (failure) {
      setError(getErrorMessage(failure, "Could not save the screens. Try again."));
    }
  };
  const toggle = (id) => setDraft((current) => {
    const next = new Set(current);
    if (next.has(id)) next.delete(id); else next.add(id);
    return next;
  });

  return createPortal(
    <div data-closing={closing || undefined} className="fixed inset-0 z-[70] grid place-items-center p-4">
      <div className="scrim absolute inset-0 bg-[rgb(16_24_40/0.44)]" onClick={requestClose} aria-hidden="true" />
      <section ref={panel} role="dialog" aria-modal="true" aria-labelledby="role-access-editor-title" aria-describedby="role-access-editor-description"
        className={`dialog-panel relative flex min-h-0 w-full flex-col overflow-hidden rounded-card border border-line bg-surface shadow-xl ${maximized
          ? "h-[calc(100dvh-2rem)] max-w-none" : "h-[min(90dvh,880px)] max-w-[760px]"}`}>
        <header className="flex shrink-0 items-start justify-between gap-3 border-b border-line px-5 py-4 sm:px-6">
          <div className="min-w-0">
            <h2 id="role-access-editor-title" className="type-section-title [overflow-wrap:anywhere]">{role.label} screen access</h2>
            <p id="role-access-editor-description" className="type-subtitle mt-1">Select the lifecycle screens visible to people with this workspace role.</p>
          </div>
          <div className="flex shrink-0 gap-1">
            <button type="button" className="icon-btn" aria-label={maximized ? "Restore dialog size" : "Maximize dialog"} aria-pressed={maximized}
              onClick={() => setMaximized((value) => !value)}>
              {maximized ? <ArrowsPointingInIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> : <ArrowsPointingOutIcon className="h-4 w-4" aria-hidden="true" {...ICON} />}
            </button>
            <button type="button" className="icon-btn" aria-label="Close screen access editor" disabled={saving} onClick={requestClose}>
              <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </button>
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">
          <div className="space-y-4">
            {lifecycleSections.map((group) => <fieldset disabled={saving} key={group.id} className="min-w-0 rounded-ctl border border-line px-4 pb-3 pt-2">
              <legend className="px-1 text-sm font-semibold text-ink">{group.label}</legend>
              <div className="space-y-1">
                {group.steps.map((screen) => <label key={screen.path} className="flex min-h-8 cursor-pointer items-start gap-2.5 py-1 text-ui text-ink">
                  <input type="checkbox" value={screen.path} checked={draft.has(screen.path)} onChange={() => toggle(screen.path)}
                    className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--primary)]" />
                  <span className="min-w-0 [overflow-wrap:anywhere]">{screen.label}</span>
                </label>)}
              </div>
            </fieldset>)}
          </div>
        </div>
        {error && <p role="alert" className="px-5 py-2 text-sm text-danger-700">{error}</p>}
        <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-panel px-5 py-3 sm:px-6">
          <p className="type-caption">{draft.size} of {screenIds.length} screens selected</p>
          <div className="flex gap-2">
            <button type="button" className="btn btn--secondary" disabled={saving} onClick={requestClose}>Cancel</button>
            <button type="button" className="btn btn--primary" disabled={!changed || closing || saving} onClick={save}>{saving ? "Saving…" : "Save changes"}</button>
          </div>
        </footer>
      </section>
    </div>, document.body,
  );
}
