import { useMemo } from "react";
import { useGetWorkspaceQuery } from "../auth/authApi";
import { unwrapApi } from "../auth/authUtils";
import { useGetAllSystemsQuery, useGetSystemQuery } from "./systemsApi";
import { mapApiSystem, mapWorkspace } from "./systemMappers";

/** Every project the signed-in person can see, in the existing registry shape. */
export function useSystems({ skip = false } = {}) {
  const query = useGetAllSystemsQuery(undefined, { skip });
  const systems = useMemo(
    () => (query.data?.items ?? []).map(mapApiSystem),
    [query.data],
  );

  return {
    systems,
    rawSystems: query.data?.items ?? [],
    total: query.data?.total ?? 0,
    isLoading: query.isLoading,
    isFetching: query.isFetching,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  };
}

/** One project by UUID, used by the project shell and settings screens. */
export function useSystem(systemId) {
  const query = useGetSystemQuery(systemId, { skip: !systemId });
  const system = useMemo(
    () => (query.currentData ? mapApiSystem(unwrapApi(query.currentData)) : null),
    [query.currentData],
  );

  return {
    system,
    isLoading: query.isLoading || (!query.currentData && query.isFetching),
    isFetching: query.isFetching,
    isError: query.isError,
    error: query.error,
    refetch: query.refetch,
  };
}

/** The fixed regional workspace, in the shape the app bar already renders. */
export function useWorkspaceInfo() {
  const query = useGetWorkspaceQuery();
  return useMemo(() => mapWorkspace(unwrapApi(query.data)), [query.data]);
}
