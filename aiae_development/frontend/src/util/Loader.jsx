import ContentLoader from "./ContentLoader";
export { default as Spinner } from "./Spinner";

/** Compatibility entry point: existing data loaders share the approved design. */
export function LoaderStatus({ title, subtitle, percent, action = null }) {
  return <ContentLoader title={title} message={subtitle} processing={Number.isFinite(percent)} percent={percent} action={action} />;
}
