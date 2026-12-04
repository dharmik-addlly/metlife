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
} = authApi;
