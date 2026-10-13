/**
 * A person as the app shows them: initials, name, and what they do.
 *
 * Both the people table and the approvers table need this, so the two can
 * never drift apart. `compact` switches the sub-line to the uppercase eyebrow
 * used in the people table; the approvers table shows a sentence-case note.
 */
export default function PersonCell({ person, note, compact = false }) {
  if (!person) return null;

  return (
    <span className="flex min-w-0 items-center gap-2.5">
      <span className="avatar avatar--32 shrink-0">{person.initials}</span>

      <span className="min-w-0">
        <span className="flex items-center gap-1.5">
          <span className="truncate text-sm leading-5 font-semibold text-ink">
            {person.name}
          </span>
          {person.isCurrentUser && (
            <span className="shrink-0 text-xs leading-5 font-semibold text-blue-600">
              You
            </span>
          )}
        </span>

        <span
          className={`block truncate ${compact ? "eyebrow" : "text-xs leading-4 text-ink-3"}`}
        >
          {note ?? person.title}
        </span>
      </span>
    </span>
  );
}
