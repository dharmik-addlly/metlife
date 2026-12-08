/**
 * Primitives shared by the workspace settings tabs.
 *
 * Every tab is a stack of panels with the same header row — title on the left,
 * actions on the right — so that shape lives here instead of being restated in
 * each tab.
 */

export function SettingsPanel({
  title,
  titleAction,
  description,
  icon,
  badges,
  actions,
  footer,
  bodyClass = "",
  className = "",
  children,
}) {
  return (
    <section className={`card overflow-hidden ${className}`}>
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-line px-5 py-4">
        <div className="flex min-w-0 items-start gap-3">
          {icon && (
            <span
              aria-hidden="true"
              className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600"
            >
              {icon}
            </span>
          )}

          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <h2 className="text-[15px] leading-5 font-semibold text-ink">
                {title}
              </h2>
              {titleAction}
            </div>

            {badges && (
              <div className="mt-1.5 flex flex-wrap items-center gap-2">
                {badges}
              </div>
            )}

            {description && (
              <p
                className={`max-w-[720px] text-[13px] leading-5 text-ink-3 ${
                  badges ? "mt-1.5" : "mt-1"
                }`}
              >
                {description}
              </p>
            )}
          </div>
        </div>

        {actions && (
          <div className="flex shrink-0 items-center gap-2">{actions}</div>
        )}
      </div>

      <div className={bodyClass}>{children}</div>

      {footer && (
        <div className="border-t border-line px-5 py-3.5 text-[13px] leading-5 text-ink-3">
          {footer}
        </div>
      )}
    </section>
  );
}

/** A labelled control inside a settings dialog. Without an `id` the label is a
    plain caption, for controls that are not native form inputs. */
export function FormField({ id, label, hint, children }) {
  return (
    <div>
      {id ? (
        <label htmlFor={id} className="label">
          {label}
        </label>
      ) : (
        <span className="label">{label}</span>
      )}

      <div className="mt-1.5">{children}</div>

      {hint && <p className="hint mt-1.5">{hint}</p>}
    </div>
  );
}

/** Column headers plus a horizontally scrollable body, as the settings tables share. */
export function SettingsTable({ head, minWidth = 760, ariaLabel, children }) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={ariaLabel} className="w-full border-collapse text-left" style={{ minWidth }}>
        <thead>
          <tr className="border-b border-line bg-n-25">
            {head.map((h) => (
              <th
                key={h}
                scope="col"
                className="eyebrow px-5 py-2.5 whitespace-nowrap"
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>

        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
