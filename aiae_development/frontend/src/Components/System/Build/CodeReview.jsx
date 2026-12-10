import { lazy, Suspense, useEffect } from "react";
import PageLoader from "../../../util/PageLoader";

const CodeEditor = lazy(() => import("../CodeEditor/CodeEditor"));

export default function CodeReview({ files, onClose, returnFocus }) {
  useEffect(() => {
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (event) => {
      if (event.key === "Escape" && !event.defaultPrevented) onClose();
      if (event.key !== "Tab") return;
      const panel = document.querySelector('[aria-label="Code review"][role="dialog"]');
      if (!panel) return;
      const controls = [...panel.querySelectorAll('button:not(:disabled), input, textarea, [tabindex="0"]')].filter((element) => element.getClientRects().length);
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
  }, [onClose, returnFocus]);
  return <Suspense fallback={<PageLoader label="Opening code editor…" />}><CodeEditor files={files} onClose={onClose} readOnly enableDiff /></Suspense>;
}
