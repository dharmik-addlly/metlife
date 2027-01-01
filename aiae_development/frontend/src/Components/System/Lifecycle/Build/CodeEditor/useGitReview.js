import { useEffect, useRef, useState } from "react";
import { baseApi } from "../../../../../app/api/baseApi.js";
import { getErrorMessage, unwrapApi } from "../../../../../features/auth/authUtils.js";

const gitApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    gitBranches: builder.query({
      query: (systemId) => ({ url: `/systems/${systemId}/github/branches` }),
      transformResponse: unwrapApi,
      keepUnusedDataFor: 0,
    }),
    gitBranchSource: builder.query({
      query: ({ systemId, sha }) => ({ url: `/systems/${systemId}/github/branch-source`, params: { sha } }),
      transformResponse: unwrapApi,
      keepUnusedDataFor: 0,
    }),
    gitComparison: builder.query({
      query: ({ systemId, base, head }) => ({ url: `/systems/${systemId}/github/compare`, params: { base, head } }),
      transformResponse: unwrapApi,
      keepUnusedDataFor: 0,
    }),
    gitCommits: builder.query({
      query: ({ systemId, sha }) => ({ url: `/systems/${systemId}/github/commits`, params: { sha } }),
      transformResponse: unwrapApi,
      keepUnusedDataFor: 0,
    }),
  }),
});

const statuses = { added: "A", removed: "D", deleted: "D", modified: "M", renamed: "R", copied: "C", changed: "M" };

function editorFile(file) {
  const split = file.path.lastIndexOf("/") + 1;
  return {
    id: file.path, name: file.path.slice(split), dir: file.path.slice(0, split),
    before: file.before, after: file.after ?? file.content, status: statuses[file.status],
    previousPath: file.previous_path, unavailable: file.unavailable_reason,
  };
}

export function useGitReview(systemId, repositoryOnly) {
  const connected = Boolean(systemId);
  const [shown, setShown] = useState(repositoryOnly);
  const inventory = gitApi.useGitBranchesQuery(systemId, { skip: !connected || !shown });
  const [loadSource] = gitApi.useLazyGitBranchSourceQuery();
  const [compare] = gitApi.useLazyGitComparisonQuery();
  const [active, setActive] = useState(null);
  const [choices, setChoices] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(null);
  useEffect(() => () => { pending.current?.abort(); pending.current = null; }, []);

  const branches = inventory.currentData?.branches ?? [];
  const available = (name) => branches.find((branch) => branch.name === name);
  const base = available(choices.base)?.name ?? available(inventory.currentData?.default_branch)?.name ?? branches[0]?.name ?? "";
  const development = available(inventory.currentData?.development_branch);
  const baseSha = available(base)?.sha;
  const head = available(choices.head)?.name ??
    (development?.sha !== baseSha ? development?.name : undefined) ??
    branches.find((branch) => branch.sha !== baseSha)?.name ?? development?.name ?? base;
  const history = gitApi.useGitCommitsQuery({ systemId, sha: active?.branch?.sha }, { skip: !active?.branch });

  const load = async (baseName, headName) => {
    const target = available(headName);
    const origin = available(baseName);
    if (!target || (baseName && (!origin || origin.sha === target.sha))) return;
    pending.current?.abort();
    setError("");
    setBusy(true);
    const request = origin
      ? compare({ systemId, base: origin.sha, head: target.sha })
      : loadSource({ systemId, sha: target.sha });
    pending.current = request;
    try {
      const result = await request.unwrap();
      if (pending.current !== request) return;
      if (!Array.isArray(result.files) || (!origin && result.sha !== target.sha)) {
        throw new Error("The repository returned a different revision. Refresh branches and try again.");
      }
      setActive({
        key: origin ? `${origin.name}:${origin.sha}:${target.name}:${target.sha}` : `${target.name}:${target.sha}`,
        branch: origin ? null : { ...target, skippedCount: result.skipped_count },
        comparison: origin ? { ...result, base: origin.name, head: target.name } : null,
        files: result.files.map(editorFile),
      });
    } catch (failure) {
      if (pending.current === request) setError(getErrorMessage(failure, "Unable to load this revision. Refresh branches and try again."));
    } finally {
      if (pending.current === request) {
        pending.current = null;
        setBusy(false);
      }
    }
  };

  const reset = () => {
    pending.current?.abort();
    pending.current = null;
    setBusy(false);
    setError("");
    setActive(null);
    setShown(false);
    setChoices({});
  };
  return {
    connected, shown, active, branches, base, head,
    busy: busy || inventory.isFetching,
    error: error || (inventory.isError ? getErrorMessage(inventory.error, "Could not load branches.") : ""),
    history: { ...active?.branch, commits: history.currentData?.commits ?? [], loading: history.isFetching,
      error: history.isError ? getErrorMessage(history.error, "Could not load commit history.") : "" },
    onBaseChange: (name) => { setError(""); setChoices((current) => ({ ...current, base: name })); },
    onHeadChange: (name) => { setError(""); setChoices((current) => ({ ...current, head: name })); },
    onCompare: (from = base, to = head) => load(from, to),
    onBrowse: (name = head) => load(null, name),
    onRefresh: () => { setError(""); inventory.refetch(); },
    onReset: repositoryOnly ? undefined : reset,
    onShow: () => setShown(true),
  };
}
