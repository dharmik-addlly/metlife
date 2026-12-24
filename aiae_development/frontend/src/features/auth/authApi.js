import { baseApi } from "../../app/api/baseApi";

const authApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getMe: builder.query({
      query: () => ({ url: "/auth/me", method: "GET" }),
      providesTags: ["Me"],
    }),
    logout: builder.mutation({
      query: () => ({
        url: "/auth/logout",
        method: "POST",
      }),
      invalidatesTags: ["Me", "System"],
    }),
    getWorkflowAlerts: builder.query({
      query: () => ({ url: "/workspace/workflow-alerts", method: "GET" }),
    }),
    getWorkspace: builder.query({
      query: () => ({ url: "/workspace", method: "GET" }),
      providesTags: ["Workspace"],
    }),
  }),
});

export const {
  useLazyGetMeQuery,
  useLogoutMutation,
  useGetWorkspaceQuery,
  useGetWorkflowAlertsQuery,
} = authApi;
