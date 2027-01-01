import { lazy, Suspense, useEffect, useEffectEvent } from "react";
import PageLoader from "../../../../util/PageLoader.jsx";

const CodeEditor = lazy(() => import("./CodeEditor/CodeEditor.jsx"));

export default function CodeReview({ files, onClose, returnFocus, systemId }) {
  const close = useEffectEvent(onClose);
  useEffect(() => {
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event) => {
      if (document.querySelector("[data-dropdown-menu]")) return;
      if (event.key === "Escape" && !event.defaultPrevented) close();
      if (event.key !== "Tab") return;
      const panel = document.querySelector('[aria-label="Code review"][role="dialog"]');
      if (!panel) return;
      const controls = [...panel.querySelectorAll('button:not(:disabled), input, textarea, select:not(:disabled), a[href], summary, [tabindex="0"]')].filter((element) => element.getClientRects().length);
      const first = controls[0];
      const last = controls.at(-1);
      if (!panel.contains(document.activeElement) || (event.shiftKey && document.activeElement === first)) {
        event.preventDefault();
        (event.shiftKey ? last : first)?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = overflow;
      document.removeEventListener("keydown", onKey);
      returnFocus?.focus();
    };
  }, [returnFocus]);
  return <Suspense fallback={<PageLoader label="Opening code editor…" />}><CodeEditor key={systemId} systemId={systemId} files={files} onClose={onClose} /></Suspense>;
}
