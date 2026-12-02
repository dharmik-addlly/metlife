import { baseApi } from "../../app/api/baseApi";
import { unwrapApi } from "../auth/authUtils";

const PAGE_SIZE = 100;

async function fetchAllMessages(baseQuery, api, extraOptions, systemId, conversationId) {
  const items = [];
  let offset = 0;
  let conversation = null;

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
    createAgentRun: builder.mutation({
      query: ({ systemId, command, idempotencyKey }) => ({
        url: `/systems/${systemId}/agent-runs`,
        method: "POST",
        data: command,
        headers: idempotencyKey ? { "Idempotency-Key": idempotencyKey } : undefined,
      }),
      invalidatesTags: (result, error, { systemId }) => [
        { type: "AgentRun", id: `LIST:${systemId}` },
        { type: "Conversation", id: `LIST:${systemId}` },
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

    getConversations: builder.query({
      query: ({ systemId, stageKey, status }) => ({
        url: `/systems/${systemId}/conversations`,
        method: "GET",
        params: {
          ...(stageKey ? { stage_key: stageKey } : {}),
          ...(status ? { status } : {}),
        },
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
  useCreateAgentRunMutation,
  useGetAgentRunQuery,
  useLazyGetAgentRunQuery,
  useGetConversationsQuery,
  useLazyGetConversationsQuery,
  useGetConversationQuery,
  useLazyGetConversationQuery,
} = contextApi;
