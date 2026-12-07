import { useState } from "react";
import { createUuid } from "../../util/createUuid";
import { ACCEPT_ATTR, reasonOf, sourceFromUpload, statusOf } from "../../util/intake";
import { IntakeStatus } from "./Intake/SourceIntake";
import {
  useGetSourceCategoriesQuery,
  useUploadArtifactMutation,
} from "../../features/systems/systemsApi";
import { inferSourceCategory } from "../../features/systems/sourceCategories";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";

export default function ProjectFileUpload({ systemId, pickerRef, onUploaded }) {
  const [pending, setPending] = useState([]);
  const [uploadingId, setUploadingId] = useState(null);
  const [uploadError, setUploadError] = useState("");
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const categories = unwrapApi(categoryData) ?? [];

  const addDocuments = (event) => {
    const picked = Array.from(event.target.files, (file) => ({
      ...sourceFromUpload(file),
      file,
      id: createUuid(),
    }));
    event.target.value = "";
    setPending((current) => [...current, ...picked]);
  };

  const removePending = (id) => {
    setPending((current) => current.filter((item) => item.id !== id));
  };

  const confirmUpload = async (source) => {
    const category = inferSourceCategory(source.name, categories);
    setUploadError("");
    if (!category) {
      setUploadError(`No source category accepts ${source.name}.`);
      return;
    }
    setUploadingId(source.id);
    try {
      const response = await uploadArtifact({
        systemId,
        file: source.file,
        sourceCategoryKey: category,
      }).unwrap();
      removePending(source.id);
      onUploaded?.(unwrapApi(response));
    } catch (requestError) {
      setUploadError(getErrorMessage(requestError, `Could not upload ${source.name}.`));
    } finally {
      setUploadingId(null);
    }
  };

  return (
    <>
      <input
        ref={pickerRef}
        type="file"
        multiple
        accept={ACCEPT_ATTR}
        className="sr-only"
        onChange={addDocuments}
        aria-label="Add documents"
        tabIndex={-1}
      />
      {uploadError && <p role="alert" className="mt-3 text-[13px] text-danger-700">{uploadError}</p>}
      {pending.map((source) => (
        <div key={source.id} className="mt-3 rounded-ctl border border-line p-3">
          <p className="break-words text-[13px] font-semibold text-ink">{source.name}</p>
          <div className="mt-2"><IntakeStatus source={source} /></div>
          <p className="hint mt-2">{reasonOf(source)}</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" className="btn btn--secondary btn--sm" disabled={uploadingId === source.id} onClick={() => removePending(source.id)}>
              Remove
            </button>
            {statusOf(source) === "needs-permission" && (
              <button type="button" className="btn btn--primary btn--sm" disabled={Boolean(uploadingId)} onClick={() => confirmUpload(source)}>
                {uploadingId === source.id ? "Uploading…" : "Confirm and upload"}
              </button>
            )}
          </div>
        </div>
      ))}
    </>
  );
}
