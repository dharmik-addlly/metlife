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
    "SystemMember",
    "Version",
    "SourceCategory",
    "Artifact",
    "AgentRun",
    "Lifecycle",
    "Conversation",
    "Context",
    "Requirements",
    "Data",
    "Design",
    "Plan",
    "Build",
    "Testing",
    "Evidence",
  ],

  endpoints: () => ({}),
});
