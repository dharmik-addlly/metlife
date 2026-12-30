import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { ArrowsPointingInIcon, ArrowsPointingOutIcon, XMarkIcon } from "@heroicons/react/24/outline";
import { SettingsPanel } from "./SettingsPanel";
import { useExit } from "../../util/useExit";
import { ROLE_LABELS } from "../../features/systems/systemMappers.js";
import { lifecycleModules, lifecycleSections } from "../../util/Common.js";

// This catalog and its example selections are presentation data, never authority.
// Backend-owned policies must replace these examples before access is enforced.
const groupLabels = {
  ...Object.fromEntries(lifecycleModules.map(({ id, label }) => [id, label])),
  "interactive-prototype": "Interactive preview",
  "synthetic-data": "Synthetic Data",
};

const groups = new Map();
for (const { steps } of lifecycleSections) {
  for (const { path, label } of steps) {
    const module = path.split("/")[0];
    if (!groups.has(module)) groups.set(module, { id: module, label: groupLabels[module], screens: [] });
    groups.get(module).screens.push(Object.freeze({ id: path, label }));
  }
}

const ROLE_ACCESS_GROUPS = Object.freeze([...groups.values()].map((group) =>
  Object.freeze({ ...group, screens: Object.freeze(group.screens) })));
const ROLE_ACCESS_SCREEN_IDS = Object.freeze(ROLE_ACCESS_GROUPS.flatMap(({ screens }) => screens.map(({ id }) => id)));
const ROLE_ACCESS_ROLES = Object.freeze(Object.entries(ROLE_LABELS).map(([id, label]) => Object.freeze({ id, label })));

const exampleModules = {
  business_owner: ["context", "requirements", "interactive-prototype", "test"],
  data_owner: ["context", "requirements", "data", "synthetic-data"],
  technical_owner: ["context", "requirements", "data", "design", "interactive-prototype", "plan", "build", "test"],
  qa_lead: ["requirements", "data", "design", "cases", "interactive-prototype", "synthetic-data", "build", "test"],
  reviewer: ["context", "requirements", "data", "design", "cases", "interactive-prototype", "synthetic-data", "plan", "test"],
  operations_owner: ["design", "plan", "build", "test"],
};

function createRoleAccessPreview() {
  return Object.fromEntries(ROLE_ACCESS_ROLES.map(({ id }) => [id,
    ROLE_ACCESS_SCREEN_IDS.filter((screen) => !exampleModules[id] || exampleModules[id].includes(screen.split("/")[0])),
  ]));
}

function updateRoleAccessPreview(preview, roleKey, selectedIds) {
  if (!Object.hasOwn(ROLE_LABELS, roleKey)) throw new Error("Unknown workspace role.");
  const selected = new Set(selectedIds);
  return { ...preview, [roleKey]: ROLE_ACCESS_SCREEN_IDS.filter((id) => selected.has(id)) };
}

export default function WorkspaceRoleAccess({ preview, onPreviewChange }) {
  const [editing, setEditing] = useState(null);
  const [savedRole, setSavedRole] = useState("");
  const selections = preview ?? createRoleAccessPreview();
  const save = (ids) => {
    onPreviewChange(updateRoleAccessPreview(selections, editing.role.id, ids));
    setSavedRole(editing.role.label);
    setEditing(null);
  };

  return <>
    <SettingsPanel title="Role access" description="Choose the screens people with each role can open."
      badges={<span className="tag" data-tone="info">Preview only</span>}>
      <p className="border-b border-line bg-n-25 px-5 py-3 text-ui text-ink-2">
        These are example selections. Changes stay in this Workspace settings session and do not change anyone’s access.
      </p>
      <ul className="divide-y divide-line px-5">
        {ROLE_ACCESS_ROLES.map((role) => <li key={role.id} className="flex min-w-0 flex-wrap items-center justify-between gap-3 py-3.5">
          <div className="min-w-0">
            <h3 className="text-sm font-semibold text-ink">{role.label}</h3>
            <p className="mt-1 type-caption">{selections[role.id].length} {selections[role.id].length === 1 ? "screen" : "screens"} selected</p>
          </div>
          <button type="button" className="btn btn--secondary btn--sm" aria-label={`Edit screens for ${role.label}`}
            onClick={(event) => setEditing({ role, opener: event.currentTarget })}>Edit screens</button>
        </li>)}
      </ul>
    </SettingsPanel>
    <p className="sr-only" role="status">{savedRole ? `${savedRole} preview updated. Actual workspace access is unchanged.` : ""}</p>
    {editing && <RoleAccessEditor role={editing.role} selected={selections[editing.role.id]} opener={editing.opener}
      onClose={() => setEditing(null)} onSave={save} />}
  </>;
}

const ICON = { strokeWidth: 1.75 };
const focusable = 'button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])';

function RoleAccessEditor({ role, selected, onSave, onClose, opener }) {
  const [draft, setDraft] = useState(() => new Set(selected));
  const [maximized, setMaximized] = useState(false);
  const [closing, requestClose] = useExit(onClose);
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
            <p id="role-access-editor-description" className="type-subtitle mt-1">Select screens for this preview. Actual workspace access will not change.</p>
          </div>
          <div className="flex shrink-0 gap-1">
            <button type="button" className="icon-btn" aria-label={maximized ? "Restore dialog size" : "Maximize dialog"} aria-pressed={maximized}
              onClick={() => setMaximized((value) => !value)}>
              {maximized ? <ArrowsPointingInIcon className="h-4 w-4" aria-hidden="true" {...ICON} /> : <ArrowsPointingOutIcon className="h-4 w-4" aria-hidden="true" {...ICON} />}
            </button>
            <button type="button" className="icon-btn" aria-label="Close screen access editor" onClick={requestClose}>
              <XMarkIcon className="h-5 w-5" aria-hidden="true" {...ICON} />
            </button>
          </div>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-5 sm:px-6">
          <div className="space-y-4">
            {ROLE_ACCESS_GROUPS.map((group) => <fieldset key={group.id} className="min-w-0 rounded-ctl border border-line px-4 pb-3 pt-2">
              <legend className="px-1 text-sm font-semibold text-ink">{group.label}</legend>
              <div className="space-y-1">
                {group.screens.map((screen) => <label key={screen.id} className="flex min-h-8 cursor-pointer items-start gap-2.5 py-1 text-ui text-ink">
                  <input type="checkbox" value={screen.id} checked={draft.has(screen.id)} onChange={() => toggle(screen.id)}
                    className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--primary)]" />
                  <span className="min-w-0 [overflow-wrap:anywhere]">{screen.label}</span>
                </label>)}
              </div>
            </fieldset>)}
          </div>
        </div>
        <footer className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-line bg-panel px-5 py-3 sm:px-6">
          <p className="type-caption">{draft.size} {draft.size === 1 ? "screen" : "screens"} selected · Preview only</p>
          <div className="flex gap-2">
            <button type="button" className="btn btn--secondary" onClick={requestClose}>Cancel</button>
            <button type="button" className="btn btn--primary" disabled={!changed || closing} onClick={() => onSave([...draft])}>Save preview</button>
          </div>
        </footer>
      </section>
    </div>, document.body,
  );
}
