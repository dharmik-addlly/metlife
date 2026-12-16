import { reviewNoteGroups } from "../../Components/System/Lifecycle/reviewNotes";
import { baseApi } from "../../app/api/baseApi";
import { unwrapApi } from "../auth/authUtils";
import { fetchAllPages } from "../systems/systemsApi";

const PAGE_SIZE = 100;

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
      providesTags: (result, error, systemId) => [{ type: "Lifecycle", id: systemId }],
    }),

    getRevisionImpact: builder.query({
      query: ({ systemId, artifactId }) => ({ url: `/systems/${systemId}/lifecycle/impact/${artifactId}`, method: "GET" }),
      providesTags: (result, error, { systemId }) => [{ type: "Lifecycle", id: systemId }],
    }),

    getBuildDecisions: builder.query({
      query: ({ systemId }) => ({ url: `/systems/${systemId}/build/decisions`, method: "GET" }),
      providesTags: (result, error, { systemId }) => [{ type: "Conversation", id: `build-decisions:${systemId}` }],
    }),

    getBuildTaskActivity: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/build/task-activity`, method: "GET" }),
      providesTags: (result, error, systemId) => [{ type: "Build", id: systemId }],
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
      invalidatesTags: (result, error, { systemId }) => result && result.handled !== false ? [
        { type: "Conversation", id: `build-decisions:${systemId}` },
        { type: "Conversation", id: `LIST:${systemId}` },
        ...(result.resumed ? [{ type: "Lifecycle", id: systemId }, { type: "AgentRun", id: `LIST:${systemId}` }] : []),
      ] : [],
    }),

    getReviewAnswers: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/review-answers`, method: "GET",
      }),
      providesTags: (result, error, { artifactId, systemId }) => [
        { type: "Artifact", id: `review-answers:${artifactId}` },
        { type: "Artifact", id: `review-answers-project:${systemId}` },
      ],
    }),

    getReviewNotes: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/content`, method: "GET",
      }),
      transformResponse: (data, meta, { kind }) => reviewNoteGroups(data, kind),
      providesTags: (result, error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    getReviewVersions: builder.query({
      query: ({ systemId, kind }) => ({ url: `/systems/${systemId}/lifecycle/${kind}/versions`, method: "GET" }),
      providesTags: (result, error, { systemId }) => [{ type: "Lifecycle", id: systemId }],
    }),

    getProjectChangeRequests: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/change-requests`, method: "GET" }),
      providesTags: (result, error, systemId) => [{ type: "Conversation", id: `LIST:${systemId}` }],
    }),

    getArtifactChangeRequests: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/change-requests`,
        method: "GET",
      }),
      providesTags: (result, error, { artifactId }) => [{ type: "Artifact", id: artifactId }],
    }),

    reviseTestCase: builder.mutation({
      query: ({ systemId, artifactId, caseId, patch }) => ({
        url: `/systems/${systemId}/test-cases/${artifactId}/items/${caseId}`,
        method: patch ? "PUT" : "DELETE",
        data: patch,
      }),
      invalidatesTags: (result, error, { systemId }) => result
        ? [{ type: "Lifecycle", id: systemId }, { type: "Conversation", id: `LIST:${systemId}` }] : [],
    }),

    editPlanTask: builder.mutation({
      query: ({ systemId, artifactId, taskId, patch }) => ({
        url: `/systems/${systemId}/implementation-plans/${artifactId}/tasks/${taskId}`,
        method: "PUT",
        data: patch,
      }),
      invalidatesTags: (result, error, { systemId }) => result
        ? [{ type: "Lifecycle", id: systemId }, { type: "Conversation", id: `LIST:${systemId}` }] : [],
    }),

    requestArtifactChanges: builder.mutation({
      query: ({ systemId, artifactId, id, comment, startRevision }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}/change-requests`,
        method: "POST",
        data: { id, comment, ...(startRevision && { start_revision: true }) },
      }),
      invalidatesTags: (result, error, { artifactId, systemId }) =>
        result ? [{ type: "Artifact", id: artifactId }, { type: "Artifact", id: `review-answers-project:${systemId}` }, { type: "Conversation", id: `LIST:${systemId}` }, { type: "Lifecycle", id: systemId }] : [],
    }),

    getRequirementWorkingDraft: builder.query({
      query: ({ systemId, artifactId }) => ({ url: `/systems/${systemId}/requirements/${artifactId}/working-draft`, method: "GET" }),
      providesTags: (result, error, { artifactId }) => [{ type: "Artifact", id: `working-draft:${artifactId}` }],
    }),

    applyRequirementChange: builder.mutation({
      query: ({ systemId, artifactId, requestId }) => ({
        url: `/systems/${systemId}/requirements/${artifactId}/working-draft/changes/${requestId}`,
        method: "POST",
        timeout: 0,
      }),
      invalidatesTags: (result, error, { artifactId }) => result
        ? [{ type: "Artifact", id: `working-draft:${artifactId}` }] : [],
    }),

    editRequirement: builder.mutation({
      query: ({ systemId, artifactId, requirementId, patch }) => ({
        url: `/systems/${systemId}/requirements/${artifactId}/working-draft/items/${requirementId}`,
        method: "PUT",
        data: patch,
      }),
      invalidatesTags: (result, error, { artifactId }) =>
        result ? [{ type: "Artifact", id: `working-draft:${artifactId}` }] : [],
    }),

    submitRequirementWorkingDraft: builder.mutation({
      query: ({ systemId, artifactId, changeIds }) => ({
        url: `/systems/${systemId}/requirements/${artifactId}/working-draft/submit`, method: "POST",
        ...(changeIds && { data: { change_ids: changeIds } }),
      }),
      invalidatesTags: (result, error, { systemId }) => result ? [{ type: "Lifecycle", id: systemId }] : [],
    }),

    createAgentRun: builder.mutation({
      query: ({ systemId, command, idempotencyKey, toastContext }) => ({
        toastContext,
        url: `/systems/${systemId}/agent-runs`,
        method: "POST",
        data: command,
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      }),
      invalidatesTags: (result, error, { systemId }) => [
        { type: "AgentRun", id: `LIST:${systemId}` },
        { type: "Conversation", id: `LIST:${systemId}` },
        { type: "Lifecycle", id: systemId },
      ],
    }),

    cancelAgentRun: builder.mutation({
      query: ({ systemId, runId }) => ({
        url: `/systems/${systemId}/agent-runs/${runId}/cancel`,
        method: "POST",
      }),
      invalidatesTags: (result, error, { runId, systemId }) => [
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
      providesTags: (result, error, { runId }) => [
        { type: "AgentRun", id: runId },
      ],
    }),

    getAgentRunEvents: builder.query({
      query: ({ systemId, runId }) => ({ url: `/systems/${systemId}/agent-runs/${runId}/events`, method: "GET" }),
    }),

    getConversations: builder.query({
      queryFn: ({ systemId, stageKey, status }, api, extraOptions, baseQuery) =>
        fetchAllPages(baseQuery, api, extraOptions, `/systems/${systemId}/conversations`, {
          ...(stageKey ? { stage_key: stageKey } : {}),
          ...(status ? { status } : {}),
        }),
      providesTags: (result, error, { systemId }) => [
        { type: "Conversation", id: `LIST:${systemId}` },
      ],
    }),

    getConversation: builder.query({
      queryFn: ({ systemId, conversationId }, api, extraOptions, baseQuery) =>
        fetchAllMessages(baseQuery, api, extraOptions, systemId, conversationId),
      providesTags: (result, error, { conversationId }) => [
        { type: "Conversation", id: conversationId },
      ],
    }),
  }),
});

export const {
  useGetLifecycleQuery,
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
  useReviseTestCaseMutation,
  useEditPlanTaskMutation,
  useRequestArtifactChangesMutation,
  useGetRequirementWorkingDraftQuery,
  useApplyRequirementChangeMutation,
  useSubmitRequirementWorkingDraftMutation,
  useEditRequirementMutation,
  useCreateAgentRunMutation,
  useCancelAgentRunMutation,
  useGetAgentRunQuery,
  useLazyGetAgentRunQuery,
  useGetConversationsQuery,
  useLazyGetConversationsQuery,
  useGetConversationQuery,
  useLazyGetConversationQuery,
} = contextApi;
