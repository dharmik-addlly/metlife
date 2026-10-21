/** A slim bar that keeps moving, for a wait with no steps to count. */
function SlideBar({ className = "" }) {
  return (
    <div
      aria-hidden="true"
      className={`loader-bar loader-bar--primary loader-bar--indeterminate ${className}`}
    >
      <div className="loader-bar__fill" />
    </div>
  );
}

/** A ring around a dot that breathes, in the theme's primary colour. */
function Orb({ size = 44 }) {
  return (
    <span
      aria-hidden="true"
      className="orb"
      style={{
        "--orb-size": `${size}px`,
        "--orb-accent": "var(--primary)",
        "--orb-track": "var(--blue-100)",
      }}
    >
      <span className="orb__ring" />
      <span className="orb__dot" />
    </span>
  );
}

/**
 * Waiting for a page to arrive. This is the app loading, not AIAE working, so
 * it stays plain: no bot, and nothing that suggests the AI is doing anything.
 *
 * `fullscreen` is for the whole app on first load: the orb on the page ground,
 * dead centre, under a slim bar. Without it, the orb sits in the middle of the
 * space the page is about to fill.
 */
export default function PageLoader({ fullscreen = false, label = "Loading" }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={
        fullscreen
          ? "fixed inset-0 z-50 grid place-items-center bg-page"
          : "relative grid min-h-[40dvh] place-items-center"
      }
    >
      {fullscreen && <SlideBar className="absolute inset-x-0 top-0" />}
      <Orb />
      <span className="sr-only">{label}</span>
    </div>
  );
}
