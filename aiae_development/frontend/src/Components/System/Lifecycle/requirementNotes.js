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
