import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ArrowPathIcon, ArrowRightIcon, BellIcon, CheckIcon, XMarkIcon } from "@heroicons/react/24/outline";
import Drawer from "../util/Drawer";
import Dropdown from "../util/Dropdown";
import EmptyState from "../util/EmptyState";
import {
  useGetNotificationsQuery, useGetNotificationCountsQuery, useLazyGetNotificationQuery,
  useMarkNotificationReadMutation, useMarkNotificationsReadMutation,
} from "../features/notifications/notificationsApi";

const time = (value) => new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(new Date(value));
const labels = { approval_required: "Review and approval", changes_requested: "Revision requested", human_input_required: "Response required", workflow_attention: "Workflow requires attention", assignment_changed: "Assignment update" };
const stateLabel = (item) => item.state === "superseded" ? "Superseded" : item.state === "resolved" ? "Resolved" : item.requires_action ? "Action required" : "For your information";
const allowedPath = (href) => typeof href === "string" && (href.startsWith("/systems/") || href === "/settings");

export default function NotificationBell({ systemId, userKey }) {
  const [open, setOpen] = useState(false);
  const [history, setHistory] = useState(false);
  const [detail, setDetail] = useState(null);
  const [current, setCurrent] = useState(false);
  const [scopeOpen, setScopeOpen] = useState(false);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const root = useRef(null);
  const button = useRef(null);
  const operation = useRef(0);
  const mounted = useRef(true);
  const navigate = useNavigate();
  const scopedId = current ? systemId : undefined;
  const view = history ? "history" : "inbox";
  const args = { userKey, systemId: scopedId, unreadOnly: history ? false : unreadOnly, offset, view };
  const countQuery = useGetNotificationCountsQuery({ userKey, systemId: scopedId }, { skip: !userKey, pollingInterval: 30000, skipPollingIfUnfocused: true, refetchOnFocus: true, refetchOnReconnect: true });
  const query = useGetNotificationsQuery(args, { skip: !userKey || !(open || history), pollingInterval: 30000, skipPollingIfUnfocused: true, refetchOnFocus: true, refetchOnMountOrArgChange: true });
  const [getDetail, detailQuery] = useLazyGetNotificationQuery();
  const [markRead, markState] = useMarkNotificationReadMutation();
  const [markAll, allState] = useMarkNotificationsReadMutation();
  const count = countQuery.currentData?.unread ?? 0;
  const data = query.currentData;
  const needsAction = countQuery.currentData?.needs_action ?? 0;
  const busy = markState.isLoading || allState.isLoading || detailQuery.isFetching;
  const { refetch: refreshCount } = countQuery;
  const { refetch: refreshList } = query;

  useEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; operation.current += 1; };
  }, []);
  useEffect(() => {
    const changed = () => { if (userKey) refreshCount(); if (open || history) refreshList(); };
    window.addEventListener("aiae:workflow-changed", changed);
    return () => window.removeEventListener("aiae:workflow-changed", changed);
  }, [userKey, refreshCount, refreshList, open, history]);
  useEffect(() => {
    if (!open) return;
    const outside = (event) => {
      if (!root.current?.contains(event.target) && !event.target.closest("[data-dropdown-menu]")) setOpen(false);
    };
    const escape = (event) => {
      if (event.key === "Escape" && !scopeOpen) { setOpen(false); button.current?.focus(); }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open, scopeOpen]);
  useEffect(() => {
    if (open) root.current?.querySelector('[aria-label="Notification project scope"]')?.focus();
  }, [open]);
  const scopeKey = `${view}:${scopedId || "all"}:${unreadOnly}`;
  const [pageScope, setPageScope] = useState(scopeKey);
  if (pageScope !== scopeKey) { setPageScope(scopeKey); setOffset(0); }
  if (data && offset > 0 && offset >= data.total && !query.isFetching) {
    setOffset(Math.max(0, Math.ceil(data.total / 20) - 1) * 20);
  }

  const closeDetail = () => { operation.current += 1; setDetail(null); setError(""); };
  const navigateTo = (href) => {
    if (!allowedPath(href)) return;
    setDetail(null); setOpen(false); setHistory(false);
    navigate(href);
  };
  const read = async (item, inspect) => {
    const request = ++operation.current;
    setError("");
    try {
      const fresh = inspect ? await getDetail({ id: item.id, userKey, view, unreadOnly: args.unreadOnly }).unwrap() : item;
      if (!mounted.current || request !== operation.current) return;
      await markRead({ id: fresh.id, notificationIds: fresh.notification_ids, isRead: inspect || !item.read_at }).unwrap();
      if (!mounted.current || request !== operation.current) return;
      if (inspect) {
        if (!fresh.opens_details && allowedPath(fresh.href)) navigateTo(fresh.href);
        else { setOpen(false); setDetail(fresh); }
      }
    } catch {
      if (mounted.current && request === operation.current) setError("This notification could not be opened or updated. Refresh and try again.");
    }
  };
  const openSection = async (section) => {
    const request = ++operation.current;
    setError("");
    try {
      const fresh = await getDetail({ id: detail.id, userKey, view }).unwrap();
      if (!mounted.current || request !== operation.current) return;
      const destination = fresh.sections.find((item) => item.label === section.label && item.revision === section.revision && item.href);
      if (destination) navigateTo(destination.href);
      else { setDetail(fresh); setError("This section is no longer available from this notification. Review the updated details below."); }
    } catch { if (mounted.current) setError("Section availability could not be confirmed. Refresh and try again."); }
  };
  const markVisible = async () => {
    setError("");
    try { await markAll({ systemId: scopedId }).unwrap(); }
    catch { setError("Notifications could not be marked as read. Please try again."); }
  };
  const refresh = () => { setError(""); refreshCount(); refreshList(); };
  const content = <div className="flex min-h-0 flex-col">
    <div className="space-y-3 border-b border-line p-4">
      <div className="flex items-center gap-2">
        <div className="min-w-0 flex-1">
          <Dropdown field full ariaLabel="Notification project scope" label={current && systemId ? "Current project" : "All my projects"}
            selected={current && systemId ? "current" : "all"} onOpenChange={(value) => setScopeOpen(value)}
            items={[
              { id: "all", label: "All my projects", onSelect: () => { setCurrent(false); setError(""); } },
              ...(systemId ? [{ id: "current", label: "Current project", onSelect: () => { setCurrent(true); setError(""); } }] : []),
            ]} />
        </div>
        <button type="button" className="icon-btn shrink-0" aria-label="Refresh notifications" onClick={refresh}><ArrowPathIcon className="h-4 w-4" /></button>
      </div>
      {history ? <p className="text-ui text-ink-2">Read notifications move here 24 hours after they are first marked as read. Unread notifications remain in your inbox.</p>
        : <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="inline-flex gap-1" aria-label="Notification read filter">
            {[false, true].map((value) => <button type="button" key={String(value)} aria-pressed={unreadOnly === value} className={`rounded-ctl px-3 py-1.5 text-ui ${unreadOnly === value ? "bg-blue-50 font-semibold text-primary" : "text-ink-2 hover:bg-n-50"}`} onClick={() => setUnreadOnly(value)}>{value ? "Unread" : "All"}</button>)}
          </div>
          <span className="text-xs text-ink-3">Needs your action: {needsAction}</span>
        </div>}
      {!history && <button type="button" className="link text-ui disabled:opacity-50" disabled={busy || !count} onClick={markVisible}>Mark all as read</button>}
    </div>
    {(error || query.isError || countQuery.isError) && <div role="alert" className="border-b border-line px-4 py-3 text-ui text-danger-700">
      {error || "Notifications could not be refreshed. Any visible items are from the last successful update."} <button type="button" className="link" onClick={refresh}>Retry</button>
    </div>}
    <div className={history ? "min-h-0" : "max-h-[min(420px,55dvh)] overflow-y-auto"}>
      {!data && query.isFetching && <p className="p-5 text-center text-ui text-ink-2" role="status">Loading notifications…</p>}
      {data?.items.length === 0 && !query.isError && <div className="p-4"><EmptyState icon={BellIcon} size="sm" title={history ? "No notification history" : unreadOnly ? "No unread notifications" : "No notifications to display"}
        description={history ? "Notifications you have read will appear here after 24 hours." : "Assignment updates, review requests, and workflow updates will appear here."} className="border-0 bg-transparent" /></div>}
      <ul className="divide-y divide-line">
        {data?.items.map((item) => <li key={item.id} className={`flex items-start gap-1 p-3 transition-colors ${item.read_at ? "bg-surface" : "bg-blue-25"}`}>
          <button type="button" className="min-w-0 flex-1 rounded-ctl p-1 text-left hover:bg-n-50 focus-visible:outline-2 focus-visible:outline-primary" disabled={busy} onClick={() => read(item, true)}>
            <span className="flex items-center gap-2 text-xs text-ink-3"><span className="min-w-0 truncate">{item.project_name || "Workspace"}</span>{!item.read_at && <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary" aria-label="Unread" />}</span>
            <span className="mt-1 block break-words text-ui font-semibold text-ink">{item.title}</span>
            <span className="mt-1 block text-xs text-ink-2">{labels[item.kind]}{item.section_count > 1 ? ` · ${item.section_count} sections` : item.section_revision ? ` · ${item.section} · Version ${item.section_revision}` : ""}</span>
            {item.actor_email && <span className="mt-1 block truncate text-xs text-ink-3">Updated by {item.actor_email}</span>}
            <span className="mt-1 block text-xs text-ink-3">{time(item.occurred_at)} · {stateLabel(item)}</span>
          </button>
          {item.read_at && <button type="button" className="icon-btn shrink-0" disabled={busy} title="Mark as unread" aria-label={`Mark as unread: ${item.title}`} onClick={() => read(item, false)}><CheckIcon className="h-4 w-4 text-primary" /></button>}
        </li>)}
      </ul>
    </div>
    {data && data.total > 20 && <div className="flex items-center justify-between gap-2 border-t border-line p-3 text-ui">
      <button type="button" className="link disabled:opacity-50" disabled={!offset || query.isFetching} onClick={() => setOffset(Math.max(0, offset - 20))}>Newer</button>
      <span className="text-xs text-ink-3">{offset + 1}–{Math.min(offset + 20, data.total)} of {data.total}</span>
      <button type="button" className="link disabled:opacity-50" disabled={offset + 20 >= data.total || query.isFetching} onClick={() => setOffset(offset + 20)}>Older</button>
    </div>}
    {!history && <button type="button" className="link border-t border-line p-3 text-center text-ui" onClick={() => { setHistory(true); setOpen(false); setOffset(0); setError(""); }}>View notification history</button>}
  </div>;

  return <div ref={root} className="relative">
    <button ref={button} type="button" className="icon-btn icon-btn--chrome relative" aria-label={`Notifications${count ? `, ${count} unread` : ""}`} aria-haspopup="dialog" aria-expanded={open || history || Boolean(detail)}
      onClick={() => { operation.current += 1; setOpen(!open); setHistory(false); setDetail(null); setOffset(0); setError(""); }}>
      <BellIcon className="h-5 w-5" aria-hidden="true" />
      {count > 0 && <span aria-hidden="true" className="absolute -right-1 -top-1 min-w-4 rounded-full bg-danger-600 px-1 text-center text-[10px] leading-4 text-white">{count > 99 ? "99+" : count}</span>}
    </button>
    <span className="sr-only" aria-live="polite">{countQuery.currentData ? `${count} unread notifications` : ""}</span>
    {open && <div role="dialog" aria-label="Notifications" className="fixed left-3 right-3 top-16 z-50 max-w-[calc(100vw-24px)] sm:absolute sm:left-auto sm:right-0 sm:top-[calc(100%+8px)] sm:w-[380px] overflow-hidden rounded-card border border-line bg-surface text-ink shadow-lg">
      <div className="flex items-center justify-between border-b border-line px-4 py-3"><h2 className="type-section-title">Notifications</h2><button type="button" className="icon-btn" aria-label="Close notifications" onClick={() => { setOpen(false); button.current?.focus(); }}><XMarkIcon className="h-4 w-4" /></button></div>
      {content}
    </div>}
    {history && !detail && <Drawer title="Notification history" description="Read notifications from your projects." width={520} onClose={() => setHistory(false)} bodyClassName="!p-0">{content}</Drawer>}
    {detail && <Drawer title={labels[detail.kind]} description={detail.project_name || "Workspace"} width={540} onClose={closeDetail}>
      <div className="space-y-6">
        {error && <p role="alert" className="text-ui text-danger-700">{error}</p>}
        <div className="space-y-2"><p className="type-section-title">{detail.title}</p><p className="text-ui leading-relaxed text-ink-2">{detail.message}</p></div>
        {detail.reason && <section className="border-l-2 border-warning-600 pl-3"><h3 className="text-ui font-semibold">What happened</h3><p className="mt-2 text-ui leading-relaxed text-ink-2">{detail.reason}</p></section>}
        <dl className="grid grid-cols-2 gap-4 border-y border-line py-4 text-ui">
          <div><dt className="text-xs text-ink-3">Received</dt><dd className="mt-1 text-ink">{time(detail.occurred_at)}</dd></div>
          <div><dt className="text-xs text-ink-3">Status</dt><dd className="mt-1 text-ink">{stateLabel(detail)}</dd></div>
        </dl>
        {detail.sections.length > 0 && <section>
          <h3 className="mb-2 text-ui font-semibold">{detail.kind === "assignment_changed" ? "Section assignments" : "Related sections"}</h3>
          <ul className="divide-y divide-line rounded-ctl border border-line">
            {detail.sections.map((section, index) => <li key={`${section.label}:${index}`} className="flex items-center justify-between gap-3 p-3">
              <div className="min-w-0"><p className="text-ui font-medium">{section.label}</p>
                {section.revision && <p className="mt-1 text-xs text-ink-3">Version {section.revision}</p>}
                {section.previous_reviewers?.length > 0 && <p className="mt-1 text-xs text-ink-3">Previously assigned: {section.previous_reviewers.join(", ")}</p>}
                {section.reviewers?.length > 0 && <p className="mt-1 text-xs text-ink-2">Now assigned: {section.reviewers.join(", ")}</p>}
                {section.change && section.change !== "review" && <p className="mt-1 text-xs text-ink-3">{section.change === "assigned" ? "Assigned as reviewer" : "Reviewer assignment removed"}</p>}
              </div>
              {allowedPath(section.href) && <button type="button" className="btn btn--secondary btn--sm shrink-0" disabled={busy} onClick={() => openSection(section)}>Open section<ArrowRightIcon className="h-4 w-4" /></button>}
            </li>)}
          </ul>
        </section>}
        <section className="rounded-ctl border border-line bg-n-25 p-4"><h3 className="text-ui font-semibold">Next steps</h3><p className="mt-2 text-ui leading-relaxed text-ink-2">{detail.guidance}</p></section>
      </div>
    </Drawer>}
  </div>;
}
