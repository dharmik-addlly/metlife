import axiosClient from "../../app/api/axiosClient";
import { baseApi } from "../../app/api/baseApi";
import { unwrapApi } from "../auth/authUtils";

const PAGE_SIZE = 100;

/**
 * Walk every page of a backend list endpoint.
 *
 * RTK Query hands the configured base query to `queryFn`, so pagination keeps
 * the same axios transport, credentialed cookies, 401 handling and error shape
 * as every other endpoint.
 */
export async function fetchAllPages(baseQuery, api, extraOptions, url, params = {}) {
  const items = [];
  let offset = 0;

  for (;;) {
    const result = await baseQuery(
      { url, method: "GET", params: { ...params, limit: PAGE_SIZE, offset } },
      api,
      extraOptions,
    );

    if (result.error) return { error: result.error };

    const page = unwrapApi(result.data);
    const batch = page?.items ?? [];
    items.push(...batch);

    const total = page?.total ?? items.length;
    offset += PAGE_SIZE;

    if (batch.length === 0 || items.length >= total) break;
  }

  return { data: { items, total: items.length, limit: PAGE_SIZE, offset: 0 } };
}

export const systemsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    // ---------------------------------------------------------------- projects
    getAllSystems: builder.query({
      queryFn: (arg, api, extraOptions, baseQuery) =>
        fetchAllPages(baseQuery, api, extraOptions, "/systems", arg ?? {}),
      providesTags: (result) => [
        { type: "System", id: "LIST" },
        ...(result?.items ?? []).map((system) => ({
          type: "System",
          id: system.id,
        })),
      ],
    }),

    getProjectActivity: builder.query({
      query: ({ systemId, section = "conversations", limit = 10, offset = 0 }) => ({
        url: `/systems/${systemId}/activity`, method: "GET", params: { section, limit, offset },
      }),
      transformResponse: unwrapApi,
    }),
    getProjectActivityMessages: builder.query({
      query: ({ systemId, conversationId, answerId, limit = 20, offset = 0 }) => ({
        url: `/systems/${systemId}/activity/conversations/${conversationId}`, method: "GET", params: { limit, offset, answer_id: answerId },
      }),
      transformResponse: unwrapApi,
    }),

    getProjectTokenUsage: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/model-usage`, method: "GET" }),
      transformResponse: unwrapApi,
    }),

    getSystem: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}`, method: "GET" }),
      providesTags: (result, error, systemId) => [
        { type: "System", id: systemId },
      ],
    }),

    createSystem: builder.mutation({
      query: (body) => ({
        url: "/systems",
        method: "POST",
        // Stage names such as "prototype" belong to the JSON body, not the Axios config.
        data: JSON.stringify(body),
        headers: { "Content-Type": "application/json" },
      }),
      invalidatesTags: [
        { type: "System", id: "LIST" },
        { type: "Workspace" },
      ],
    }),

    updateSystem: builder.mutation({
      query: ({ systemId, ...body }) => ({
        url: `/systems/${systemId}`,
        method: "PATCH",
        // Keep gate names in JSON data. Axios filters "prototype" from object config.
        data: JSON.stringify(body),
        headers: { "Content-Type": "application/json" },
      }),
      async onQueryStarted({ systemId }, { dispatch, queryFulfilled }) {
        const { data } = await queryFulfilled.catch(() => ({}));
        if (data) dispatch(systemsApi.util.updateQueryData("getSystem", systemId, () => data));
      },
      invalidatesTags: (result, error, { systemId, review_gate_approvers }) => [
        { type: "System", id: systemId },
        { type: "System", id: "LIST" },
        { type: "SystemMember", id: `LIST:${systemId}` },
        ...(!error && review_gate_approvers ? [{ type: "Lifecycle", id: systemId }, "ApprovalInbox"] : []),
      ],
    }),

    deleteSystem: builder.mutation({
      query: (systemId) => ({ url: `/systems/${systemId}`, method: "DELETE" }),
      invalidatesTags: (result, error, systemId) => error ? [] : [
        { type: "System", id: systemId }, { type: "System", id: "LIST" }, { type: "Workspace" },
      ],
    }),

    getRepositoryConnection: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/github`, method: "GET" }),
    }),

    // -------------------------------------------------------- workspace people
    getWorkspaceMembers: builder.query({
      queryFn: (arg, api, extraOptions, baseQuery) =>
        fetchAllPages(baseQuery, api, extraOptions, "/workspace/members", arg ?? {}),
      providesTags: (result) => [
        { type: "WorkspaceMember", id: "LIST" },
        ...(result?.items ?? []).map((member) => ({
          type: "WorkspaceMember",
          id: member.assignment_id,
        })),
      ],
    }),

    addWorkspaceMember: builder.mutation({
      query: (body) => ({
        url: "/workspace/members",
        method: "POST",
        data: body,
      }),
      invalidatesTags: [{ type: "WorkspaceMember", id: "LIST" }],
    }),

    updateWorkspaceMember: builder.mutation({
      query: ({ assignmentId, ...body }) => ({
        url: `/workspace/members/${assignmentId}`,
        method: "PATCH",
        data: body,
      }),
      invalidatesTags: (result, error, { assignmentId }) => [
        { type: "WorkspaceMember", id: assignmentId },
        { type: "WorkspaceMember", id: "LIST" },
        { type: "Workspace" },
        { type: "System", id: "LIST" },
      ],
    }),

    revokeWorkspaceMember: builder.mutation({
      query: ({ assignmentId }) => ({
        url: `/workspace/members/${assignmentId}/revoke`,
        method: "POST",
      }),
      invalidatesTags: (result, error, { assignmentId }) => [
        { type: "WorkspaceMember", id: assignmentId },
        { type: "WorkspaceMember", id: "LIST" },
        { type: "Workspace" },
        { type: "System", id: "LIST" },
      ],
    }),

    // ----------------------------------------------------------- project people
    getSystemMembers: builder.query({
      query: (systemId) => ({
        url: `/systems/${systemId}/members`,
        method: "GET",
      }),
      providesTags: (result, error, systemId) => [
        { type: "SystemMember", id: `LIST:${systemId}` },
      ],
    }),

    addSystemMember: builder.mutation({
      query: ({ systemId, ...body }) => ({
        url: `/systems/${systemId}/members`,
        method: "POST",
        data: body,
      }),
      invalidatesTags: (result, error, { systemId }) => [
        { type: "SystemMember", id: `LIST:${systemId}` },
        { type: "System", id: systemId },
      ],
    }),

    // ----------------------------------------------------------------- versions
    getSystemVersions: builder.query({
      query: (systemId) => ({
        url: `/systems/${systemId}/versions`,
        method: "GET",
      }),
      providesTags: (result, error, systemId) => [
        { type: "Version", id: `LIST:${systemId}` },
      ],
    }),

    createSystemVersion: builder.mutation({
      query: ({ systemId, basedOnId }) => ({
        url: `/systems/${systemId}/versions`,
        method: "POST",
        data: { based_on_id: basedOnId ?? null },
      }),
      invalidatesTags: (result, error, { systemId }) => [
        { type: "Version", id: `LIST:${systemId}` },
        { type: "System", id: systemId },
      ],
    }),

    activateSystemVersion: builder.mutation({
      query: ({ systemId, versionId }) => ({
        url: `/systems/${systemId}/versions/${versionId}/activate`,
        method: "POST",
      }),
      invalidatesTags: (result, error, { systemId }) => [
        { type: "Version", id: `LIST:${systemId}` },
        { type: "System", id: systemId },
      ],
    }),

    // ------------------------------------------------------------------ sources
    getSourceCategories: builder.query({
      query: () => ({ url: "/source-categories", method: "GET" }),
      providesTags: [{ type: "SourceCategory", id: "LIST" }],
    }),

    getArtifacts: builder.query({
      queryFn: ({ systemId, ...arg } = {}, api, extraOptions, baseQuery) =>
        fetchAllPages(
          baseQuery,
          api,
          extraOptions,
          `/systems/${systemId}/artifacts`,
          arg,
        ),
      providesTags: (result, error, { systemId }) => [
        { type: "Artifact", id: `LIST:${systemId}` },
        ...(result?.items ?? []).map((artifact) => ({
          type: "Artifact",
          id: artifact.id,
        })),
      ],
    }),

    getArtifact: builder.query({
      query: ({ systemId, artifactId }) => ({
        url: `/systems/${systemId}/artifacts/${artifactId}`,
        method: "GET",
      }),
      providesTags: (result, error, { artifactId }) => [
        { type: "Artifact", id: artifactId },
      ],
    }),

    getFilePreview: builder.query({
      query: ({ systemId, artifactId }) => ({ url: `/systems/${systemId}/artifacts/${artifactId}/preview`, method: "GET" }),
    }),

    uploadArtifact: builder.mutation({
      query: ({
        systemId,
        file,
        sourceCategoryKey,
        systemVersionId,
        originMessageId,
        classification,
      }) => {
        const form = new FormData();
        form.append("file", file);
        form.append("source_category_key", sourceCategoryKey);
        if (systemVersionId) form.append("system_version_id", systemVersionId);
        if (originMessageId) form.append("origin_message_id", originMessageId);
        if (classification) form.append("classification", classification);

        return {
          url: `/systems/${systemId}/artifacts`,
          method: "POST",
          data: form,
        };
      },
      invalidatesTags: (result, error, { systemId }) => [
        { type: "Artifact", id: `LIST:${systemId}` },
        { type: "System", id: systemId },
        { type: "Lifecycle", id: systemId },
      ],
    }),
  }),
});

export async function connectProjectRepository(systemId, repository, token, toastContext) {
  const response = await axiosClient.post(`/systems/${systemId}/github/pat`, {
    repository_full_name: repository,
    token,
    base_branch: "development",
  }, { toastContext });
  return unwrapApi(response.data);
}

/** Streamed download is imperative: the browser needs the raw blob, not a cache. */
export async function downloadArtifactContent({ systemId, artifactId }) {
  const response = await axiosClient.get(
    `/systems/${systemId}/artifacts/${artifactId}/content`,
    { responseType: "blob" },
  );
  return response.data;
}

export const {
  useGetAllSystemsQuery,
  useGetSystemQuery,
  useGetProjectActivityQuery,
  useGetProjectActivityMessagesQuery,
  useGetProjectTokenUsageQuery,
  useCreateSystemMutation,
  useUpdateSystemMutation,
  useDeleteSystemMutation,
  useGetFilePreviewQuery,
  useGetRepositoryConnectionQuery,
  useGetWorkspaceMembersQuery,
  useAddWorkspaceMemberMutation,
  useUpdateWorkspaceMemberMutation,
  useRevokeWorkspaceMemberMutation,
  useGetSystemMembersQuery,
  useAddSystemMemberMutation,
  useGetSystemVersionsQuery,
  useCreateSystemVersionMutation,
  useActivateSystemVersionMutation,
  useGetSourceCategoriesQuery,
  useGetArtifactsQuery,
  useGetArtifactQuery,
  useUploadArtifactMutation,
} = systemsApi;
