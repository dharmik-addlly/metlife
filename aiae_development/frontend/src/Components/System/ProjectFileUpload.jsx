import { useSelector } from "react-redux";
import { isSignedOut } from "../../features/auth/sessionHint";
import { selectAuthUser } from "../../features/auth/authSlice";
import { useSystem } from "../../features/systems/useSystems";
import { canEditSection } from "../../features/context/reviewAuthority";
import { useLayoutEffect, useRef, useState } from "react";
import { feedbackEpoch, publishFeedback } from "../../features/notifications/workflowFeedback";
import { createUuid } from "../../util/createUuid";
import { ACCEPT_ATTR, screenFile } from "../../util/intake";
import { useGetSourceCategoriesQuery, useUploadArtifactMutation } from "../../features/systems/systemsApi";
import { inferSourceCategory, uploadCategoryOptions } from "../../features/systems/sourceCategories";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";

const MAX_PARALLEL_UPLOADS = 3;

export default function ProjectFileUpload({ systemId, systemVersionId, pickerRef, replacementRef, onUploaded, onQueueChange, categoryKeys, categoryChoice, readOnly = false }) {
  const user = useSelector(selectAuthUser);
  const { system } = useSystem(systemId);
  const allowed = !readOnly && canEditSection(system, user, "context_package");
  const [pending, setPending] = useState([]);
  const [uploadingIds, setUploadingIds] = useState([]);
  const inFlight = useRef(false);
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const categories = unwrapApi(categoryData) ?? [];
  const extensions = categoryKeys
    ? [...new Set(uploadCategoryOptions(categoryKeys, categories).flatMap((item) => item.allowed_extensions))]
    : null;
  const busy = uploadingIds.length > 0;

  useLayoutEffect(() => { onQueueChange?.(pending.length, busy); }, [busy, onQueueChange, pending.length]);

  const dismiss = (id) => setPending((items) => items.filter((item) => item.id !== id));

  const upload = async (sources, rejectedCount = 0) => {
    if (!allowed || inFlight.current || !sources.length) return;
    inFlight.current = true;
    const ownEpoch = feedbackEpoch();
    // A late upload response may arrive after logout, even after another sign-in.
    const stillSignedIn = () => ownEpoch === feedbackEpoch() && !isSignedOut();
    const completed = new Array(sources.length);
    let next = 0;
    let failed = rejectedCount;
    const uploadNext = async () => {
      while (next < sources.length && stillSignedIn()) {
        const index = next++;
        const source = sources[index];
        setUploadingIds((ids) => [...ids, source.id]);
        setPending((items) => items.map((item) => item.id === source.id ? { ...item, error: "" } : item));
        try {
          const response = await uploadArtifact({
            systemId,
            systemVersionId: source.versionId,
            file: source.file,
            sourceCategoryKey: source.category,
            replacesArtifactId: source.replacesArtifactId,
          }).unwrap();
          completed[index] = unwrapApi(response);
          dismiss(source.id);
        } catch (error) {
          failed += 1;
          const message = getErrorMessage(error, `Could not upload ${source.file.name}.`);
          setPending((items) => items.map((item) => item.id === source.id ? { ...item, error: message } : item));
        } finally {
          setUploadingIds((ids) => ids.filter((id) => id !== source.id));
        }
      }
    };
    try {
      const workers = Math.min(MAX_PARALLEL_UPLOADS, sources.length);
      await Promise.all(Array.from({ length: workers }, uploadNext));
      // Attach successful files in picker order, regardless of completion order.
      if (stillSignedIn()) completed.forEach((file) => onUploaded?.(file));
    } finally {
      inFlight.current = false;
      const uploaded = completed.filter(Boolean).length;
      publishFeedback({ category: "Documents", level: failed ? (uploaded ? "warning" : "error") : "success", title: failed ? (uploaded ? `${uploaded} files uploaded; ${failed} need attention.` : "Could not upload the documents. Retry the files marked below.") : uploaded === 1 ? "Document uploaded" : `${uploaded} documents uploaded` }, ownEpoch);
    }
  };

  const addDocuments = (event) => {
    const files = Array.from(event.target.files);
    event.target.value = "";
    if (!allowed || !files.length || inFlight.current) return;
    const replacement = replacementRef?.current;
    if (replacementRef) replacementRef.current = null;
    const keys = replacement?.categoryKey ? [replacement.categoryKey] : categoryChoice?.current ? [categoryChoice.current] : categoryKeys;
    const picked = files.map((file) => {
      const screening = screenFile(file, extensions ?? undefined);
      const category = keys
        ? uploadCategoryOptions(keys, categories, file.name)[0]?.category_key
        : inferSourceCategory(file.name, categories);
      const blocked = screening.reason || (!category ? "This file type is not supported for this document category." : "");
      return { id: createUuid(), file, category, blocked, replacesArtifactId: replacement?.id,
        versionId: systemVersionId ?? system.workingVersionId };
    });
    setPending((items) => [...items, ...picked]);
    void upload(picked.filter((source) => !source.blocked), picked.filter((source) => source.blocked).length);
  };

  return <>
    <input ref={pickerRef} type="file" multiple accept={extensions?.join(",") ?? ACCEPT_ATTR}
      hidden disabled={!allowed || busy} onChange={addDocuments} />
    {pending.length > 0 && <ul className="divide-y divide-line">
      {pending.map((source) => {
        const message = source.blocked || source.error;
        return <li key={source.id} className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 py-2.5">
          <div className="min-w-0 flex-1 basis-44">
            <p className="break-words text-sm font-medium text-ink">{source.file.name}</p>
            {message && <p role="alert" className="mt-1 text-sm text-danger-700">{message}</p>}
          </div>
          {message ? <div className="flex flex-wrap items-center gap-2">
            {source.error && <button type="button" className="btn btn--secondary btn--sm" disabled={busy}
              onClick={() => void upload([source])}>Retry<span className="sr-only"> {source.file.name}</span></button>}
            <button type="button" className="btn btn--ghost btn--sm" onClick={() => dismiss(source.id)}>
              Dismiss<span className="sr-only"> {source.file.name}</span>
            </button>
          </div> : <span className="hint" role="status">{uploadingIds.includes(source.id) ? "Uploading…" : "Queued"}</span>}
        </li>;
      })}
    </ul>}
  </>;
}
