import { baseApi } from "../../app/api/baseApi";

const approvalInboxApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getApprovalInbox: builder.query({
      query: () => ({ url: "/workspace/approvals" }),
      providesTags: ["ApprovalInbox"],
    }),
  }),
});

export const { useGetApprovalInboxQuery } = approvalInboxApi;
