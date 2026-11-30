import {
  ArrowRightIcon,
  CheckBadgeIcon,
  DocumentIcon,
  SparklesIcon,
} from "@heroicons/react/24/outline";
import Drawer from "../../util/Drawer";

const ICON = { strokeWidth: 1.75 };

export default function FilePreview({ file, onClose, onViewUnderstanding }) {
  const facts = file.preview?.sections?.length ?? 0;

  return (
    <Drawer
      width={560}
      title={file.name}
      description="Original source document · Uploaded for discovery"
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
            Ingested &amp; verified
          </span>
        </div>
      }
      footer={
        <>
          <button type="button" className="btn btn--secondary" onClick={onClose}>
            Close
          </button>
          {onViewUnderstanding && (
            <button
              type="button"
              className="btn btn--primary"
              onClick={onViewUnderstanding}
            >
              View in Understanding
              <ArrowRightIcon
                className="h-4 w-4 shrink-0"
                aria-hidden="true"
                {...ICON}
              />
            </button>
          )}
        </>
      }
    >
      <div className="space-y-5">
        <div className="rounded-ctl border border-ai-200 bg-ai-50 px-4 py-3">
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
        </div>

        <dl className="grid grid-cols-1 gap-x-4 gap-y-3 rounded-ctl border border-line px-4 py-3 sm:grid-cols-3">
          <Fact label="Source type" value={file.sourceType ?? file.type} />
          <Fact label="File size" value={file.size} />
          <Fact label="Ingestion status" value="Parsed · Read-only" />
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
