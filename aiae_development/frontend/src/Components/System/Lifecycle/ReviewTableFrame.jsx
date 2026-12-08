import NumberedTable from "../../../util/NumberedTable";
import BoundedTable from "./BoundedTable";

export default function ReviewTableFrame({ columns, children }) {
  return (
    <div className="min-w-0 rounded-ctl border border-line">
      <BoundedTable><NumberedTable className="w-full min-w-[760px] border-collapse text-left text-[13px] [&_td]:px-5 [&_td]:py-3 [&_tbody_th]:px-5 [&_tbody_th]:py-3">
        <thead className="border-b border-line bg-n-25">
          <tr>{columns.map((column) => <th key={column} scope="col" className="eyebrow px-5 py-2.5 whitespace-nowrap">{column}</th>)}</tr>
        </thead>
        <tbody>{children}</tbody>
      </NumberedTable></BoundedTable>
    </div>
  );
}
