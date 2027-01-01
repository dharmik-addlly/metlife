import { textError, MAX_TITLE_LENGTH } from "../../../../util/textValidation.js";
import { useState } from "react";
import { getErrorMessage } from "../../../../features/auth/authUtils.js";

const lines = (text) => text.split("\n").map((line) => line.trim()).filter(Boolean);
const oneLine = (text) => text.trim().replace(/[\r\n]+/g, " ");

export default function TestCaseEditor({ row, deleting, onSave, onCancel }) {
  const initial = {
    title: row.name,
    preconditions: lines(row.body.match(/^- \*\*Preconditions:\*\*\n([\s\S]*?)(?=^- \*\*Steps:\*\*)/m)?.[1] ?? "")
      .map((line) => line.replace(/^- /, "")).filter((line) => line !== "None recorded").join("\n"),
    steps: lines(row.body.match(/^- \*\*Steps:\*\*\n([\s\S]*?)(?=^- \*\*Expected result:\*\*)/m)?.[1] ?? "")
      .map((line) => line.replace(/^\d+[.)]\s+/, "")).join("\n"),
    expected_result: row.body.match(/^- \*\*Expected result:\*\* ([\s\S]+)$/m)?.[1].trim() ?? "",
  };
  const [fields, setFields] = useState(initial);
  const [classification, setClassification] = useState("");
  const proofEdited = ["steps", "preconditions", "expected_result"].some((key) => fields[key] !== initial[key]);
  const changeKind = proofEdited ? (classification || "behavior") : "wording";
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const changed = Object.keys(initial).some((key) => initial[key] !== fields[key]);
  const fieldErrors = {
    title: textError(fields.title, "Title", { max: MAX_TITLE_LENGTH }),
    preconditions: textError(fields.preconditions, "Preconditions", { required: false }),
    steps: textError(fields.steps, "Steps"),
    expected_result: textError(fields.expected_result, "Expected result"),
  };
  const validationError = Object.values(fieldErrors).find(Boolean);

  const submit = async (event) => {
    event.preventDefault();
    if (saving) return;
    if (!deleting && validationError) { setError(validationError); return; }
    setSaving(true);
    setError("");
    try {
      await onSave(row, deleting ? undefined : {
        title: oneLine(fields.title),
        change_kind: changeKind,
        preconditions: lines(fields.preconditions),
        steps: lines(fields.steps),
        expected_result: oneLine(fields.expected_result),
      });
    } catch (cause) {
      setError(getErrorMessage(cause, deleting ? "Could not delete this test case." : "Could not save this test case."));
    } finally {
      setSaving(false);
    }
  };

  return <form onSubmit={submit} className="space-y-4">
    {deleting ? <p className="text-sm leading-6">
      Remove <strong>{row.name}</strong> from the new version? The previous version stays in history.
    </p> : <>
      {proofEdited && <label className="block text-sm font-semibold">
        Scope of edit
        <select value={changeKind} onChange={(e) => setClassification(e.target.value)}>
          <option value="behavior">Changes what is tested · assign a new case ID</option>
          <option value="wording">Clarifies wording · keep the case ID</option>
        </select>
      </label>}
      <p className="hint">Save a new version for review. Later stages will use the revised cases after approval.</p>
      <label className="block text-sm font-semibold">
        Title
        <input className="field mt-1 w-full" value={fields.title} maxLength={240} required
          aria-invalid={Boolean(fieldErrors.title)} onChange={(event) => setFields({ ...fields, title: event.target.value })} />
        {fieldErrors.title && <p role="status" className="mt-1 text-ui font-normal text-danger-700">{fieldErrors.title}</p>}
      </label>
      {[
        ["preconditions", "Preconditions", false, 3],
        ["steps", "Steps", true, 6],
        ["expected_result", "Expected result", true, 3],
      ].map(([key, label, required, rows]) => <label key={key} className="block text-sm font-semibold">
        {label}{key !== "expected_result" && <span className="hint ml-2 font-normal">One per line</span>}
        <textarea maxLength={2000} className="field mt-1 w-full" value={fields[key]} required={required} rows={rows}
          aria-invalid={Boolean(fieldErrors[key])} onChange={(event) => setFields({ ...fields, [key]: event.target.value })} />
        {fieldErrors[key] && <p role="status" className="mt-1 text-ui font-normal text-danger-700">{fieldErrors[key]}</p>}
      </label>)}
    </>}
    {error && <p role="alert" className="text-sm text-danger-700">{error}</p>}
    <div className="flex justify-end gap-2 border-t border-line pt-3">
      <button type="button" className="btn btn--secondary" onClick={onCancel} disabled={saving}>Cancel</button>
      <button type="submit" className={`btn ${deleting ? "btn--danger" : "btn--primary"}`}
        disabled={saving || (!deleting && (!changed || Boolean(validationError)))}>
        {saving ? "Saving…" : deleting ? "Delete test case" : "Save changes"}
      </button>
    </div>
  </form>;
}
