/**
 * A word-level comparison of two versions of a requirement, so "Compare" can
 * show what actually changed rather than two blocks of text side by side.
 *
 * Plain longest-common-subsequence over words: the documents here are a few
 * sentences long, so the table stays small.
 */
const wordDiff = (before, after) => {
  const original = String(before || "").split(/(\s+)/).filter(Boolean);
  const revised = String(after || "").split(/(\s+)/).filter(Boolean);

  if (original.length * revised.length > 40000) {
    return [
      { kind: "removed", text: before },
      { kind: "added", text: after },
    ];
  }

  const rows = original.length;
  const columns = revised.length;
  const table = Array.from({ length: rows + 1 }, () =>
    new Array(columns + 1).fill(0),
  );

  for (let row = rows - 1; row >= 0; row -= 1) {
    for (let column = columns - 1; column >= 0; column -= 1) {
      table[row][column] =
        original[row] === revised[column]
          ? table[row + 1][column + 1] + 1
          : Math.max(table[row + 1][column], table[row][column + 1]);
    }
  }

  const parts = [];
  const push = (kind, text) => {
    const last = parts.at(-1);

    if (last && last.kind === kind) last.text += text;
    else parts.push({ kind, text });
  };

  let row = 0;
  let column = 0;

  while (row < rows && column < columns) {
    if (original[row] === revised[column]) {
      push("same", original[row]);
      row += 1;
      column += 1;
    } else if (table[row + 1][column] >= table[row][column + 1]) {
      push("removed", original[row]);
      row += 1;
    } else {
      push("added", revised[column]);
      column += 1;
    }
  }

  while (row < rows) push("removed", original[row++]);
  while (column < columns) push("added", revised[column++]);

  return parts;
};

/** The fields that are compared, in the order they are shown. */
export const DIFF_FIELDS = [
  { key: "title", label: "Title" },
  { key: "statement", label: "Requirement" },
  { key: "acceptance", label: "Acceptance check" },
];

/** Only the fields that really differ, so an unchanged field is left out. */
export const changedFields = (before, after) =>
  DIFF_FIELDS.filter(
    ({ key }) => String(before?.[key] || "") !== String(after?.[key] || ""),
  );

export default wordDiff;