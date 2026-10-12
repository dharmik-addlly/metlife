import { useEffect, useRef, useState } from "react";
import { CheckIcon, ChevronDownIcon, ChevronRightIcon } from "@heroicons/react/24/outline";

// Heroicons ships a 1.5 stroke; the rest of the chrome is drawn at 1.75.
const ICON = { strokeWidth: 1.75 };

/** One row. Only danger is allowed to differ, and only in colour. */
const rowClass = (tone) =>
  `flex w-full items-center gap-2.5 rounded-ctl px-3 py-2 text-left text-sm transition-colors duration-150 ${
    tone === "danger" ? "text-danger-600 hover:bg-danger-50" : "text-ink-2 hover:bg-n-100 hover:text-ink"
  }`;

const rowInner = ({ icon: RowIcon, label }, selected) => (
  <>
    {RowIcon && <RowIcon className="h-[18px] w-[18px] shrink-0" aria-hidden="true" {...ICON} />}
    <span className="min-w-0 flex-1 truncate">{label}</span>
    {selected && (
      <CheckIcon className="h-4 w-4 shrink-0 text-primary" aria-label="Selected" {...ICON} />
    )}
  </>
);

/** A row that owns a second panel, opened to the right of the first. */
function DropdownSubmenu({ item, open, onToggle, selected }) {
  return (
    <div className="relative">
      <button
        type="button"
        role="menuitem"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={onToggle}
        className={`${rowClass(item.tone)} justify-between`}
      >
        {rowInner(item)}
        <ChevronRightIcon className="h-4 w-4 shrink-0 text-n-500" aria-hidden="true" {...ICON} />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute top-0 left-full ml-2 rounded-card border border-line bg-surface p-1.5 shadow-lg"
          style={{ width: item.submenuWidth ?? 224 }}
        >
          {item.submenu.map((child) => (
            <button
              key={child.id}
              type="button"
              role="menuitem"
              onClick={() => {
                child.onSelect?.();
                onToggle();
              }}
              className={rowClass(child.tone)}
            >
              {rowInner(child, child.id === selected)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Dropdown({
  label,
  icon,
  ariaLabel,
  items = [],
  align = "start",
  width = 224,
  large = false,
  primary = false,
  field = false,
  selected,
  className = "",
  panelClassName = "",
  footer,
}) {
  const [open, setOpen] = useState(false);
  const [submenu, setSubmenu] = useState(null);
  const rootRef = useRef(null);

  const close = () => {
    setOpen(false);
    setSubmenu(null);
  };

  useEffect(() => {
    if (!open) return undefined;

    const onPointerDown = (e) => {
      if (!rootRef.current?.contains(e.target)) close();
    };
    const onKey = (e) => {
      if (e.key === "Escape") close();
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const triggerClass = [
    "btn w-full justify-center",
    large ? "btn--lg" : "",
    field ? "border-line-input bg-surface px-3 font-normal text-ink hover:bg-n-50" : "",
    primary ? "border-primary bg-primary font-semibold text-on-solid hover:bg-primary-hover" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div ref={rootRef} className="relative inline-block text-left">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={ariaLabel ?? label}
        className={triggerClass}
      >
        {icon && <span className="shrink-0">{icon({ ...ICON })}</span>}
        {label && <span className="truncate">{label}</span>}
        <ChevronDownIcon className="h-4 w-4 shrink-0" aria-hidden="true" {...ICON} />
      </button>

      {open && (
        <div
          role="menu"
          className={`absolute mt-2 rounded-card border border-line bg-surface p-1.5 shadow-lg ${
            align === "end" ? "right-0" : "left-0"
          } ${panelClassName}`}
          style={{ width }}
        >
          {items.map((item) =>
            item.submenu ? (
              <DropdownSubmenu
                key={item.id}
                item={item}
                selected={selected}
                open={submenu === item.id}
                onToggle={() => setSubmenu((cur) => (cur === item.id ? null : item.id))}
              />
            ) : (
              <button
                key={item.id}
                type="button"
                role="menuitem"
                onClick={() => {
                  item.onSelect?.();
                  close();
                }}
                className={rowClass(item.tone)}
              >
                {rowInner(item, item.id === selected)}
              </button>
            ),
          )}

          {footer}
        </div>
      )}
    </div>
  );
}