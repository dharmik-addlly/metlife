
/**
 * BUILD PLAN API
 * -----------------------------
 * Future backend integration reference.
 *
 * API endpoints are examples only.
 * Update the URLs when the backend is ready.
 *
 * HOW IT WORKS:
 * 1. Define API endpoints here.
 * 2. RTK Query generates React hooks.
 * 3. Import those hooks into JSX components.
 * 4. Use the returned data, loading, and error states.
 */

import { baseApi } from "../../app/api/baseApi";

// ========================================
// 1. API ENDPOINTS
// ========================================

export const planApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({

    // GET: Fetch Build Plan
    getBuildPlan: builder.query({
      query: (systemId) => ({
        url: `/systems/${systemId}/build-plan`,
        method: "GET",
      }),

      providesTags: (result, error, systemId) => [
        { type: "Plan", id: systemId },
      ],
    }),

    // POST: Generate Build Plan
    generateBuildPlan: builder.mutation({
      query: (systemId) => ({
        url: `/systems/${systemId}/build-plan/generate`,
        method: "POST",
      }),

      invalidatesTags: (result, error, systemId) =>
        error ? [] : [{ type: "Plan", id: systemId }],
    }),

    // POST: Approve Build Plan
    approveBuildPlan: builder.mutation({
      query: ({ systemId, approvedBy }) => ({
        url: `/systems/${systemId}/build-plan/approve`,
        method: "POST",
        data: { approvedBy },
      }),

      invalidatesTags: (result, error, { systemId }) =>
        error ? [] : [{ type: "Plan", id: systemId }],
    }),

  }),
});

// ========================================
// 2. AUTO-GENERATED HOOKS
// ========================================

export const {
  useGetBuildPlanQuery,
  useGenerateBuildPlanMutation,
  useApproveBuildPlanMutation,
} = planApi;


// ========================================
// 3. EXAMPLE: USING API IN BuildPlan.jsx
// ========================================

/*

import {
  useGetBuildPlanQuery,
  useGenerateBuildPlanMutation,
  useApproveBuildPlanMutation,
} from "../../../features/plan/planApi";

export default function BuildPlan({ system }) {

  // GET API
  const {
    data: buildPlan,
    isLoading,
    isError,
    error,
    refetch,
  } = useGetBuildPlanQuery(system.id, {
    skip: !system?.id,
  });

  // POST APIs
  const [generatePlan, generateState] =
    useGenerateBuildPlanMutation();

  const [approvePlan, approveState] =
    useApproveBuildPlanMutation();


  // GENERATE BUTTON
  const handleGenerate = async () => {
    try {
      const response = await generatePlan(system.id).unwrap();

      console.log("Plan generated:", response);

    } catch (error) {
      console.error("Generation failed:", error);
    }
  };


  // APPROVE BUTTON
  const handleApprove = async () => {
    try {
      const response = await approvePlan({
        systemId: system.id,
        approvedBy: "current-user-id",
      }).unwrap();

      console.log("Plan approved:", response);

    } catch (error) {
      console.error("Approval failed:", error);
    }
  };


  // LOADING STATE
  if (isLoading) {
    return <p>Loading Build Plan...</p>;
  }

  // ERROR STATE
  if (isError) {
    return (
      <div>
        <p>Failed to load Build Plan.</p>
        <button onClick={refetch}>Retry</button>
      </div>
    );
  }

  return (
    <div>
      <h1>Build Plan</h1>

      <p>{buildPlan?.name ?? "No plan available"}</p>

      <button
        onClick={handleGenerate}
        disabled={generateState.isLoading}
      >
        {generateState.isLoading
          ? "Generating..."
          : "Generate Build Plan"}
      </button>

      <button
        onClick={handleApprove}
        disabled={approveState.isLoading}
      >
        {approveState.isLoading
          ? "Approving..."
          : "Approve Build Plan"}
      </button>
    </div>
  );
}

*/
