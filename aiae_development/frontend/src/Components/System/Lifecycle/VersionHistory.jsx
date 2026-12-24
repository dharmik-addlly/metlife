import { useSearchParams } from "react-router-dom";
import Dropdown from "../../../util/Dropdown";
import { isApproved } from "./stages";

export default function VersionHistory({
  latestArtifact, selectedVersion, historical, artifact, versionQuery, activeInView, isPrototype,
}) {
  const [, setParams] = useSearchParams();
  const versions = versionQuery.currentData ?? [];
  const latest = String(latestArtifact.revision);
  const select = (revision) => setParams((current) => {
    const next = new URLSearchParams(current);
    next.delete("draft");
    if (revision === "working" || (!activeInView && revision === latest)) next.delete("version");
    else next.set("version", revision);
    return next;
  });

  const options = [];
  if (activeInView) options.push({ id: "working", label: "In progress" });
  options.push({ id: latest, label: `Version ${latest} (${activeInView ? "saved" : "latest"})` });
  for (const item of versions) {
    if (item.revision === latestArtifact.revision) continue;
    options.push({
      id: String(item.revision),
      label: `Version ${item.revision}${isApproved(item) ? " (approved)" : ""}`,
    });
  }
  if (historical && !artifact) options.push({ id: selectedVersion, label: "Version " + selectedVersion });
  const label = activeInView && !selectedVersion ? "In progress" :
    `Version ${selectedVersion || latest}${historical || isPrototype ? "" : " (latest)"}`;
  return (
    <div className="flex min-w-0 max-w-full flex-wrap items-center gap-3">
      <div className="min-w-0 max-w-full">
        <Dropdown field ariaLabel="Version history" className={`max-w-full ${isPrototype ? "w-28" : "w-[190px]"}`} width={224}
          label={label} selected={selectedVersion || (activeInView ? "working" : latest)}
          items={options.map(({ id, label }) => ({ id, label, onSelect: () => select(id) }))} />
      </div>
      {versionQuery.isError && <button type="button" className="link text-sm" onClick={versionQuery.refetch}>Retry version history</button>}
    </div>
  );
}
