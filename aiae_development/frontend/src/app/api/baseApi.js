import { createApi } from "@reduxjs/toolkit/query/react";
import { axiosBaseQuery } from "./axiosBaseQuery";

export const baseApi = createApi({
  reducerPath: "api",

  baseQuery: axiosBaseQuery,

  tagTypes: [
    "Notification",
    "ApprovalInbox",
    "Me",
    "Workspace",
    "WorkspaceMember",
    "System",
    "SourceCategory",
    "Artifact",
    "AgentRun",
    "Lifecycle",
    "Conversation",
    "Build",
  ],

  endpoints: () => ({}),
});
