import { textError, MAX_TITLE_LENGTH } from "../../../../util/textValidation.js";
import { useState } from "react";
import Dropdown from "../../../../util/Dropdown.jsx";
import { getErrorMessage } from "../../../../features/auth/authUtils.js";

import { requirementPriorities } from "./requirementPriorities.js";

const oneLine = (value) => value.trim().replace(/[\r\n]+/g, " ");

export default function RequirementEditor({ row, onSave, onCancel }) {
  const [fields, setFields] = useState({
    title: row.name, description: row.description, priority: row.priority, scenarios: row.scenarios,
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const set = (key, value) => setFields((current) => ({ ...current, [key]: value }));
  const patch = () => {
    const { title, description, priority, scenarios } = fields;
    return {
      title: oneLine(title),
      description: oneLine(description),
      priority,
      scenarios: scenarios.flatMap(({ scenario_id, given, when, then }, index) => {
        const previous = row.scenarios[index];
        if (given === previous.given && when === previous.when && then === previous.then) return [];
        return [{ scenario_id, given: oneLine(given), when: oneLine(when), then: oneLine(then) }];
      }),
    };
  };
  const changed = fields.title !== row.name || fields.description !== row.description ||
    fields.priority !== row.priority || patch().scenarios.length > 0;
  const validationError = textError(fields.title, "Title", { max: MAX_TITLE_LENGTH }) || textError(fields.description, "Description") ||
    fields.scenarios.flatMap((scenario) => ["given", "when", "then"].map((key) => textError(scenario[key], key))).find(Boolean);
  const submit = async (event) => {
    event.preventDefault();
    if (saving || !changed) return;
    if (validationError) { setError(validationError); return; }
    setSaving(true);
    setError("");
    try {
      await onSave(row, patch());
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not save this requirement."));
    } finally {
      setSaving(false);
    }
  };
  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="hint">Save this edit to the working draft. Submit the draft when your changes are ready for review.</p>
      <label className="block text-sm font-semibold">
        Title
        <input type="text" className="field mt-1 w-full" value={fields.title} maxLength={240} required
          onChange={(event) => set("title", event.target.value)} />
      </label>
      <label className="block text-sm font-semibold">
        Priority
        <div className="mt-1"><Dropdown field full ariaLabel="Priority" selected={fields.priority}
          label={requirementPriorities[fields.priority]?.label ?? fields.priority}
          items={Object.entries(requirementPriorities).map(([key, { label }]) => ({
            id: key, label, onSelect: () => set("priority", key),
          }))} /></div>
      </label>
      <label className="block text-sm font-semibold">
        Description
        <textarea className="field mt-1 w-full" rows={4} value={fields.description} maxLength={2000} required
          onChange={(event) => set("description", event.target.value)} />
      </label>
      {fields.scenarios.length > 0 && <fieldset className="space-y-2">
        <legend className="text-sm font-semibold">Acceptance criteria</legend>
        {fields.scenarios.map((scenario, index) => (
          <details key={scenario.scenario_id} className="rounded-ctl border border-line p-3">
            <summary className="cursor-pointer text-sm font-medium">{scenario.title}</summary>
            {["given", "when", "then"].map((key) => (
              <label key={key} className="mt-3 block text-sm font-medium capitalize">
                {key}
                <textarea rows={2} className="field mt-1 w-full" required maxLength={2000} value={scenario[key]}
                  onChange={(event) => set("scenarios", fields.scenarios.map((item, itemIndex) =>
                    itemIndex === index ? { ...item, [key]: event.target.value } : item))} />
              </label>
            ))}
          </details>
        ))}
      </fieldset>}
      {validationError && <p role="status" className="text-ui text-danger-700">{validationError}</p>}
      {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
      <div className="flex flex-wrap justify-end gap-2 border-t border-line pt-3">
        <button className="btn btn--secondary" type="button" disabled={saving} onClick={onCancel}>Cancel</button>
        <button className="btn btn--primary" type="submit" disabled={saving || !changed || Boolean(validationError)}>
          {saving ? "Saving…" : "Save to working draft"}
        </button>
      </div>
    </form>
  );
}
