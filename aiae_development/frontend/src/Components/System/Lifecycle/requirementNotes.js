/** Read the top-level bullets emitted by RequirementsRenderer._append_list. */
export function requirementNotes(body = "") {
  const items = [];
  for (const line of body.trim().split("\n")) {
    if (line.startsWith("- ")) items.push(line.slice(2));
    else if (items.length) items[items.length - 1] += `\n${line}`;
    else if (line.trim()) items.push(line);
  }
  const notes = items.map((item) => item.trim()).filter(Boolean);
  return notes.length === 1 && notes[0] === "None recorded" ? [] : notes;
}

/** Notes are taken only from the saved top-level requirements appendices. */
export function requirementNoteGroups(value) {
  if (typeof value !== "string") return [];
  return value.split(/^## /m).slice(1).flatMap((section) => {
    const end = section.indexOf("\n");
    const heading = (end < 0 ? section : section.slice(0, end)).trim();
    if (!/^(open questions|assumptions)$/i.test(heading)) return [];
    const question = /^open questions$/i.test(heading);
    const title = question ? "Open questions" : "Assumptions";
    const notes = requirementNotes(end < 0 ? "" : section.slice(end + 1));
    return [{ title, notes: notes.map((text, index) => ({
      id: `${question ? "question" : "assumption"}:${index + 1}`,
      label: `${question ? "Question" : "Assumption"} ${index + 1}`,
      section: title,
      text,
    })) }];
  });
}

export function reviewNoteContext(notes) {
  return notes.length ? `${notes.map((note) => `${note.label} · ${note.artifactTitle ?? "Requirements"} ${note.draft ? "working draft based on version" : "version"} ${note.revision}\n${note.text}`).join("\n\n")}\n\nResponse:\n` : "";
}
