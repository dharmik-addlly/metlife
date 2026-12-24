import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  MagnifyingGlassIcon,
  ArrowPathIcon,
  FunnelIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "./Dropdown";

const ICON = { strokeWidth: 1.75 };

// A select accepts plain labels or { id, label } for stored values such as "Yes".
const optionId = (option) => option?.id ?? option;

/** Search boxes and custom fields take the full row; selects share one. */
function isWide(field) {
  return field.wide ?? field.type !== "select";
}

/** One control inside the panel. Rendered by field type, so a panel can mix
    a search box and several dropdowns without the caller caring. */
function Field({ field, value, onChange }) {
  const labelId = `filter-${field.key}`;
  const selected = value ?? optionId(field.options?.[0]);
  const current = field.options?.find((option) => optionId(option) === selected);

  return (
    <div>
      <label
        htmlFor={labelId}
        className="block text-[13px] leading-5 font-medium text-ink-2"
      >
        {field.label}
      </label>

      <div className="mt-1.5">
        {field.type === "search" ? (
          <div className="relative">
            <MagnifyingGlassIcon
              className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-ink-3"
              aria-hidden="true"
              {...ICON}
            />
            <input
              id={labelId}
              type="search"
              className="field pl-9"
              placeholder={field.placeholder}
              value={value ?? ""}
              onChange={(e) => onChange(field.key, e.target.value)}
            />
          </div>
        ) : field.type === "select" ? (
          <Dropdown
            id={labelId}
            label={current?.label ?? selected}
            ariaLabel={field.label}
            field
            full
            width={260}
            selected={selected}
            items={field.options.map((o) => ({
              id: optionId(o),
              label: o.label ?? o,
              wrapLabel: true,
              onSelect: () => onChange(field.key, optionId(o)),
            }))}
          />
        ) : field.render ? (
          field.render({ value, onChange: (v) => onChange(field.key, v) })
        ) : null}
      </div>
    </div>
  );
}

/**
 * Filter — a trigger that opens a panel of filter fields.
 *
 * Built for lists that need more filters than fit in a toolbar. The caller
 * declares the fields and owns the state; this only draws them and reports
 * changes.
 *
 *   const fields = [
 *     { key: "q",  type: "search", label: "Search queries", placeholder: "Search queries…" },
 *     { key: "cat", type: "select", label: "Select category", options: ["All", "Email", "WhatsApp"] },
 *   ];
 *
 *   <FilterBar
 *     fields={fields}
 *     value={{ q: "", cat: "All" }}
 *     onChange={(key, next) => setValue((v) => ({ ...v, [key]: next }))}
 *     onClear={() => setValue({ q: "", cat: "All" })}
 *   />
 *
 * Field types: "search" (text input) and "select" (our Dropdown). Anything
 * else is drawn by passing `render({ value, onChange })`.
 *
 * A field counts as active when its value differs from `defaultValue`
 * (defaults to the first option for a select, "" for a search), which drives
 * the badge on the trigger.
 */
export default function FilterBar({
  fields,
  value,
  onChange,
  onClear,
  label = "Filter",
  align = "end",
  width = 300,
}) {
  const [open, setOpen] = useState(false);
  // Resolved on open, so the panel always fits the viewport on both axes.
  const [anchor, setAnchor] = useState(null);
  const rootRef = useRef(null);
  const triggerRef = useRef(null);
  const panelRef = useRef(null);
  const defaultFor = (field) =>
    field.defaultValue ?? (field.type === "select" ? optionId(field.options?.[0]) : "");

  const activeCount = fields.filter((f) => {
    const current = value[f.key];
    return current !== undefined && current !== "" && current !== defaultFor(f);
  }).length;

  // The panel is portalled to the body and pinned to the viewport, so a card
  // with `overflow-hidden` cannot clip it. Placed before paint, so it never
  // flashes on the wrong side.
  useLayoutEffect(() => {
    if (!open) return undefined;

    const place = () => {
      const trigger = triggerRef.current?.getBoundingClientRect();
      if (!trigger) return;

      const gap = 12;
      const margin = 8;
      const below = window.innerHeight - trigger.bottom - gap - margin;
      const above = trigger.top - gap - margin;

      // Stay below the trigger so the panel reads as attached to it; flip only
      // when below genuinely cannot fit it.
      const natural = panelRef.current?.offsetHeight ?? 0;
      const opensUp = below < natural && above > below;
      const room = opensUp ? above : below;
      const maxHeight = Math.max(200, Math.min(room, 560));
      const height = Math.min(natural, maxHeight);

      const panelWidth = Math.min(width, window.innerWidth - margin * 2);
      const preferred = align === "end" ? trigger.right - panelWidth : trigger.left;
      const left = Math.min(
        Math.max(preferred, margin),
        Math.max(margin, window.innerWidth - panelWidth - margin),
      );

      setAnchor({
        left,
        maxHeight,
        top: opensUp ? trigger.top - gap - height : trigger.bottom + gap,
      });
    };

    place();

    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);

    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  }, [open, align, width]);

  const positioned = Boolean(anchor);
  useEffect(() => {
    if (open && positioned) panelRef.current?.querySelector("input, button[aria-haspopup='menu']")?.focus();
  }, [open, positioned]);

  const closePanel = () => {
    setOpen(false);
    triggerRef.current?.focus();
  };

  // Leave Escape to a nested dropdown until its menu has closed.
  useEffect(() => {
    if (!open) return undefined;

    const onPointerDown = (e) => {
      if (
        rootRef.current?.contains(e.target) ||
        panelRef.current?.contains(e.target)
      )
        return;
      // Dropdown menus are portalled too, so selecting an option is a click on
      // this panel in spirit even though it lands outside it in the DOM.
      if (e.target.closest?.("[data-dropdown-menu]")) return;
      setOpen(false);
    };
    const onKey = (e) => {
      if (e.key === "Escape" && !e.target.closest?.("[data-dropdown-menu]")) closePanel();
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="relative inline-block text-left">
      <button
        ref={triggerRef}
        type="button"
        onClick={() => {
          setAnchor(null);
          setOpen((v) => !v);
        }}
        aria-haspopup="dialog"
        aria-expanded={open}
        className="btn btn--secondary gap-2"
      >
        <FunnelIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
        {label}
        {activeCount > 0 && (
          <span className="grid h-5 min-w-5 place-items-center rounded-full bg-primary px-1 text-[11px] leading-none font-bold text-on-solid">
            {activeCount}
          </span>
        )}
      </button>

      {open &&
        createPortal(
          <div
            ref={panelRef}
            role="dialog"
            aria-label={label}
            className="z-[75] overflow-y-auto overscroll-contain rounded-card border border-line bg-surface p-4 shadow-lg"
            style={{
              position: "fixed",
              top: anchor?.top ?? 0,
              left: anchor?.left ?? 0,
              width,
              maxWidth: "calc(100vw - 16px)",
              maxHeight: anchor?.maxHeight ?? "min(70dvh, 560px)",
              // Measured on first paint; hidden until the anchor is known.
              visibility: anchor ? "visible" : "hidden",
            }}
          >
            <div className="mb-3 flex items-center justify-between gap-3">
              <span className="text-[13px] leading-5 font-semibold text-ink">
                {label}
              </span>
              <button
                type="button"
                onClick={closePanel}
                aria-label="Close filters"
                className="icon-btn -mr-1.5 -my-1"
              >
                <XMarkIcon className="h-4 w-4" aria-hidden="true" {...ICON} />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3">
              {fields.map((field) => (
                <div
                  key={field.key}
                  className={isWide(field) ? "col-span-2" : undefined}
                >
                  <Field
                    field={field}
                    value={value[field.key]}
                    onChange={onChange}
                  />
                </div>
              ))}
            </div>

            {onClear && (
              <button
                type="button"
                onClick={onClear}
                disabled={activeCount === 0}
                className="btn btn--secondary btn--sm mt-3.5 w-full"
              >
                <ArrowPathIcon
                  className="h-4 w-4 shrink-0"
                  aria-hidden="true"
                  {...ICON}
                />
                Reset
              </button>
            )}
          </div>,
          document.body,
        )}
    </div>
  );
}
