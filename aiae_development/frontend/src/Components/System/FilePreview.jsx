import { useState } from "react";
import {
  CheckBadgeIcon,
  DocumentIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";
import { LoaderStatus } from "../../util/Loader";
import { downloadArtifactContent, useGetFilePreviewQuery } from "../../features/systems/systemsApi";
import { getErrorMessage } from "../../features/auth/authUtils";

const ICON = { strokeWidth: 1.75 };

export default function FilePreview({ file, onClose, onBack }) {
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
      width={760}
      title={file.name}
      description={`${file.sourceType ?? "Project file"} · ${file.type} · ${file.size}`}
      onClose={onClose}
      header={
        <div className="flex flex-wrap items-center gap-2">
          <span className="tag">
            <DocumentIcon
              className="h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            Uploaded input
          </span>
          <span className="tag">
            {file.type} · {file.size}
          </span>
          <span className="tag" data-tone="success">
            <CheckBadgeIcon
              className="h-3.5 w-3.5 shrink-0"
              aria-hidden="true"
              {...ICON}
            />
            {file.artifactId ? "Stored document" : "Ingested & verified"}
          </span>
        </div>
      }
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onBack ?? onClose}>
            {onBack ? "Back to files" : "Close"}
          </button>
          {file.artifactId && (
            <button type="button" className="btn btn--primary" disabled={downloading} onClick={download}>
              {downloading ? "Downloading…" : "Download original"}
            </button>
          )}
        </>
      }
    >
      <div className="space-y-5">
        {downloadError && <p role="alert" className="text-danger-700">{downloadError}</p>}
        {file.artifactId && <section aria-label="Document preview">
          <h3 className="mb-3 text-sm font-semibold">Document preview</h3>
          {isFetching && !preview && <LoaderStatus title="Loading preview…" />}
          {error && <p role="alert" className="hint">
            {getErrorMessage(error, "Could not load the preview. You can download the original below.")}
            {error.status !== 400 && <> <button type="button" className="link" onClick={refetch}>Retry</button></>}
          </p>}
          {preview && (preview.text.trim()
            ? <pre className="max-w-full whitespace-pre-wrap break-words rounded-ctl border border-line bg-n-25 p-4 font-sans text-sm leading-7 text-ink">{preview.text}</pre>
            : <p className="hint">This file has no readable text. Download the original to see the document.</p>)}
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
            <p className="mt-1 text-[13px] leading-5 text-ink-2">
              {file.summary}
            </p>
          )}
        </div>}

        <dl className="grid grid-cols-1 gap-x-4 gap-y-3 rounded-ctl border border-line px-4 py-3 sm:grid-cols-3">
          <Fact label="Source type" value={file.sourceType ?? file.type} />
          <Fact label="File size" value={file.size} />
          <Fact label="Ingestion status" value={file.artifactId
            ? (file.extractionStatus ?? "Stored").replaceAll("_", " ")
            : "Parsed · Read-only"} />
        </dl>

        {file.preview?.sections?.map((section, index) => (
          <section key={section.title}>
            <h3 className="text-[14px] leading-5 font-semibold text-ink">
              {index + 1}. {section.title}
            </h3>
            <p className="mt-1.5 text-[13px] leading-5 text-ink-2">
              {section.body}
            </p>
          </section>
        ))}
      </div>
    </Drawer>
  );
}

function Fact({ label, value }) {
  return (
    <div className="min-w-0">
      <dt className="eyebrow">{label}</dt>
      <dd className="mt-1 truncate text-[13px] leading-5 font-semibold text-ink">
        {value}
      </dd>
    </div>
  );
}
