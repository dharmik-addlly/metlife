import NumberedTable from "../../util/NumberedTable";
import { CubeIcon } from "@heroicons/react/24/outline";
import { candidate } from "../../data/mockData";

const ICON = { strokeWidth: 1.75 };

/**
 * The development candidate: one version, one commit. Build produces it, Test
 * stamps its evidence with it, and Handoff packages exactly this.
 */
export function CandidateCard({ running = true, note }) {
  const facts = [
    ["Version", candidate.version],
    ["Development commit", candidate.commit],
    ["Branch", candidate.branch],
    ["Built", candidate.builtAt],
    ["Running in", candidate.environment],
    ["Data", candidate.dataset],
  ];

  return (
    <section className="rounded-ctl border border-line bg-surface px-5 py-4" aria-label="Development candidate">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-[14px] leading-5 font-semibold text-ink">
          <CubeIcon className="h-4 w-4 text-ink-2" aria-hidden="true" {...ICON} />
          Development candidate
        </h3>
        <span className="tag" data-tone={running ? "success" : undefined}>
          {running ? "Running" : "Not running yet"}
        </span>
      </div>
      <dl className="m-0 mt-3 grid grid-cols-1 gap-x-6 gap-y-2.5 sm:grid-cols-2 lg:grid-cols-3">
        {facts.map(([label, value]) => (
          <div key={label} className="min-w-0">
            <dt className="eyebrow">{label}</dt>
            <dd className="m-0 mt-0.5 truncate font-mono text-[13px] leading-5 text-ink" title={value}>
              {value}
            </dd>
          </div>
        ))}
      </dl>
      {note && <p className="mt-3 text-[12px] leading-5 text-ink-3">{note}</p>}
    </section>
  );
}

/** What is in the candidate: files with their hashes, and dependency versions. */
export function BuildManifest() {
  return (
    <section className="rounded-ctl border border-line bg-surface" aria-label="Build manifest">
      <div className="border-b border-line px-5 py-3">
        <h3 className="text-[14px] leading-5 font-semibold text-ink">Build manifest</h3>
        <p className="mt-0.5 text-[12px] leading-4 text-ink-3">
          Files and hashes at commit {candidate.commit}, and the dependencies it was built with.
        </p>
      </div>
      <div className="overflow-x-auto">
        <NumberedTable className="w-full min-w-[520px] border-collapse text-left text-[12px] leading-5">
          <thead className="bg-n-25">
            <tr>
              {["File", "Kind", "Hash"].map((head) => (
                <th key={head} scope="col" className="eyebrow px-5 py-2 font-medium">{head}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {candidate.files.map((file) => (
              <tr key={file.path} className="border-t border-line">
                <td className="px-5 py-2 font-mono text-ink">{file.path}</td>
                <td className="px-5 py-2 text-ink-2">{file.kind}</td>
                <td className="px-5 py-2 font-mono text-ink-2">{file.hash}</td>
              </tr>
            ))}
          </tbody>
        </NumberedTable>
      </div>
      <p className="border-t border-line px-5 py-3 text-[12px] leading-5 text-ink-2">
        <span className="font-semibold text-ink">Dependencies: </span>
        {candidate.dependencies.map((dep) => `${dep.name} ${dep.version}`).join(" · ")}
      </p>
    </section>
  );
}
