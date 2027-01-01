import { useState } from "react";
import {
  SparklesIcon,
} from "@heroicons/react/24/outline";
import DeleteDocument from "./DeleteDocument.jsx";
import DocumentContent from "./DocumentContent.jsx";
import Drawer from "../../../util/Drawer.jsx";
import { LoaderStatus } from "../../../util/Loader.jsx";
import { downloadArtifactContent, useGetFilePreviewQuery } from "../../../features/systems/systemsApi.js";
import { getErrorMessage } from "../../../features/auth/authUtils.js";

const ICON = { strokeWidth: 1.75 };

export default function FilePreview({ file, onClose, onBack, onDelete }) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const { currentData: preview, isFetching, error, refetch } = useGetFilePreviewQuery(
    { systemId: file.systemId, artifactId: file.artifactId }, { skip: !file.artifactId },
  );
  const facts = file.preview?.sections?.length ?? 0;

  const download = async () => {
    setDownloading(true);
    setDownloadError("");
    try {
      const blob = await downloadArtifactContent({
        systemId: file.systemId,
        artifactId: file.artifactId,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = file.name;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      setDownloadError("Could not download this document. Try again.");
    } finally {
      setDownloading(false);
    }
  };

  return (
    <Drawer
      width={860}
      title={file.name}
      description={`${file.sourceType ?? "Project file"} · ${file.type} · ${file.size}`}
      onClose={onClose}
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onBack ?? onClose}>
            {onBack ? "Back to files" : "Close"}
          </button>
          {onDelete && <DeleteDocument file={file} onDeleted={onDelete} showLabel />}
          {file.artifactId && (
            <button type="button" className="btn btn--primary" disabled={downloading} onClick={download}>
              {downloading ? "Downloading…" : "Download original"}
            </button>
          )}
        </>
      }
    >
      <div className="space-y-5">
        {file.removalPending && <p role="status" className="hint">Removal pending. Review the updated Context to finish.</p>}
        {downloadError && <p role="alert" className="text-danger-700">{downloadError}</p>}
        {file.artifactId && <section aria-label="Document preview">
          {isFetching && !preview && <LoaderStatus title="Loading preview…" />}
          {error && <p role="alert" className="hint">
            {getErrorMessage(error, "Could not load the preview. You can download the original below.")}
            {error.status !== 400 && <> <button type="button" className="link" onClick={refetch}>Retry</button></>}
          </p>}
          {preview && <DocumentContent preview={preview} type={file.type} />}
        </section>}
        {!file.artifactId && <div className="rounded-ctl border border-ai-200 bg-ai-50 px-4 py-3">
          <p className="flex items-center gap-2 text-[13px] leading-5 font-semibold text-ai-700">
            <SparklesIcon
              className="h-4 w-4 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {facts} key facts extracted by AIAE into its knowledge graph
          </p>
          {file.summary && (
            <p className="type-subtitle mt-1">
              {file.summary}
            </p>
          )}
        </div>}

        {file.preview?.sections?.map((section, index) => (
          <section key={section.title}>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              {index + 1}. {section.title}
            </h3>
            <p className="type-subtitle mt-1.5">
              {section.body}
            </p>
          </section>
        ))}
      </div>
    </Drawer>
  );
}
