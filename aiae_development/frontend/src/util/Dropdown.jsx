import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  CheckIcon,
  ChevronDownIcon,
  ChevronRightIcon,
  MagnifyingGlassIcon,
} from "@heroicons/react/24/outline";

// Heroicons ships a 1.5 stroke; the rest of the chrome is drawn at 1.75.
const ICON = { strokeWidth: 1.75 };

/** A long menu scrolls inside itself rather than running off the screen. */
const MAX_HEIGHT = 320;
const MIN_HEIGHT = 120;

/** One row. Only danger is allowed to differ, and only in colour. */
const rowClass = (tone, selected) =>
  `flex w-full items-center gap-2.5 rounded-ctl px-3 py-2 text-left text-sm transition-colors duration-150 ${
    tone === "danger"
      ? "text-danger-600 hover:bg-danger-50"
      : selected
        ? "bg-blue-25 font-semibold text-ink hover:bg-blue-50"
        : "text-ink-2 hover:bg-n-100 hover:text-ink"
  }`;

/** A short region or type marker standing in for an icon. */
const badgeClass =
  "grid h-[18px] w-[18px] shrink-0 place-items-center rounded-[4px] bg-primary text-[10px] leading-none font-semibold text-on-solid";

const rowInner = ({ icon: RowIcon, badge, label, detail, wrapLabel }, selected) => (
  <>
    {badge && (
      <span aria-hidden="true" className={badgeClass}>
        {badge}
      </span>
    )}
    {RowIcon && (
      <RowIcon
        className="h-[18px] w-[18px] shrink-0"
        aria-hidden="true"
        {...ICON}
      />
    )}
    <span className="min-w-0 flex-1">
      <span className={wrapLabel ? "block whitespace-normal wrap-anywhere" : "block truncate"}>{label}</span>
      {/* A second line, for options that need to say what they are right now —
          a system's lifecycle module, or where a link takes you. */}
      {detail && (
        <span className="mt-px block truncate text-xs leading-4 font-normal text-ink-3">
          {detail}
        </span>
      )}
    </span>
    {selected && (
      <CheckIcon
        className="h-4 w-4 shrink-0 text-primary-ink"
        aria-label="Selected"
        {...ICON}
      />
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
        className={`${rowClass(item.tone, selected)} justify-between`}
      >
        {rowInner(item)}
        <ChevronRightIcon
          className="h-4 w-4 shrink-0 text-n-500"
          aria-hidden="true"
          {...ICON}
        />
      </button>

      {open && (
        <div
          role="menu"
          className="absolute top-0 left-full z-50 ml-2 rounded-card border border-line bg-surface p-1.5 shadow-lg"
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
              className={rowClass(child.tone, child.id === selected)}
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
  id,
  label,
  icon,
  ariaLabel,
  ariaDescribedBy,
  items = [],
  align = "start",
  /** "bottom" opens under the trigger, "top" above it — for triggers that sit
      at the very bottom of a panel, where opening down would escape the card. */
  placement = "bottom",
  width = 224,
  maxHeight: heightLimit = MAX_HEIGHT,
  large = false,
  primary = false,
  field = false,
  /** Stretches to its container — used inside panels rather than toolbars. */
  full = false,
  disabled = false,
  /** An icon-only trigger: no label, no chevron, and it does not stretch to a
      container it does not have. `ariaLabel` is then the only name it has. */
  iconOnly = false,
  selected,
  className = "",
  panelClassName = "",
  header,
  footer,
  searchable = false,
  searchPlaceholder = "Search options",
  emptySearchText = "No matching options.",
  /** Notified after the state flips, with the root node. */
  onOpenChange,
  open: controlledOpen,
}) {
  const [internalOpen, setInternalOpen] = useState(false);
  const [search, setSearch] = useState("");
  const searchRef = useRef(null);
  const words = search.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
  const visibleItems = !searchable || !words.length ? items : items.filter((item) => {
    const text = [item.label, item.detail, item.searchText].filter((value) => typeof value === "string").join(" ")
      .normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLocaleLowerCase();
    return !item.divider && words.every((word) => text.includes(word));
  });
  const open = controlledOpen ?? internalOpen;
  const [submenu, setSubmenu] = useState(null);
  const [anchor, setAnchor] = useState(null);
  const positioned = anchor !== null;
  const rootRef = useRef(null);
  const panelRef = useRef(null);
  const [portalRoot, setPortalRoot] = useState(null);
  const attachRoot = useCallback((element) => {
    rootRef.current = element;
    setPortalRoot(element?.closest("dialog") ?? null);
  }, []);
  const setOpen = useCallback((next) => {
    if (next) setSearch("");
    setInternalOpen(next);
    onOpenChange?.(next, rootRef.current);
  }, [onOpenChange]);

  // Pin the portal to the viewport. Keep it inside a modal's top layer when applicable.
  // Placing it before paint keeps it from flashing at the wrong spot.
  useLayoutEffect(() => {
    if (!open) return undefined;

    const place = () => {
      const trigger = rootRef.current?.getBoundingClientRect();
      if (!trigger) return;

      const gap = 8;
      const margin = 8;
      const below = window.innerHeight - trigger.bottom - gap - margin;
      const above = trigger.top - gap - margin;

      // A long list scrolls inside the menu instead of running off the screen:
      // it never grows past the room on its side, nor past MAX_HEIGHT.
      const natural = panelRef.current?.offsetHeight ?? 0;
      const opensUp = placement === "top" || (below < natural && above > below);
      const room = opensUp ? above : below;
      const maxHeight = Math.max(MIN_HEIGHT, Math.min(room, heightLimit));
      const height = Math.min(natural, maxHeight);

      const menuWidth = full ? trigger.width : width;
      const preferred =
        align === "end" ? trigger.right - menuWidth : trigger.left;
      const left = Math.min(
        Math.max(preferred, margin),
        Math.max(margin, window.innerWidth - menuWidth - margin),
      );

      setAnchor({
        left,
        width: menuWidth,
        maxHeight,
        up: opensUp,
        top: opensUp ? trigger.top - gap - height : trigger.bottom + gap,
      });
    };

    place();

    // Follow the trigger if the page scrolls or the viewport changes.
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    const observer = new ResizeObserver(place);
    if (panelRef.current) observer.observe(panelRef.current);

    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
      observer.disconnect();
    };
  }, [open, align, full, placement, width, heightLimit]);

  const close = useCallback(() => {
    setOpen(false);
    setAnchor(null);
    setSubmenu(null);
  }, [setOpen]);

  const toggle = () => {
    const next = !open;
    if (!next) setAnchor(null);
    setOpen(next);
  };

  useEffect(() => {
    if (!open) return undefined;

    const onPointerDown = (e) => {
      // The menu lives in a portal, so it is checked separately from the trigger.
      if (
        !rootRef.current?.contains(e.target) &&
        !panelRef.current?.contains(e.target)
      )
        close();
    };
    const onKey = (e) => {
      if (e.key === "Escape") {
        if (rootRef.current?.closest("dialog:modal")) e.preventDefault();
        close();
        rootRef.current?.querySelector("button")?.focus();
      }
    };

    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKey);

    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, close]);

  useEffect(() => {
    if (open && positioned) {
      const menu = panelRef.current;
      (searchable ? searchRef.current : (menu?.querySelector('[aria-checked="true"]:not(:disabled)')
        ?? menu?.querySelector('[role^="menuitem"]:not(:disabled)')))?.focus();
    }
  }, [open, positioned, searchable]);

  const focusItem = (last = false) => {
    const options = panelRef.current?.querySelectorAll('[role^="menuitem"]:not(:disabled)');
    (last ? options?.[options.length - 1] : options?.[0])?.focus();
  };

  const navigateMenu = (event) => {
    if (event.key === "Tab") {
      const scope = portalRoot?.matches(":modal") ? portalRoot : document;
      const controls = [...scope.querySelectorAll('button, a[href], input, select, textarea, iframe, [tabindex]')]
        .filter((node) => node.tabIndex >= 0 && !node.disabled && node.getClientRects().length
          && !node.closest('[data-dropdown-menu], [inert]'));
      const index = controls.indexOf(rootRef.current?.querySelector("button"));
      const next = controls[index + (event.shiftKey ? -1 : 1)];
      close();
      if (next) { event.preventDefault(); next.focus(); }
      return;
    }
    if (searchable && event.target === searchRef.current) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        focusItem(event.key === "ArrowUp");
      } else if (event.key === "Enter") {
        event.preventDefault();
        panelRef.current?.querySelector('[role^="menuitem"]:not(:disabled)')?.click();
      }
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    const options = [...panelRef.current.querySelectorAll('[role^="menuitem"]:not(:disabled)')];
    const index = options.indexOf(document.activeElement);
    const next = event.key === "Home" ? 0 : event.key === "End" ? options.length - 1
      : (index + (event.key === "ArrowDown" ? 1 : -1) + options.length) % options.length;
    event.preventDefault();
    options[next]?.focus();
  };

  const triggerClass = [
    iconOnly ? "btn" : "btn w-full",
    large ? "btn--lg" : "",
    // A field reads as a select, so its label sits left and the chevron right
    // with even space between them. Everywhere else it is a button, and the
    // label stays centred.
    field
      ? "justify-between border-line-input bg-surface px-3 font-normal text-ink hover:bg-n-50"
      : "justify-center",
    primary
      ? "border-primary bg-primary font-semibold text-on-solid hover:bg-primary-hover"
      : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div
      ref={attachRoot}
      className={
        full
          ? "relative block w-full text-left"
          : "relative inline-block text-left"
      }
    >
      <button
        id={id}
        type="button"
        disabled={disabled}
        onClick={toggle}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            if (open) focusItem(event.key === "ArrowUp");
            else setOpen(true);
          }
        }}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={ariaLabel ?? label}
        aria-describedby={ariaDescribedBy}
        className={triggerClass}
      >
        {icon && <span className="shrink-0">{icon({ ...ICON })}</span>}
        {label && (
          // A field lays out like a select: icon left, label left, chevron right.
          <span
            className={field ? "min-w-0 flex-1 truncate text-left" : "truncate"}
          >
            {label}
          </span>
        )}
        {!iconOnly && (
          <ChevronDownIcon
            className="h-4 w-4 shrink-0"
            aria-hidden="true"
            {...ICON}
          />
        )}
      </button>

      {open &&
        createPortal(
          <div
            ref={panelRef}
            role="menu"
            aria-label={ariaLabel ?? (typeof label === "string" ? label : undefined)}
            onKeyDown={navigateMenu}
            // Marks the menu as portalled, so a host with a click-away handler
            // (FilterBar) does not treat a click on an option as a click away.
            data-dropdown-menu=""
            className={`z-[80] overflow-y-auto overscroll-contain rounded-card border border-line bg-surface p-1.5 shadow-lg ${panelClassName}`}
            style={{
              position: "fixed",
              top: anchor?.top ?? 0,
              left: anchor?.left ?? 0,
              // A full-width menu matches its trigger but grows to fit a long
              // option, so nothing is cut off mid-word.
              minWidth: anchor?.width ?? width,
              width: full ? "max-content" : (anchor?.width ?? width),
              maxWidth: full ? `calc(100vw - ${anchor?.left ?? 8}px - 16px)` : "calc(100vw - 16px)",
              maxHeight: anchor?.maxHeight,
              // The menu grows out of the edge it opened from.
              transformOrigin: `${anchor?.up ? "bottom" : "top"} ${
                align === "end" ? "right" : "left"
              }`,
              // Measured on first paint; hidden until the anchor is known so it
              // never flashes in the corner.
              visibility: anchor ? "visible" : "hidden",
            }}
          >
            {header}
            {searchable && <div role="none" className="sticky -top-1.5 z-10 -mx-1.5 -mt-1.5 mb-1.5 border-b border-line bg-surface p-2">
              <div className="flex items-center gap-2 rounded-ctl border border-line-input bg-surface px-2.5 focus-within:border-primary">
                <MagnifyingGlassIcon className="size-4 shrink-0 text-ink-3" aria-hidden="true" />
                <input ref={searchRef} type="search" autoComplete="off" aria-label={searchPlaceholder}
                  placeholder={searchPlaceholder} value={search} onChange={(event) => setSearch(event.target.value)}
                  className="h-9 min-w-0 flex-1 bg-transparent text-ui text-ink outline-none placeholder:text-ink-3" />
              </div>
            </div>}
            {searchable && !visibleItems.length && <p role="status" className="px-3 py-4 text-ui text-ink-2">{emptySearchText}</p>}
            {visibleItems.map((item) =>
              item.divider ? (
                <div
                  key={item.id}
                  role="separator"
                  className="my-1.5 border-t border-line"
                />
              ) : item.submenu ? (
                <DropdownSubmenu
                  key={item.id}
                  item={item}
                  selected={selected}
                  open={submenu === item.id}
                  onToggle={() =>
                    setSubmenu((cur) => (cur === item.id ? null : item.id))
                  }
                />
              ) : (
                <button
                  key={item.id}
                  type="button"
                  role={selected === undefined ? "menuitem" : "menuitemradio"}
                  aria-checked={selected === undefined ? undefined : item.id === selected}
                  disabled={item.disabled}
                  onClick={() => {
                    item.onSelect?.();
                    if (item.closeOnSelect !== false) {
                      close();
                      rootRef.current?.querySelector("button")?.focus();
                    }
                  }}
                  className={rowClass(item.tone, item.id === selected)}
                >
                  {rowInner(item, item.id === selected)}
                </button>
              ),
            )}

            {footer}
          </div>,
          portalRoot ?? document.body,
        )}
    </div>
  );
}
