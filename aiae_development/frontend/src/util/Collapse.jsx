/**
 * A section the page opens and closes itself, eased rather than snapped.
 *
 * The content stays mounted, so closing it keeps what was inside (scroll, form
 * state) and the height animates both ways. While closed it is inert, so it
 * cannot be tabbed into or read out. For a native <details>, nothing is needed:
 * the global rule in theme.css animates it.
 */
export default function Collapse({ open, className = "", children }) {
  return (
    <div
      className={`collapse ${open ? "collapse--open" : ""} ${className}`}
      inert={!open}
    >
      <div className="collapse__inner">{children}</div>
    </div>
  );
}
