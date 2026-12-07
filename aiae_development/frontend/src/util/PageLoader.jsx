import ContentLoader, { ContentLoadingBoundary, ContentLoadingSkeleton } from "./ContentLoader";

/** App bootstrap has no workspace yet; other waits remain inside the content page. */
export default function PageLoader({ fullscreen = false, label = "Loading…" }) {
  return <ContentLoadingBoundary page={!fullscreen} active
    className={fullscreen ? "fixed inset-0 z-50 bg-page" : "min-h-[40dvh]"}
    loader={<ContentLoader title={label} />}>
    {!fullscreen && <ContentLoadingSkeleton />}
  </ContentLoadingBoundary>;
}
