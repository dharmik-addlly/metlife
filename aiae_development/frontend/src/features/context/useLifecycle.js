import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import { useGetLifecycleQuery } from "./contextApi";

/** Project access being active does not mean an agent is still doing work. */
export function lifecyclePollingInterval({ data, error }, projectStatus) {
  if (error) return 30000;
  if (data?.runs?.some((run) => (run.status === "queued" && !run.deferred) || run.status === "running")) return 2000;
  if (["paused", "archived", "deleted"].includes(projectStatus)) return 0;
  const approvals = data?.artifacts?.final_test_report?.approvals;
  const reachedFinalTesting = ["test", "uat", "release", "live", "monitoring"].includes(data?.current_stage);
  if (reachedFinalTesting && approvals?.length && approvals.every((approval) => approval.status === "approved")) return 0;
  return 30000;
}

export default function useLifecycle(systemId, projectStatus) {
  const { key: routeKey } = useLocation();
  const previousRoute = useRef(routeKey);
  const query = useGetLifecycleQuery(systemId, {
    skip: !systemId,
    pollingInterval: (entry) => lifecyclePollingInterval(entry, projectStatus),
    skipPollingIfUnfocused: true,
    refetchOnFocus: true,
    refetchOnReconnect: true,
    refetchOnMountOrArgChange: true,
  });
  const { refetch } = query;
  useEffect(() => {
    if (previousRoute.current === routeKey) return;
    previousRoute.current = routeKey;
    if (systemId) void refetch();
  }, [routeKey, systemId, refetch]);
  return query;
}
