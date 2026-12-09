import { useEffect, useState } from "react";
import Dropdown from "../../util/Dropdown";
import { createUuid } from "../../util/createUuid";
import { ACCEPT_ATTR, reasonOf, sourceFromUpload, statusOf } from "../../util/intake";
import { IntakeStatus } from "./Intake/SourceIntake";
import { useGetSourceCategoriesQuery, useUploadArtifactMutation } from "../../features/systems/systemsApi";
import { inferSourceCategory, uploadCategoryOptions } from "../../features/systems/sourceCategories";
import { getErrorMessage, unwrapApi } from "../../features/auth/authUtils";

export default function ProjectFileUpload({ systemId, systemVersionId, pickerRef, onUploaded, onQueueChange, categoryKeys }) {
  const [pending, setPending] = useState([]);
  const [uploadingId, setUploadingId] = useState(null);
  const [uploadArtifact] = useUploadArtifactMutation();
  const { data: categoryData } = useGetSourceCategoriesQuery();
  const categories = unwrapApi(categoryData) ?? [];
  const extensions = categoryKeys
    ? [...new Set(uploadCategoryOptions(categoryKeys, categories).flatMap((item) => item.allowed_extensions))]
    : null;
  const busy = Boolean(uploadingId);

  useEffect(() => { onQueueChange?.(pending.length, busy); }, [busy, onQueueChange, pending.length]);

  const addDocuments = (event) => {
    const picked = Array.from(event.target.files, (file) => ({
      ...sourceFromUpload(file, "", extensions ?? undefined),
      file,
      id: createUuid(),
    }));
    event.target.value = "";
    setPending((current) => [...current, ...picked]);
  };

  const removePending = (id) => {
    setPending((current) => current.filter((item) => item.id !== id));
  };

  const markError = (id, error) => {
    setPending((current) => current.map((item) => item.id === id ? { ...item, error } : item));
  };

  const ready = pending.flatMap((source) => {
    if (statusOf(source) !== "needs-permission") return [];
    const options = categoryKeys ? uploadCategoryOptions(categoryKeys, categories, source.name) : [];
    const category = categoryKeys
      ? options.find(({ category_key }) => category_key === source.category)?.category_key ?? options[0]?.category_key
      : inferSourceCategory(source.name, categories);
    return category ? [{ ...source, category }] : [];
  });

  const confirmUpload = async (sources) => {
    if (busy || !sources.length) return;
    try {
      for (const source of sources) {
        setUploadingId(source.id);
        markError(source.id, "");
        try {
          const response = await uploadArtifact({
            systemId,
            systemVersionId,
            file: source.file,
            sourceCategoryKey: source.category,
          }).unwrap();
          removePending(source.id);
          onUploaded?.(unwrapApi(response));
        } catch (error) {
          markError(source.id, getErrorMessage(error, `Could not upload ${source.name}.`));
        }
      }
    } finally {
      setUploadingId(null);
    }
  };

  return <>
    <input ref={pickerRef} type="file" multiple accept={extensions?.join(",") ?? ACCEPT_ATTR}
      hidden onChange={addDocuments} />
    {pending.length > 0 && <div className="my-2">
      <ul className="divide-y divide-line">
        {pending.map((source) => {
          const canUpload = statusOf(source) === "needs-permission";
          const options = categoryKeys && canUpload ? uploadCategoryOptions(categoryKeys, categories, source.name) : [];
          const selected = ready.find(({ id }) => id === source.id);
          return <li key={source.id} className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2 py-2.5">
            <div className="min-w-0 flex-1 basis-44">
              <p className="break-words text-sm font-medium text-ink">{source.name}</p>
              {source.error ? <p role="alert" className="mt-1 text-sm text-danger-700">{source.error}</p>
                : !canUpload ? <p className="hint mt-1">{reasonOf(source)}</p>
                  : !selected ? <p className="hint mt-1">This file format is not accepted for this category.</p>
                    : !categoryKeys ? <p className="hint mt-1">{reasonOf(source)}</p> : null}
              {options.length > 1 && <div className="mt-2 max-w-xs">
                <label htmlFor={`source-type-${source.id}`} className="text-xs font-medium text-ink-2">Document type</label>
                <div className="mt-1">
                  <Dropdown id={`source-type-${source.id}`} field full disabled={busy}
                    ariaLabel={`Document type for ${source.name}`} selected={selected?.category}
                    label={options.find((item) => item.category_key === selected?.category)?.label
                      ?? selected?.category?.replaceAll("_", " ") ?? "Document type"}
                    items={options.map(({ category_key, label }) => ({ id: category_key,
                      label: label ?? category_key.replaceAll("_", " "),
                      onSelect: () => setPending((current) => current.map((item) => item.id === source.id
                        ? { ...item, category: category_key } : item)),
                    }))} />
                </div>
              </div>}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {uploadingId === source.id ? <span className="hint" role="status">Uploading…</span>
                : categoryKeys && selected ? <span className="hint">{source.error ? "Not uploaded" : "Ready to upload"}</span> : <IntakeStatus source={source} />}
              <button type="button" className="btn btn--secondary btn--sm" disabled={busy} onClick={() => removePending(source.id)}>
                Remove<span className="sr-only"> {source.name}</span>
              </button>
              {!categoryKeys && selected && <button type="button" className="btn btn--primary btn--sm" disabled={busy}
                onClick={() => confirmUpload([selected])}>Confirm and upload</button>}
            </div>
          </li>;
        })}
      </ul>
      {categoryKeys && ready.length > 0 && <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line py-2">
        <p className="hint">Only upload files you can use for this project.</p>
        <button type="button" className="btn btn--primary btn--sm" disabled={busy} onClick={() => confirmUpload(ready)}>
          {busy ? "Uploading…" : `Confirm and upload ${ready.length} ${ready.length === 1 ? "file" : "files"}`}
        </button>
      </div>}
    </div>}
  </>;
}
