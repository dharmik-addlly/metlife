import { useEffect, useState } from "react";
import axiosClient from "../../../app/api/axiosClient";
import { getErrorMessage } from "../../../features/auth/authUtils";

export default function useStageDocument({
  systemId, base, kind, artifactId, historical, olderRevision,
  isHandover, isDataSources, isPrototype, sourceArtifactId, datasetDesignId,
}) {
  const [document, setDocument] = useState(null);
  const [contentAttempt, setContentAttempt] = useState(0);
  useEffect(() => {
    if (!artifactId || isHandover || isDataSources) return;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    const optionalContent = (id) => id
      ? axiosClient.get(`${base}/artifacts/${id}/content`, options).catch(() => null)
      : null;
    let artifactPath = `${base}/artifacts/${artifactId}/content`;
    if (isPrototype) artifactPath = `${base}/prototypes/${artifactId}/review`;
    if (kind === "architecture_design") {
      artifactPath = `${base}/architectures/${artifactId}${olderRevision ? "" : "?include_configured_stack=true"}`;
    }
    Promise.all([
      axiosClient.get(artifactPath, options),
      optionalContent(sourceArtifactId),
      optionalContent(datasetDesignId),
    ])
      .then(([{ data }, sources, design]) => {
        if (controller.signal.aborted) return;
        setDocument({ artifactId, kind, systemId, data, sources: sources?.data.sources,
          preview: isPrototype ? data.preview : undefined, entities: design?.data.entities });
      })
      .catch((requestError) => {
        if (!controller.signal.aborted) {
          setDocument({ artifactId, kind, systemId, error: getErrorMessage(requestError, "Could not load the saved artifact.") });
        }
      });
    return () => controller.abort();
  }, [contentAttempt, artifactId, base, datasetDesignId, isDataSources, isHandover, isPrototype, olderRevision, sourceArtifactId, systemId, kind]);

  const sameSection = document?.kind === kind && document.systemId === systemId;
  const saved = sameSection && document.artifactId === artifactId ? document : null;
  const retained = saved ?? (!historical && sameSection && !document.error ? document : null);
  return { saved, retained, retryContent: () => setContentAttempt((attempt) => attempt + 1) };
}
