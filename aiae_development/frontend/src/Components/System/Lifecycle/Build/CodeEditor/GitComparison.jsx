import { useId, useRef, useState } from "react";
import {
  ArrowPathIcon,
  ArrowsRightLeftIcon,
  ArrowTopRightOnSquareIcon,
  ChevronDownIcon,
  XMarkIcon,
} from "@heroicons/react/24/outline";
import Dropdown from "../../../../../util/Dropdown.jsx";

const statusLabels = {
  added: ["Added", "text-success-700"],
  modified: ["Modified", "text-warning-700"],
  changed: ["Modified", "text-warning-700"],
  removed: ["Deleted", "text-danger-700"],
  deleted: ["Deleted", "text-danger-700"],
  renamed: ["Renamed", "text-primary"],
  copied: ["Copied", "text-primary"],
};

function BranchField({ label, branches, value, onChange, disabled }) {
  const id = useId();
  return (
    <div className="flex min-w-0 flex-1 items-center gap-1.5">
      <label htmlFor={id} className="shrink-0 text-[12px] font-medium text-ink-2">
        {label}
      </label>
      <div className="min-w-0 flex-1">
        <Dropdown
          id={id}
          ariaLabel={`${label} branch`}
          ariaDescribedBy={`${id}-value`}
          label={<span id={`${id}-value`} title={value}>{value || "Select branch"}</span>}
          field
          full
          searchable
          searchPlaceholder={`Search ${label.toLowerCase()} branches`}
          emptySearchText="No matching branches."
          className="btn--sm"
          disabled={disabled}
          selected={value}
          items={branches.map(({ name, sha }) => ({
            id: name,
            label: name,
            detail: sha?.slice(0, 8),
            wrapLabel: true,
            onSelect: () => onChange(name),
          }))}
        />
      </div>
    </div>
  );
}

export function GitComparisonControls({
  branches = [], base, head, onBaseChange, onHeadChange, onCompare, onReset,
  busy, error, onBrowse, onRefresh,
}) {
  const baseBranch = branches.find((branch) => branch.name === base);
  const headBranch = branches.find((branch) => branch.name === head);
  const sameCommit = baseBranch?.sha && baseBranch.sha === headBranch?.sha;
  const ready = baseBranch && headBranch && !sameCommit && base !== head;
  const swap = () => {
    onBaseChange(head);
    onHeadChange(base);
  };

  return (
    <div role="group" aria-label="GitHub branches" className="min-w-0 px-4 py-2 sm:px-5" aria-busy={busy}>
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex min-w-0 flex-[1_1_22rem] items-center gap-1.5">
          <BranchField label="Base" branches={branches} value={base} onChange={onBaseChange} disabled={busy || !branches.length} />
          <button type="button" className="icon-btn h-7 w-7" aria-label="Swap branches" title="Swap branches"
            disabled={busy || !baseBranch || !headBranch || base === head} onClick={swap}>
            <ArrowsRightLeftIcon aria-hidden="true" className="size-4" />
          </button>
          <BranchField label="Head" branches={branches} value={head} onChange={onHeadChange} disabled={busy || !branches.length} />
        </div>
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
          <button type="button" className="btn btn--primary btn--sm"
            disabled={busy || !ready} onClick={() => onCompare(base, head)}>
            Compare
          </button>
          <button type="button" className="btn btn--secondary btn--sm"
            disabled={busy || !headBranch} onClick={() => onBrowse(head)}>
            Browse branch
          </button>
          <button type="button" className="icon-btn h-7 w-7" title="Refresh branches" aria-label="Refresh branches"
            disabled={busy} onClick={() => onRefresh()}>
            <ArrowPathIcon aria-hidden="true" className="size-4" />
          </button>
          {onReset && (
            <button type="button" className="link text-[13px] font-medium" onClick={onReset} disabled={busy}>
              Saved build
            </button>
          )}
        </div>
      </div>
      {error ? <p role="alert" className="mt-1 text-[13px] text-danger-700">{error}</p>
        : busy ? <p role="status" className="mt-1 text-[12px] text-ink-3">Loading GitHub source…</p>
        : !branches.length ? <p role="status" className="mt-1 text-[12px] text-ink-3">This repository has no branches yet.</p>
        : sameCommit && (
          <p role="status" className="mt-1 text-[12px] text-ink-3">
            Both selections point to commit <span className="font-mono">{baseBranch.sha.slice(0, 8)}</span>.
          </p>
        )}
    </div>
  );
}

function FileStatus({ file }) {
  const [label, color] = statusLabels[file.status] ?? [file.status, "text-ink-2"];
  return (
    <span className="inline-flex shrink-0 items-center gap-2 text-[12px]">
      <span className={color}>{label}</span>
      <span className="font-mono text-success-700">+{file.additions}</span>
      <span className="font-mono text-danger-700">−{file.deletions}</span>
    </span>
  );
}

function githubLinks(url, pinnedSha) {
  try {
    const parsed = new URL(url);
    const [owner, repo, section] = parsed.pathname.split("/").slice(1);
    if (parsed.origin !== "https://github.com" || parsed.username || parsed.password ||
      !owner || !repo || !["compare", "tree", "commit"].includes(section)) return {};
    const root = `${parsed.origin}/${owner}/${repo}`;
    const page = /^[a-f\d]{40}$/i.test(pinnedSha) ? `${root}/tree/${pinnedSha}` : parsed.href;
    return { page, commits: `${root}/commit/` };
  } catch {
    // An invalid link must never prevent local comparison review.
  }
  return {};
}

function CommitRow({ commit, commitUrl }) {
  const [subject, ...details] = commit.message.split("\n");
  const body = details.join("\n").trim();
  const date = new Date(commit.date);
  const sha = commit.sha.slice(0, 8);
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1 border-b border-line px-3 py-2 last:border-0">
      <div className="min-w-0 flex-[1_1_16rem]">
        <p className="wrap-anywhere text-[13px] font-medium text-ink">{subject || "Commit"}</p>
        {body && (
          <details className="mt-1 text-[12px] text-ink-2">
            <summary className="link cursor-pointer">Full message</summary>
            <p className="mt-1 whitespace-pre-wrap wrap-anywhere">{body}</p>
          </details>
        )}
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[12px] text-ink-3">
          <span className="wrap-anywhere">{commit.author}</span>
          <time dateTime={commit.date}>{date.toLocaleString()}</time>
        </p>
      </div>
      {commitUrl && /^[a-f\d]{40}$/i.test(commit.sha) ? (
        <a href={commitUrl + commit.sha} target="_blank" rel="noopener noreferrer"
          aria-label={`Open commit ${sha} on GitHub`} className="link inline-flex items-center gap-1 font-mono text-[12px]">
          {sha}<ArrowTopRightOnSquareIcon className="size-3.5" aria-hidden="true" />
        </a>
      ) : <span className="font-mono text-[12px] text-ink-3">{sha}</span>}
    </li>
  );
}

export function GitComparisonSummary({ comparison, activeId, onOpen, history, branch }) {
  const [panel, setPanel] = useState(null);
  const panelId = useId();
  const toolbar = useRef(null);
  if (!comparison && !history && !branch) return null;
  const source = branch ?? history;
  const files = comparison?.files ?? [];
  const commits = comparison?.commits ?? history?.commits ?? [];
  const links = githubLinks(comparison?.html_url ?? source?.html_url, comparison ? null : source?.sha);
  const expanded = (panel === "files" ? files : commits).length ? panel : null;
  const active = files.find((file) => file.path === activeId);
  const totals = files.reduce((result, file) => ({
    additions: result.additions + file.additions,
    deletions: result.deletions + file.deletions,
  }), { additions: 0, deletions: 0 });
  const close = () => {
    toolbar.current?.querySelector('button[aria-expanded="true"]')?.focus();
    setPanel(null);
  };
  const open = (path) => {
    close();
    onOpen(path);
  };

  return (
    <section aria-label={comparison ? "Comparison summary" : "Branch history"}
      className="min-w-0 px-4 pb-2 text-[12px] text-ink-2 sm:px-5"
      onKeyDown={(event) => {
        if (expanded && event.key === "Escape") {
          event.stopPropagation();
          close();
        }
      }}>
      <div ref={toolbar} className="flex flex-wrap items-center gap-x-3 gap-y-1">
        {!comparison && source?.sha && (
          <span className="font-mono" title={source.sha}>{source.sha.slice(0, 8)}</span>
        )}
        {(comparison ? ["files", "commits"] : ["commits"]).map((key) => {
          if (!comparison && (history?.loading || history?.error)) return null;
          const count = key === "files" ? files.length : commits.length;
          const label = key === "files" ? "changed file" : "commit";
          return (
            <button type="button" key={key} aria-expanded={expanded === key} aria-controls={panelId}
              disabled={!count} onClick={() => setPanel(expanded === key ? null : key)}
              className="link inline-flex items-center gap-1 font-medium disabled:cursor-default disabled:text-ink-3">
              {count} {label}{count === 1 ? "" : "s"}
              {count > 0 && <ChevronDownIcon aria-hidden="true" className={`size-3.5 ${expanded === key ? "rotate-180" : ""}`} />}
            </button>
          );
        })}
        {source?.skippedCount > 0 && <span role="status" className="text-ink-2">
          {source.skippedCount} {source.skippedCount === 1 ? "file" : "files"} skipped due to format, access or size limits
        </span>}
        {!comparison && history?.loading && <span role="status">Loading commits…</span>}
        {!comparison && history?.error && <span role="alert" className="text-danger-700">{history.error}</span>}
        {comparison && <>
          <span className="font-mono text-success-700">+{totals.additions}</span>
          <span className="font-mono text-danger-700">−{totals.deletions}</span>
          <span title={`Merge base ${comparison.merge_base_sha}`}>{comparison.ahead_by} ahead · {comparison.behind_by} behind</span>
        </>}
        {active && <span className="inline-flex items-center gap-1.5 border-l border-line pl-3">
          <span className="text-ink-3">Open file</span><FileStatus file={active} />
        </span>}
        {links.page && <a href={links.page} target="_blank" rel="noopener noreferrer"
          className="link inline-flex items-center gap-1">
          View on GitHub <ArrowTopRightOnSquareIcon className="size-3.5" aria-hidden="true" />
        </a>}
      </div>
      <div id={panelId} hidden={!expanded} className="mt-1 rounded-ctl border border-line bg-n-25">
        {expanded && (
          <>
            <div className="flex items-center justify-between border-b border-line px-3 py-1">
              <span className="font-semibold text-ink">{expanded === "files" ? "Changed files" : "Commits"}</span>
              <button type="button" className="icon-btn h-6 w-6" aria-label="Close comparison details" onClick={close}>
                <XMarkIcon className="size-4" aria-hidden="true" />
              </button>
            </div>
            <ul className="max-h-[min(28vh,16rem)] overflow-y-auto overscroll-contain">
              {expanded === "files" ? files.map((file) => (
                <li key={file.path}>
                  <button type="button" aria-current={activeId === file.path ? "true" : undefined}
                    onClick={() => open(file.path)}
                    className="flex w-full flex-wrap items-center justify-between gap-x-3 gap-y-1 border-b border-line px-3 py-2 text-left hover:bg-n-100 aria-current:bg-blue-50">
                    <span className="min-w-0 flex-[1_1_14rem] wrap-anywhere font-mono text-ink">
                      {file.previous_path && <span className="text-ink-3">{file.previous_path} → </span>}
                      {file.path}
                      {file.unavailable_reason && <span className="block font-sans text-ink-3">{file.unavailable_reason}</span>}
                    </span>
                    <FileStatus file={file} />
                  </button>
                </li>
              )) : commits.map((commit) => <CommitRow key={commit.sha} commit={commit} commitUrl={links.commits} />)}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
