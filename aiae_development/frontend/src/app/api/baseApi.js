import { createApi } from "@reduxjs/toolkit/query/react";
import { axiosBaseQuery } from "./axiosBaseQuery";

export const baseApi = createApi({
  reducerPath: "api",

  baseQuery: axiosBaseQuery,

  tagTypes: [
    "System",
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