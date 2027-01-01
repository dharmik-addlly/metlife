import { useMemo, useRef } from "react";
import { diffLines } from "diff";

const lines = (text) => text ? text.replace(/\n$/, "").split("\n") : [];
const codeClass = "min-w-0 whitespace-pre-wrap break-words pl-4 text-indent-[-1rem] text-ink [overflow-wrap:anywhere]";
const tint = (kind) => kind === "added" ? "bg-success-50 hover:bg-diff-hover-added" : kind === "removed" ? "bg-danger-50 hover:bg-diff-hover-removed" : "hover:bg-diff-hover-plain";

// Pair replacement lines for the same split presentation used by What Changed.
function rowsFor(before, after, ignoreWhitespace) {
  const parts = diffLines(before, after, { ignoreWhitespace, timeout: 1200 });
  if (!parts) return null;
  const rows = [];
  let oldLine = 1;
  let newLine = 1;
  for (let index = 0; index < parts.length; index++) {
    const part = parts[index];
    const text = lines(part.value);
    if (part.removed) {
      const added = parts[index + 1]?.added ? lines(parts[++index].value) : [];
      for (let offset = 0; offset < Math.max(text.length, added.length); offset++) {
        const oldExists = offset < text.length;
        const newExists = offset < added.length;
        rows.push({ kind: oldExists && newExists ? "changed" : oldExists ? "removed" : "added", oldLine: oldExists ? oldLine++ : null, newLine: newExists ? newLine++ : null, oldText: text[offset] ?? "", newText: added[offset] ?? "" });
      }
    } else {
      text.forEach((line) => rows.push({ kind: part.added ? "added" : "same", oldLine: part.added ? null : oldLine++, newLine: newLine++, oldText: part.added ? "" : line, newText: line }));
    }
  }
  return rows;
}

function chunksOf(rows) {
  const chunks = [];
  let oldStart = 1;
  let newStart = 1;
  rows.forEach((row) => {
    const changed = row.kind !== "same";
    if (!chunks.length || chunks.at(-1).changed !== changed) chunks.push({ changed, rows: [], oldStart, newStart });
    chunks.at(-1).rows.push(row);
    if (row.oldLine !== null) oldStart++;
    if (row.newLine !== null) newStart++;
  });
  return chunks;
}

function Number({ value }) {
  return <span className="self-stretch border-r border-line bg-n-25 pr-2 text-right text-ink-3 tabular-nums">{value}</span>;
}

function Side({ row, side }) {
  const old = side === "old";
  const number = old ? row.oldLine : row.newLine;
  const kind = row.kind === "same" || number === null ? "same" : old ? "removed" : "added";
  return <div className={`grid min-w-0 grid-cols-[2.25rem_1.5rem_minmax(0,1fr)] ${old ? "" : "border-l border-line"} ${tint(kind)}`}>
    <Number value={number} />
    <span className={`self-start pr-2 text-right ${kind === "added" ? "text-success-700" : "text-danger-700"}`} aria-hidden="true">{kind === "same" ? "" : old ? "−" : "+"}</span>
    <span className={codeClass}>{old ? row.oldText : row.newText}</span>
  </div>;
}

export default function ReadOnlyDiff({ before = "", after = "", size = 13, split = true, ignoreWhitespace = false }) {
  const rows = useMemo(() => rowsFor(before, after, ignoreWhitespace), [before, after, ignoreWhitespace]);
  const chunks = useMemo(() => rows ? chunksOf(rows) : [], [rows]);
  const viewport = useRef(null);
  const changes = chunks.filter((chunk) => chunk.changed).length;
  const move = (direction) => {
    const frame = viewport.current;
    const targets = [...frame.querySelectorAll("[data-change]")];
    const top = frame.getBoundingClientRect().top + 32;
    const target = direction > 0
      ? targets.find((node) => node.getBoundingClientRect().top > top + 2) ?? targets[0]
      : targets.findLast((node) => node.getBoundingClientRect().top < top - 2) ?? targets.at(-1);
    if (target) frame.scrollTop += target.getBoundingClientRect().top - top;
  };
  const single = before === "" || after === "";

  if (!rows) return <p className="p-5 text-sm text-ink-2">This diff is too large to display. Open Code to read the file.</p>;
  if (!rows.length) return <div className="p-6 text-center text-[13px] text-ink-3">This file is empty.</div>;

  return <div ref={viewport} role="region" aria-label="File diff" tabIndex={0} className="h-full min-w-0 overflow-y-auto overscroll-contain bg-surface font-mono focus-visible:outline-2 focus-visible:outline-inset focus-visible:outline-primary" style={{ fontSize: size, lineHeight: `${Math.round(size * 1.6)}px` }}>
    {changes > 0 && <div className="sticky top-0 z-10 flex items-center justify-end gap-2 border-b border-line bg-surface px-3 py-1 font-sans text-xs">
      <span className="text-ink-2">{changes} {changes === 1 ? "change" : "changes"}</span>
      <button type="button" className="link" onClick={() => move(-1)}>Previous change</button>
      <button type="button" className="link" onClick={() => move(1)}>Next change</button>
    </div>}
    {ignoreWhitespace && !changes && <p className="border-b border-line p-3 text-sm text-ink-2">No changes when whitespace is ignored.</p>}
    {chunks.map((chunk, index) => {
      const oldCount = chunk.rows.filter((row) => row.oldLine !== null).length;
      const newCount = chunk.rows.filter((row) => row.newLine !== null).length;
      const oldStart = chunk.oldStart - (oldCount ? 0 : 1);
      const newStart = chunk.newStart - (newCount ? 0 : 1);
      const unified = chunk.rows.flatMap((row) => row.kind === "changed" ? [{ ...row, kind: "removed", newLine: null }, { ...row, kind: "added", oldLine: null }] : [row]);
      // Unified changes read removals first, then the additions that replace them.
      const shown = chunk.changed ? [...unified.filter((row) => row.kind === "removed"), ...unified.filter((row) => row.kind === "added")] : unified;
      return <div key={index}>
        {chunk.changed && <p data-change className="border-y border-line bg-blue-50 px-4 py-1 text-[12px] leading-5 text-blue-800">{`@@ -${oldStart},${oldCount} +${newStart},${newCount} @@`}</p>}
        {split && !single ? chunk.rows.map((row, rowIndex) => <div key={rowIndex} className="grid grid-cols-2"><Side row={row} side="old" /><Side row={row} side="new" /></div>) : shown.map((row, rowIndex) => <div key={rowIndex} className={`grid min-w-0 ${single ? "grid-cols-[2.25rem_1.5rem_minmax(0,1fr)]" : "grid-cols-[2.25rem_2.25rem_1.5rem_minmax(0,1fr)]"} ${tint(row.kind)}`}>
          <Number value={single ? row.newLine ?? row.oldLine : row.oldLine} />
          {!single && <Number value={row.newLine} />}
          <span className={`self-start pr-2 text-right ${row.kind === "added" ? "text-success-700" : "text-danger-700"}`} aria-hidden="true">{row.kind === "same" ? "" : row.kind === "added" ? "+" : "−"}</span>
          <span className={codeClass}>{row.kind === "added" ? row.newText : row.oldText}</span>
        </div>)}
      </div>;
    })}
  </div>;
}
