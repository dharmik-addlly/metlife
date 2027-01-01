import { useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

const tableStyle = [
  "w-full border-separate border-spacing-0 text-left text-[13px] leading-5",
  "[&_td]:border-b [&_td]:border-line [&_td]:px-3 [&_td]:py-2 [&_td]:align-top",
  "[&_th]:sticky [&_th]:top-0 [&_th]:border-b [&_th]:border-line [&_th]:bg-n-50",
  "[&_th]:px-3 [&_th]:py-2 [&_th]:font-semibold [&_tr:last-child_td]:border-b-0",
  "[&_tbody_tr:nth-child(even)]:bg-n-25",
].join(" ");

function TableFrame({ label, children }) {
  return <div role="region" aria-label={label} tabIndex={0}
    className="max-h-[60dvh] max-w-full overflow-auto rounded-ctl border border-line focus-visible:outline-2 focus-visible:outline-primary">
    <table className={tableStyle}>{children}</table>
  </div>;
}

function Worksheet({ sheets }) {
  const [index, setIndex] = useState(0);
  const sheet = sheets[index] ?? sheets[0];
  return <div className="space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      {sheets.length > 1 ? <div role="group" aria-label="Worksheets" className="flex flex-wrap gap-1">
        {sheets.map(({ name }, i) => <button key={name} type="button" aria-pressed={sheet === sheets[i]}
          className="rounded-ctl border border-line px-3 py-1.5 text-sm font-medium text-ink-2 hover:bg-n-50 aria-pressed:border-primary aria-pressed:bg-blue-50 aria-pressed:text-primary-ink"
          onClick={() => setIndex(i)}>{name}</button>)}
      </div> : <h3 className="font-semibold text-ink">{sheet.name}</h3>}
      <span className="text-xs text-ink-3">{sheet.rows.length} {sheet.rows.length === 1 ? "row" : "rows"} · {sheet.columns.length} {sheet.columns.length === 1 ? "column" : "columns"}</span>
    </div>
    {sheet.columns.length ? <TableFrame key={sheet.name} label={sheet.name}>
      <thead><tr>{sheet.columns.map((name, i) => <th key={i} scope="col" className="whitespace-nowrap">{name}</th>)}</tr></thead>
      <tbody>{sheet.rows.map((row, i) => <tr key={i}>
        {sheet.columns.map((_, j) => <td key={j} className="min-w-24 max-w-72 whitespace-pre-wrap [overflow-wrap:anywhere]">{row[j]}</td>)}
      </tr>)}</tbody>
    </TableFrame> : <p className="hint">This worksheet is empty.</p>}
    {sheet.truncated && <p className="hint">Partial preview. Download the original for the full worksheet.</p>}
  </div>;
}

// Uploaded text is untrusted. Render links and images as text without loading external content.
const markdownComponents = {
  a: ({ children }) => <span>{children}</span>,
  img: ({ alt }) => alt || null,
  table: ({ children }) => <TableFrame label="Document table">{children}</TableFrame>,
  td: ({ children, align }) => <td align={align} className="min-w-16">{children}</td>,
};

function formattedText(text, type) {
  if (type !== "JSON") return text;
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    return text;
  }
}

export default function DocumentContent({ preview, type }) {
  if (preview.sheets?.length) return <Worksheet sheets={preview.sheets} />;
  if (!preview.text?.trim()) return <p className="hint">This file has no readable text. Download the original to see the document.</p>;
  if (["MD", "MARKDOWN"].includes(type)) {
    return <article className="document-markdown space-y-4 text-ink [overflow-wrap:anywhere]">
      <Markdown skipHtml remarkPlugins={[remarkGfm]} components={markdownComponents}>{preview.text}</Markdown>
    </article>;
  }
  return <pre className={`whitespace-pre-wrap text-sm leading-6 [overflow-wrap:anywhere] ${type === "JSON" ? "font-mono" : "font-sans"}`}>{formattedText(preview.text, type)}</pre>;
}
