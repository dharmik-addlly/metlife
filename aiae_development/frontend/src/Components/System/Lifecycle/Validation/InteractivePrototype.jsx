import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowTopRightOnSquareIcon, ArrowsPointingInIcon, ArrowsPointingOutIcon } from "@heroicons/react/24/outline";
import { RequestChangesIcon } from "../Shared/RequestChangesButton.jsx";
import axiosClient from "../../../../app/api/axiosClient.js";
import Dropdown from "../../../../util/Dropdown.jsx";
import LifecycleActions from "../Shared/LifecycleActions.jsx";
import { openPrototypeWindow } from "./prototypeWindow.js";

export function PrototypeFeedbackActions({ screen, screens = [], onRequest, placement = "bottom" }) {
  const otherScreens = screens.filter((item) => item.screen_id !== screen?.screen_id);
  return <Dropdown
    icon={() => <RequestChangesIcon />}
    label="Request changes" className="btn--secondary" align="end" placement={placement} width={296}
    searchable={screens.length > 6} searchPlaceholder="Find a screen" items={[
      ...(screen ? [{
        id: "screen", label: "This screen", detail: `${screen.screen_id} · ${screen.title}`, onSelect: () => onRequest(screen),
      }, { id: "appearance", label: "Appearance only", detail: "Colors, type and spacing here",
        onSelect: () => onRequest(screen, "appearance_only"),
      }] : []),
      ...(otherScreens.length > 0 ? [
        ...(screen ? [{ id: "div-screens", divider: true }] : []),
        ...otherScreens.map((item) => ({
          id: `screen-${item.screen_id}`,
          label: item.title,
          detail: item.screen_id,
          onSelect: () => onRequest(item),
        })),
      ] : []),
      { id: "div-prototype", divider: true },
      { id: "prototype", label: "Entire prototype", detail: "Apply your own design", onSelect: () => onRequest() },
    ]} />;
}

export default function PrototypeReview({
  systemId, artifact, bundle, preview, screenId, expanded, onToggleExpanded, onScreenChange, onRequest,
}) {
  const dialog = useRef(null);
  const expandButton = useRef(null);
  const frame = useRef(null);
  const [visibleId, setVisibleId] = useState(null);
  const screens = bundle.plan?.screens ?? [];
  const screen = screens.find((item) => item.screen_id === visibleId);
  const requested = screens.find((item) => item.screen_id === screenId);
  const previewId = `prototype-preview-${artifact.artifact_id}`;
  const screenPickerId = `${previewId}-screen`;
  const ExpandIcon = expanded ? ArrowsPointingInIcon : ArrowsPointingOutIcon;
  const expandLabel = expanded ? "Exit preview" : "Expand preview";

  const postNavigate = (id) => {
    frame.current?.contentWindow?.postMessage({ type: "prototype-navigate", screen_id: id }, "*");
  };

  const selectScreen = (id) => {
    setVisibleId(id);
    onScreenChange?.({ artifactId: artifact.artifact_id, screenId: id });
    postNavigate(id);
  };

  useEffect(() => {
    const receive = (event) => {
      if (event.source === frame.current?.contentWindow && event.data?.type === "prototype-screen-changed") {
        setVisibleId(event.data.screen_id);
        onScreenChange?.({ artifactId: artifact.artifact_id, screenId: event.data.screen_id });
      }
    };
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [artifact.artifact_id, onScreenChange]);

  useEffect(() => {
    if (requested) postNavigate(requested.screen_id);
  }, [requested]);

  // Promote the existing preview to the browser's top layer without reloading the iframe.
  useLayoutEffect(() => {
    const element = dialog.current;
    const modal = element.matches(":modal");
    if (expanded && !modal) {
      element.removeAttribute("open");
      element.showModal();
      expandButton.current?.focus({ preventScroll: true });
    } else if (!expanded) {
      if (modal) element.close();
      element.setAttribute("open", "");
      if (modal) expandButton.current?.focus({ preventScroll: true });
    }
  }, [expanded]);

  return (
    <dialog ref={dialog} aria-label="Prototype preview" onCancel={(event) => {
      event.preventDefault();
      if (expanded) onToggleExpanded();
    }} className={`m-0 min-w-0 flex-col overflow-hidden p-0 open:flex ${expanded
      ? "fixed inset-3 h-auto max-h-none w-auto max-w-none rounded-card border border-line bg-surface shadow-xl backdrop:bg-black/40 sm:inset-8"
      : "relative min-h-80 w-full flex-1 border-0 bg-transparent"}`}>
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-line bg-panel px-4 py-2.5 sm:px-5">
        {screens.length > 0 && (
          <div className="flex min-w-0 max-w-full items-center gap-2.5">
            <label htmlFor={screenPickerId} className="shrink-0 text-sm font-medium text-ink-2">Screen</label>
            <div className="w-56 min-w-0 max-w-full">
              <Dropdown id={screenPickerId} field full ariaLabel="Screen"
                label={screen?.title ?? requested?.title ?? "Select a screen"}
                selected={screen?.screen_id ?? requested?.screen_id}
                items={screens.map((item) => ({ id: item.screen_id, label: item.title,
                  onSelect: () => selectScreen(item.screen_id) }))} />
            </div>
          </div>
        )}
        <div className="ml-auto flex max-w-full flex-wrap items-center justify-end gap-1.5">
          {expanded && onRequest && <PrototypeFeedbackActions screen={screen ?? requested} screens={screens} onRequest={onRequest} />}
          <a className="btn btn--secondary" download="index.html"
            href={axiosClient.getUri({ url: `/systems/${systemId}/prototypes/${artifact.artifact_id}/download` })}>
            Download HTML
          </a>
          <LifecycleActions />
          <div className="flex shrink-0 items-center gap-1 border-l border-line pl-1.5">
            <button ref={expandButton} type="button" className={expanded ? "btn btn--secondary h-10 gap-1.5 px-2.5 sm:px-3" : "icon-btn h-10 w-10"} aria-expanded={expanded}
              aria-label={expandLabel} title={expandLabel} aria-controls={previewId} onClick={onToggleExpanded}>
              <ExpandIcon className="h-4 w-4" aria-hidden="true" />
              {expanded && <span aria-hidden="true">Exit<span className="hidden sm:inline"> preview</span></span>}
            </button>
            <button type="button" onClick={() => openPrototypeWindow(preview,
              screen?.screen_id ?? requested?.screen_id, bundle.plan?.title)}
              aria-label="Open in new tab" title="Open in new tab" className="icon-btn h-10 w-10">
              <ArrowTopRightOnSquareIcon className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
      <iframe ref={frame} id={previewId} title="Interactive prototype" sandbox="allow-scripts allow-forms"
        className="block min-h-0 w-full flex-1 bg-surface"
        srcDoc={preview} onLoad={() => {
          if (requested) postNavigate(requested.screen_id);
          frame.current?.contentWindow?.postMessage({ type: "prototype-current-screen" }, "*");
        }} />
    </dialog>
  );
}
