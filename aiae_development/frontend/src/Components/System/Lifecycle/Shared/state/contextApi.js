import { reviewNoteGroups } from "../reviewNotes.js";
import { baseApi } from "../../../../../app/api/baseApi.js";
import { unwrapApi } from "../../../../../features/auth/authUtils.js";
import { fetchAllPages } from "../../../../../features/systems/systemsApi.js";

const PAGE_SIZE = 100;

// On conflicts or a lost response the server may already have advanced.
const rejectedCommand = error => [400, 401, 403, 422].includes(error?.status);

async function fetchAllMessages(baseQuery, api, extraOptions, systemId, conversationId) {
  const items = [];
  let offset = 0;
  let conversation;

  for (;;) {
    const result = await baseQuery(
      {
        url: `/systems/${systemId}/conversations/${conversationId}`,
        method: "GET",
        params: { message_limit: PAGE_SIZE, message_offset: offset },
      },
      api,
      extraOptions,
    );
    if (result.error) return { error: result.error };

    const data = unwrapApi(result.data);
    conversation = data;
    const page = data?.messages;
    const batch = page?.items ?? [];
    items.push(...batch);

    const total = page?.total ?? items.length;
    offset += PAGE_SIZE;
    if (batch.length === 0 || items.length >= total) break;
  }

  return {
    data: {
      ...conversation,
      messages: {
        items,
        total: items.length,
        limit: PAGE_SIZE,
        offset: 0,
      },
    },
  };
}

export const contextApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getLifecycle: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/lifecycle`, method: "GET" }),
      providesTags: (_result, _error, systemId) => [{ type: "Lifecycle", id: systemId }],
    }),

    getStageDocument: builder.query({
      // Reuse a saved revision across short navigation round trips. A new
      // artifact, source catalog, design or stack selection gets its own key.
      keepUnusedDataFor: 30,
      async queryFn({ systemId, kind, artifactId, configuredStack, sourceArtifactId, datasetDesignId }, _api, _extra, read) {
        const base = `/systems/${systemId}`;
        const content = id => id ? read({ url: `${base}/artifacts/${id}/content` }) : null;
        const prototype = kind === "html_prototype";
        const document = () => {
          if (kind === "data_flow_design") return read({ url: `${base}/data-flows/${artifactId}/review` });
          if (prototype) return read({ url: `${base}/prototypes/${artifactId}/review` });
          if (kind === "architecture_design") return read({
            url: `${base}/architectures/${artifactId}`,
            params: configuredStack ? { include_configured_stack: true } : undefined,
          });
          return content(artifactId);
        };
        const [result, sources, design] = await Promise.all([
          document(), content(sourceArtifactId), content(datasetDesignId),
        ]);
        if (result.error) return result;
        return { data: {
          artifactId, kind, systemId, data: result.data, sources: sources?.data?.sources,
          preview: prototype ? result.data.preview : undefined, entities: design?.data?.entities,
        } };
      },
      providesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    getRevisionImpact: builder.query({
      query: ({ systemId, artifactId, target }) => ({
        url: `/systems/${systemId}/lifecycle/impact/${artifactId}`,
        method: "GET",
        ...(target && { params: { target } }),
      }),
      providesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: `impact:${artifactId}` }],
    }),

    getBuildDecisions: builder.query({
      query: ({ systemId }) => ({ url: `/systems/${systemId}/build/decisions`, method: "GET" }),
      providesTags: (_result, _error, { systemId }) => [{ type: "Conversation", id: `build-decisions:${systemId}` }],
    }),

    getBuildTaskActivity: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/build/task-activity`, method: "GET" }),
      providesTags: (_result, _error, systemId) => [{ type: "Build", id: systemId }],
    }),

    getBuildTaskEvidence: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/build-tasks/${artifactId}`, method: "GET",
      }),
    }),

    answerBuildDecision: builder.mutation({
      query: ({ systemId, scopeKey, decisionId, answer, message }) => ({
        url: `/systems/${systemId}/build/decisions${decisionId ? "" : "/reply"}`,
        method: "POST",
        data: { scope_key: scopeKey, ...(decisionId ? { decision_id: decisionId, answer } : { message }) },
      }),
      invalidatesTags: (result, _error, { systemId }) => result && result.handled !== false ? [
        { type: "Conversation", id: `build-decisions:${systemId}` },
        { type: "Conversation", id: `LIST:${systemId}` },
        ...(result.resumed ? [{ type: "Lifecycle", id: systemId }, { type: "AgentRun", id: `LIST:${systemId}` }] : []),
      ] : [],
    }),

    getReviewAnswers: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/review-answers`, method: "GET",
      }),
      providesTags: (_result, _error, { artifactId, systemId }) => [
        { type: "Artifact", id: `review-answers:${artifactId}` },
        { type: "Artifact", id: `review-answers-project:${systemId}` },
      ],
    }),

    getReviewNotes: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/content`, method: "GET",
      }),
      transformResponse: (data, _meta, { kind }) => reviewNoteGroups(data, kind),
      providesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    getReviewVersions: builder.query({
      query: ({ systemId, kind }) => ({ url: `/systems/${systemId}/lifecycle/${kind}/versions`, method: "GET" }),
      providesTags: (_result, _error, { systemId, kind }) => [{ type: "Artifact", id: `versions:${systemId}:${kind}` }],
    }),

    retryPendingBuild: builder.mutation({
      query: (systemId) => ({
        url: `/systems/${systemId}/build/retry-pending`,
        method: "POST",
      }),
      invalidatesTags: (result, _error, systemId) => result?.queued ? [
        { type: "Lifecycle", id: systemId },
        { type: "AgentRun", id: `LIST:${systemId}` },
      ] : [],
    }),

    getProjectChangeRequests: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/change-requests`, method: "GET" }),
      providesTags: (_result, _error, systemId) => [{ type: "Conversation", id: `LIST:${systemId}` }],
    }),

    getArtifactChangeRequests: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/change-requests`,
        method: "GET",
      }),
      providesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    getDesignChecks: builder.query({
      query: ({ systemId, artifactId }) => ({ url: `/systems/${systemId}/artifacts/${artifactId}/design-checks` }),
    }),

    editFlowLabel: builder.mutation({
      query: ({ systemId, artifactId, key, expected, label }) => ({
        url: `/systems/${systemId}/data-flows/${artifactId}/label`,
        method: "PUT", data: { key, expected, label },
      }),
      invalidatesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    reviseTestCase: builder.mutation({
      query: ({ systemId, artifactId, caseId, patch }) => ({
        url: `/systems/${systemId}/test-cases/${artifactId}/items/${caseId}`,
        method: patch ? "PUT" : "DELETE",
        data: patch,
      }),
      invalidatesTags: (result, _error, { systemId }) => result
        ? [{ type: "Lifecycle", id: systemId }, { type: "Conversation", id: `LIST:${systemId}` }] : [],
    }),

    editPlanTask: builder.mutation({
      query: ({ systemId, artifactId, taskId, patch }) => ({
        url: `/systems/${systemId}/implementation-plans/${artifactId}/tasks/${taskId}`,
        method: "PUT",
        data: patch,
      }),
      invalidatesTags: (result, _error, { systemId }) => result
        ? [{ type: "Lifecycle", id: systemId }, { type: "Conversation", id: `LIST:${systemId}` }] : [],
    }),

    requestArtifactChanges: builder.mutation({
      query: ({ systemId, artifactId, id, comment, selection, startRevision }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/change-requests`,
        method: "POST",
        data: { id, comment, ...selection, ...(startRevision && { start_revision: true }) },
      }),
      invalidatesTags: (result, _error, { artifactId, systemId }) =>
        result ? [{ type: "Artifact", id: artifactId }, { type: "Artifact", id: `review-answers-project:${systemId}` }, { type: "Conversation", id: `LIST:${systemId}` }, { type: "Lifecycle", id: systemId }] : [],
    }),

    getRequirementWorkingDraft: builder.query({
      query: ({ systemId, artifactId }) => ({ url: `/systems/${systemId}/requirements/${artifactId}/working-draft`, method: "GET" }),
      providesTags: (_result, _error, { artifactId }) => [{ type: "Artifact", id: `working-draft:${artifactId}` }],
    }),

    editRequirement: builder.mutation({
      query: ({ systemId, artifactId, requirementId, patch }) => ({
        url: `/systems/${systemId}/requirements/${artifactId}/working-draft/items/${requirementId}`,
        method: "PUT",
        data: patch,
      }),
      invalidatesTags: (result, _error, { artifactId }) =>
        result ? [{ type: "Artifact", id: `working-draft:${artifactId}` }] : [],
    }),

    submitRequirementWorkingDraft: builder.mutation({
      query: ({ systemId, artifactId, changeIds }) => ({
        url: `/systems/${systemId}/requirements/${artifactId}/working-draft/submit`, method: "POST",
        ...(changeIds && { data: { change_ids: changeIds } }),
      }),
      invalidatesTags: (result, _error, { systemId, artifactId }) => result ? [
        { type: "Lifecycle", id: systemId },
        ...(result.renamed ? [{ type: "Artifact", id: `working-draft:${artifactId}` }] : []),
      ] : [],
    }),

    createAgentRun: builder.mutation({
      query: ({ systemId, command, idempotencyKey, toastContext }) => ({
        toastContext,
        url: `/systems/${systemId}/agent-runs`,
        method: "POST",
        data: command,
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      }),
      invalidatesTags: (_result, error, { systemId, command }) => rejectedCommand(error) || command.review_intent ? [] : [
        { type: "AgentRun", id: `LIST:${systemId}` },
        { type: "Conversation", id: `LIST:${systemId}` },
        ...(command.action === "chat" ? [] : [{ type: "Lifecycle", id: systemId }]),
      ],
    }),

    cancelAgentRun: builder.mutation({
      query: ({ systemId, runId }) => ({
        url: `/systems/${systemId}/agent-runs/${runId}/cancel`,
        method: "POST",
      }),
      invalidatesTags: (_result, error, { runId, systemId }) => rejectedCommand(error) ? [] : [
        { type: "AgentRun", id: runId },
        { type: "Lifecycle", id: systemId },
        { type: "Build", id: systemId },
      ],
    }),

    getAgentRun: builder.query({
      query: ({ systemId, runId }) => ({
        url: `/systems/${systemId}/agent-runs/${runId}`,
        method: "GET",
      }),
      providesTags: (_result, _error, { runId }) => [
        { type: "AgentRun", id: runId },
      ],
    }),

    getAgentRunEvents: builder.query({
      query: ({ systemId, runId }) => ({ url: `/systems/${systemId}/agent-runs/${runId}/events`, method: "GET" }),
    }),

    getConversations: builder.query({
      queryFn: ({ systemId, stageKey, status, versionId, viewKey }, api, extraOptions, baseQuery) =>
        fetchAllPages(baseQuery, api, extraOptions, `/systems/${systemId}/conversations`, {
          ...(stageKey ? { stage_key: stageKey } : {}),
          ...(status ? { status } : {}),
          ...(versionId ? { version_id: versionId } : {}),
          ...(viewKey ? { view_key: viewKey } : {}),
        }),
      providesTags: (_result, _error, { systemId }) => [
        { type: "Conversation", id: `LIST:${systemId}` },
      ],
    }),

    getConversation: builder.query({
      queryFn: ({ systemId, conversationId }, api, extraOptions, baseQuery) =>
        fetchAllMessages(baseQuery, api, extraOptions, systemId, conversationId),
      providesTags: (_result, _error, { conversationId }) => [
        { type: "Conversation", id: conversationId },
      ],
    }),
  }),
});

export const {
  useGetStageDocumentQuery,
  useGetRevisionImpactQuery,
  useGetAgentRunEventsQuery,
  useGetBuildDecisionsQuery,
  useGetBuildTaskActivityQuery,
  useGetBuildTaskEvidenceQuery,
  useAnswerBuildDecisionMutation,
  useGetReviewVersionsQuery,
  useGetReviewNotesQuery,
  useGetReviewAnswersQuery,
  useGetProjectChangeRequestsQuery,
  useGetArtifactChangeRequestsQuery,
  useGetDesignChecksQuery,
  useEditFlowLabelMutation,
  useReviseTestCaseMutation,
  useEditPlanTaskMutation,
  useRequestArtifactChangesMutation,
  useGetRequirementWorkingDraftQuery,
  useSubmitRequirementWorkingDraftMutation,
  useEditRequirementMutation,
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useRetryPendingBuildMutation,
  useGetAgentRunQuery,
  useLazyGetAgentRunQuery,
  useGetConversationsQuery,
  useLazyGetConversationsQuery,
  useGetConversationQuery,
  useLazyGetConversationQuery,
} = contextApi;
