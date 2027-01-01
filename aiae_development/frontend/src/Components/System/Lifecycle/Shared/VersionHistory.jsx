import { useState } from "react";
import Dialog from "../../../../util/Dialog.jsx";
import { useGetDesignChecksQuery } from "./state/contextApi.js";
import { useSearchParams } from "react-router-dom";
import Dropdown from "../../../../util/Dropdown.jsx";
import { isApproved } from "./stages.js";

export default function VersionHistory({
  designSystemId, latestArtifact, selectedVersion, historical, artifact, versionQuery, activeInView, isPrototype,
}) {
  const [, setParams] = useSearchParams();
  const [showChecks, setShowChecks] = useState(false);
  const selectedId = artifact?.artifact_id;
  const checks = useGetDesignChecksQuery({ systemId: designSystemId, artifactId: selectedId },
    { skip: !showChecks || !designSystemId || !selectedId });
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
          items={[...options.map(({ id, label }) => ({ id, label, onSelect: () => select(id) })),
            ...(designSystemId && selectedId ? [{ id: "checks", label: "View verification details", onSelect: () => setShowChecks(true) }] : [])]} />
      </div>
      {showChecks && <Dialog title="Verification details" onClose={() => setShowChecks(false)} fit>
        {checks.isFetching ? <p role="status">Loading checks…</p> :
          checks.isError ? <button className="link" onClick={checks.refetch}>Retry loading checks</button> :
          !checks.data?.groups?.length ? <p>Item-level verification history is unavailable for this version.</p> :
            <ul className="grid max-h-[60vh] gap-3 overflow-y-auto">{checks.data.groups.map((g, i) =>
              <li key={i}><strong>{g.check === "independent_review" ? "Independent review" : "Draft validation"}
                {" · "}{g.reused ? "Reused" : "Completed"}</strong>
                <p className="break-words text-sm">{g.items.join(", ") || "Complete section"}</p>
              </li>)}</ul>}
      </Dialog>}
      {versionQuery.isError && <button type="button" className="link text-sm" onClick={versionQuery.refetch}>Retry version history</button>}
    </div>
  );
}
