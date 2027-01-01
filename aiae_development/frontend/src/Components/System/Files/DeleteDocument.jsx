import { useRef, useState } from "react";
import { TrashIcon } from "@heroicons/react/24/outline";
import { useDeleteArtifactMutation } from "../../../features/systems/systemsApi.js";
import { getErrorMessage, unwrapApi } from "../../../features/auth/authUtils.js";
import { feedbackEpoch, publishFeedback } from "../../../features/notifications/workflowFeedback.js";
import Dialog from "../../../util/Dialog.jsx";

export default function DeleteDocument({ file, disabled, onDeleted, showLabel = false }) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState("");
  const [remove, { isLoading }] = useDeleteArtifactMutation();
  const trigger = useRef(null);
  const active = useRef(false);
  if (!file.artifactId || file.superseded || file.isAttachment || file.removalPending) return null;

  const close = () => {
    if (active.current) return;
    setConfirming(false);
    trigger.current?.focus();
  };
  const confirm = async () => {
    if (active.current) return;
    active.current = true;
    setError("");
    const epoch = feedbackEpoch();
    try {
      const result = unwrapApi(await remove({ systemId: file.systemId, artifactId: file.artifactId }).unwrap());
      setConfirming(false);
      publishFeedback({
        category: "Documents",
        level: "success",
        title: result.context_refresh_run_id
          ? "Removal requested. Approve the updated Context to finish."
          : "Document deleted from the project.",
      }, epoch);
      onDeleted?.();
    } catch (cause) {
      setError(getErrorMessage(cause, "Could not delete this document. Try again."));
    } finally {
      active.current = false;
    }
  };

  return <>
    <button ref={trigger} type="button" aria-label={`Delete ${file.name}`} title="Delete from project"
      className={showLabel
        ? "inline-flex min-h-9 items-center gap-1.5 rounded-ctl px-2 text-[13px] font-medium text-danger-700 hover:bg-danger-50 disabled:opacity-50"
        : "icon-btn text-danger-700 hover:bg-danger-50"}
      disabled={disabled || isLoading} onClick={() => { setError(""); setConfirming(true); }}>
      <TrashIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
      {showLabel && "Delete"}
    </button>
    {confirming && <Dialog title="Delete from project?" onClose={close} fit footer={<>
      <button type="button" className="btn btn--secondary" disabled={isLoading} onClick={close}>Cancel</button>
      <button type="button" className="btn btn--danger" disabled={isLoading} onClick={confirm}>
        {isLoading ? "Deleting…" : "Delete from project"}
      </button>
    </>}>
      <p className="font-medium text-ink [overflow-wrap:anywhere]">{file.name}</p>
      <p className="mt-3 text-sm leading-6 text-ink-2">This removes the document from project inputs. If approved Context uses this file, the removal takes effect after the updated Context is approved.</p>
      {error && <p className="mt-3 text-sm text-danger-700" role="alert">{error}</p>}
    </Dialog>}
  </>;
}
