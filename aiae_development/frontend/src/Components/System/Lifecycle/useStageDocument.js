import { useGetStageDocumentQuery } from "../../../features/context/contextApi";
import { getErrorMessage } from "../../../features/auth/authUtils";

export default function useStageDocument({
  systemId, kind, artifactId, historical, olderRevision,
  isHandover, isDataSources, isPrototype, sourceArtifactId, datasetDesignId,
  enabled = true,
}) {
  const configuredStack = kind === "architecture_design" && !olderRevision;
  const query = useGetStageDocumentQuery({
    systemId, kind, artifactId, configuredStack, sourceArtifactId, datasetDesignId,
  }, {
    skip: !enabled || !artifactId || isHandover || isDataSources,
    refetchOnMountOrArgChange: isPrototype || configuredStack,
  });
  const saved = query.isError
    ? { artifactId, kind, systemId, error: getErrorMessage(query.error, "Could not load the saved artifact.") }
    : query.currentData;
  const sameSection = query.data?.kind === kind && query.data.systemId === systemId;
  const retained = saved ?? (!historical && sameSection ? query.data : null);
  return { saved, retained, loading: query.isFetching, retryContent: query.refetch };
}
