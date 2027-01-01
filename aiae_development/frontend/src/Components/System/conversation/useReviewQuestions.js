import { useMemo } from "react";
import { useGetReviewNotesQuery, useGetReviewAnswersQuery } from "../Lifecycle/Shared/state/contextApi.js";
import { applyReviewAnswers } from "../Lifecycle/Shared/reviewNoteAnswers.js";

export function useReviewQuestions(systemId, artifact) {
  const artifactId = artifact?.artifact_id;
  const notes = useGetReviewNotesQuery(
    { systemId, artifactId, kind: artifact?.kind },
    { skip: !artifactId || artifact.groups !== undefined || artifact.loading },
  );
  const answers = useGetReviewAnswersQuery(
    { systemId, artifactId },
    { skip: !artifactId, refetchOnMountOrArgChange: true },
  );
  const rawGroups = artifact?.groups ?? notes.currentData;
  const groups = useMemo(
    () => applyReviewAnswers(rawGroups, answers.currentData ?? []),
    [rawGroups, answers.currentData],
  );
  return {
    groups, loading: artifact?.loading || (!rawGroups && notes.isFetching) || answers.isLoading,
    error: (!rawGroups && notes.isError) || answers.isError,
    retry: () => {
      if (notes.isError) void notes.refetch();
      if (answers.isError) void answers.refetch();
    },
  };
}
