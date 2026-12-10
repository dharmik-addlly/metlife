const layers = [
  ["azure", "Azure production target"],
  ["frontend", "Frontend libraries"],
  ["backend", "Backend libraries"],
];

export default function ArchitectureStackTable({ rows, nodes, onSelect, legacy }) {
  return <section className="card mt-4 overflow-hidden" aria-label="Technology stack">
    <header className="border-b border-line px-4 py-3">
      <h3 className="type-section-title">Technology stack</h3>
      <p className="hint mt-1">{legacy
        ? "This version has no saved inventory. Azure entries are hosting suggestions. Library names come from the saved design."
        : "Application libraries support the design. Azure services are proposed for production after handover."}</p>
    </header>
    <div className="overflow-x-auto">
      <table className="w-full min-w-[540px] border-collapse text-left text-sm">
        <thead className="bg-n-25 text-ink-2"><tr>
          {["Technology", "Purpose", "Application components"].map((label) =>
            <th key={label} scope="col" className="px-4 py-2 font-medium">{label}</th>)}
        </tr></thead>
        {layers.map(([layer, label]) => {
          const items = rows.filter((row) => row.layer === layer);
          return <tbody key={layer} className="align-top">
            <tr><th scope="rowgroup" colSpan={3} className="border-y border-line bg-n-50 px-4 py-2 font-semibold">{label}</th></tr>
            {items.length ? items.map((row) => <tr key={row.name} className="border-b border-line last:border-0">
              <th scope="row" className="w-[26%] px-4 py-2.5 font-medium">{row.name}</th>
              <td className="px-4 py-2.5 leading-5 text-ink-2">{row.purpose}</td>
              <td className="w-[29%] px-4 py-2.5">
                <ul className="space-y-1">{row.component_ids.map((id) => nodes.has(id) && <li key={id}>
                  <button type="button" className="link text-left" onClick={() => onSelect(id)}>{nodes.get(id).label}</button>
                </li>)}</ul>
              </td>
            </tr>) : <tr><td colSpan={3} className="px-4 py-3 text-ink-3">No {layer === "azure" ? "services" : "libraries"} specified in this version.</td></tr>}
          </tbody>;
        })}
      </table>
    </div>
  </section>;
}
