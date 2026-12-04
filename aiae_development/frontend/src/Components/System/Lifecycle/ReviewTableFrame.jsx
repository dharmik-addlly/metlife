export default function ReviewTableFrame({ columns, children }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-left text-[13px] [&_td]:px-5 [&_td]:py-3 [&_th]:px-5 [&_th]:py-3">
        <thead className="border-b border-line bg-n-25 text-[12px] tracking-wide text-ink-2 uppercase">
          <tr>{columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  );
}
