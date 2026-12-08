import { StopIcon } from "@heroicons/react/24/outline";
import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton } from "./ContentLoader";
import { formatElapsed } from "./useElapsed";
export { default as Spinner } from "./Spinner";

/** Compatibility entry point: existing data loaders share the approved design. */
export function LoaderStatus({ title, subtitle, percent, action = null }) {
  return <ContentLoader title={title} message={subtitle} processing={Number.isFinite(percent)} percent={percent} action={action} />;
}

export function AgentPanel({ agent, onStop, elapsed, className = "" }) {
  const detail = [agent.desc, elapsed !== undefined && formatElapsed(elapsed)].filter(Boolean).join(" · ");
  return <div className={className}><ContentLoader title={agent.title} message={detail} processing
    action={onStop && <StopButton onStop={onStop} />} /></div>;
}

export function StopButton({ onStop }) {
  return <button type="button" onClick={onStop} className="btn btn--sm btn--secondary">
    <StopIcon className="h-3 w-3" aria-hidden="true" strokeWidth={1.75} /> Stop
  </button>;
}

/** Older stage views use the same content-only overlay as live lifecycle views. */
export default function Loader({ title, subtitle, detail, onStop, agent, percent, className = "" }) {
  return <ContentLoadingBoundary page active className={`min-h-[320px] ${className}`}
    loader={<ContentLoader title={title} message={subtitle ?? detail ?? agent?.desc} processing
      percent={percent} action={onStop && <StopButton onStop={onStop} />} />}>
    <ContentLoadingSkeleton />
  </ContentLoadingBoundary>;
}
