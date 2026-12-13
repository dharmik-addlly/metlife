import { baseApi } from "../../app/api/baseApi";

export const authApi = baseApi.injectEndpoints({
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
    getBuildAlerts: builder.query({
      query: () => ({ url: "/workspace/build-alerts", method: "GET" }),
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
  useGetMeQuery,
  useLazyGetMeQuery,
  useLogoutMutation,
  useGetWorkspaceQuery,
  useGetBuildAlertsQuery,
  useGetWorkflowAlertsQuery,
} = authApi;
