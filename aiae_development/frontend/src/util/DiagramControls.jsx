import {
  ArrowsPointingOutIcon,
  MagnifyingGlassMinusIcon,
  MagnifyingGlassPlusIcon,
} from "@heroicons/react/24/outline";
import { useReactFlow, useViewportStore } from "@xyflow/react";

const ICON = { strokeWidth: 1.75 };

export default function DiagramControls({ padding = 0.12 }) {
  const { zoomIn, zoomOut, fitView } = useReactFlow();
  const zoom = useViewportStore((state) => state.transform[2]);

  return (
    <div className="diagram-controls">
      <span className="diagram-zoom">{Math.round(zoom * 100)}%</span>

      <button
        type="button"
        onClick={() => zoomOut({ duration: 180 })}
        aria-label="Zoom out"
        title="Zoom out"
      >
        <MagnifyingGlassMinusIcon className="h-3.5 w-3.5" {...ICON} />
      </button>

      <button
        type="button"
        onClick={() => zoomIn({ duration: 180 })}
        aria-label="Zoom in"
        title="Zoom in"
      >
        <MagnifyingGlassPlusIcon className="h-3.5 w-3.5" {...ICON} />
      </button>

      <button
        type="button"
        onClick={() => fitView({ padding, duration: 240 })}
        aria-label="Fit diagram to view"
        title="Fit to view"
      >
        <ArrowsPointingOutIcon className="h-3.5 w-3.5" {...ICON} />
      </button>
    </div>
  );
}
