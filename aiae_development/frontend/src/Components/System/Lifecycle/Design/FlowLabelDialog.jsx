import { useState } from "react";
import Dialog from "../../../../util/Dialog.jsx";
import { getErrorMessage } from "../../../../features/auth/authUtils.js";
import { useEditFlowLabelMutation } from "../Shared/state/contextApi.js";

export default function FlowLabelDialog({ value, artifactId, systemId, onClose }) {
  const choices = [
    ...value.steps.map(s => [s.step_id, s.name]),
    ...(value.workflows ?? []).map((w, i) => [`workflow-${i}`, w.label]),
  ];
  const saved = Object.fromEntries(choices.map(([id, name]) => [id, value.display_labels?.[id] ?? name]));
  const [key, setKey] = useState(choices[0][0]);
  const [expected, setExpected] = useState(saved[key]);
  const [label, setLabel] = useState(expected);
  const [edit, { isLoading, error }] = useEditFlowLabelMutation();
  const save = async event => {
    event.preventDefault();
    try {
      await edit({ systemId, artifactId, key, expected, label: label.trim() }).unwrap();
      onClose();
    } catch { /* The mutation error is shown below the input. */ }
  };
  return <Dialog title="Rename diagram label" onClose={onClose} fit>
    <form className="space-y-4" onSubmit={save}>
      <label className="block">Diagram item
        <select className="field w-full" value={key} onChange={event => {
          setKey(event.target.value); setExpected(saved[event.target.value]); setLabel(saved[event.target.value]);
        }}>{choices.map(([id]) => <option key={id} value={id}>{saved[id]} · {id}</option>)}</select>
      </label>
      <label className="block">Display label
        <input className="field w-full" value={label} onChange={event => setLabel(event.target.value)} maxLength={160} required />
      </label>
      {error && <p role="alert">{getErrorMessage(error, "Could not save the diagram label.")}</p>}
      <button className="btn btn--primary" disabled={isLoading || !label.trim() || label.trim() === expected}>Save label</button>
    </form>
  </Dialog>;
}
