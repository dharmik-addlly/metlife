import { ChatBubbleLeftRightIcon } from "@heroicons/react/24/outline";

const labels = {
  "Open questions": "Open questions",
  "Open decisions": "Open decisions",
  Assumptions: "Assumptions",
  "Fields not mapped": "Unmapped fields",
  "Not part of this data flow": "Scope notes",
};

export default function ReviewNotesSummary({ groups, onOpen }) {
  const questionGroups = groups?.filter((group) => group.title !== "Not part of this data flow") ?? [];
  const available = questionGroups.map((group) => ({ ...group, notes: group.notes.filter((note) => !note.answer && !note.scopeNote) })).filter((group) => group.notes.length);
  const answered = questionGroups.reduce((total, group) => total + group.notes.filter((note) => note.answer).length, 0);
  if ((!available.length && !answered) || !onOpen) return null;
  return <section aria-label="Items to review in conversation" className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-blue-25 px-4 py-2">
    <button type="button" onClick={() => onOpen(available.find((group) => group.title === "Open questions")?.title ?? available[0]?.title ?? "answered")}
      className="link flex min-h-8 items-center gap-2 text-[12px] font-medium">
      <ChatBubbleLeftRightIcon className="h-4 w-4 text-primary-ink" aria-hidden="true" />
      Review in conversation
    </button>
    {available.map((group) => <button key={group.title} type="button" onClick={() => onOpen(group.title)}
      aria-label={`Review ${group.notes.length} ${labels[group.title]?.toLowerCase() ?? group.title.toLowerCase()} in conversation`}
      className="inline-flex min-h-8 items-center gap-2 rounded-ctl px-2 text-[12px] font-medium text-primary-ink hover:bg-blue-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
      {labels[group.title] ?? group.title}
      <span className="font-semibold tabular-nums">{group.notes.length}</span>
    </button>)}
    {answered > 0 && <button type="button" onClick={() => onOpen("answered")}
      className="inline-flex min-h-8 items-center gap-2 rounded-ctl px-2 text-[12px] font-medium text-success-700 hover:bg-success-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
      Answered <span className="font-semibold tabular-nums">{answered}</span>
    </button>}
  </section>;
}
