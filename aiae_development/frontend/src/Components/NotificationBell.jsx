import { useCallback, useEffect, useId, useRef, useState } from "react";
import { useDispatch } from "react-redux";
import { useNavigate } from "react-router-dom";
import { ArrowLeftIcon, ArrowPathIcon, ArrowRightIcon, BellIcon, EnvelopeIcon, XMarkIcon } from "@heroicons/react/24/outline";
import Dropdown from "../util/Dropdown";
import EmptyState from "../util/EmptyState";
import axiosClient from "../app/api/axiosClient";
import {
  useGetNotificationsQuery, useGetNotificationCountsQuery, useLazyGetNotificationQuery,
  useMarkNotificationReadMutation, useMarkNotificationsReadMutation,
  notificationsApi,
} from "../features/notifications/notificationsApi";

const timestamp = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });
const shortTimestamp = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
const time = (value) => value && Number.isFinite(Date.parse(value)) ? timestamp.format(new Date(value)) : "";
const filters = [["inbox", "Inbox"], ["unread", "Unread"], ["history", "History"]];
const itemTitle = (item) => item.kind === "approval_required" && item.section ? item.section : item.title;
const stateLabel = (item) => {
  if (item.state === "superseded") return "Replaced";
  if (item.state === "resolved") return "Resolved";
  if (item.kind === "approval_required") return "Review needed";
  if (item.requires_action) return "Action needed";
  return "";
};
const allowedPath = (href) => typeof href === "string" && (href.startsWith("/systems/") || href === "/settings");
const icon = { strokeWidth: 1.75, "aria-hidden": true };

function NotificationSkeleton() {
  return <div role="status" className="divide-y divide-line">
    <span className="sr-only">Loading notifications</span>
    {[0, 1, 2].map((row) => <div aria-hidden="true" key={row} className="flex items-start gap-3 px-4 py-3 motion-safe:animate-pulse">
      <span className="mt-1.5 size-1.5 rounded-full bg-n-200" />
      <div className="space-y-2">
        <div className="h-3 w-40 max-w-[50vw] rounded bg-n-200" />
        <div className="h-2.5 w-28 rounded bg-n-100" />
      </div>
    </div>)}
  </div>;
}

export default function NotificationBell({ systemId, userKey }) {
  const [open, setOpen] = useState(false);
  const [filter, setFilter] = useState("inbox");
  const [detail, setDetail] = useState(null);
  const [current, setCurrent] = useState(false);
  const [scopeOpen, setScopeOpen] = useState(false);
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState("");
  const [openingId, setOpeningId] = useState(null);
  const [refreshing, setRefreshing] = useState(false);
  const root = useRef(null);
  const button = useRef(null);
  const inboxTab = useRef(null);
  const backButton = useRef(null);
  const previousRow = useRef(null);
  const headingId = useId();
  const operation = useRef(0);
  const mounted = useRef(true);
  const dispatch = useDispatch();
  const navigate = useNavigate();
  const scopedId = current ? systemId : undefined;
  const history = filter === "history";
  const unreadOnly = filter === "unread";
  const view = history ? "history" : "inbox";
  const args = { userKey, systemId: scopedId, unreadOnly, offset, view };
  const countQuery = useGetNotificationCountsQuery({ userKey, systemId: scopedId }, { skip: !userKey, pollingInterval: 30000, skipPollingIfUnfocused: true, refetchOnFocus: true, refetchOnReconnect: true });
  const globalCountQuery = useGetNotificationCountsQuery({ userKey }, { skip: !userKey, pollingInterval: 30000, skipPollingIfUnfocused: true, refetchOnFocus: true, refetchOnReconnect: true });
  const query = useGetNotificationsQuery(args, { skip: !userKey || !open, pollingInterval: 30000, skipPollingIfUnfocused: true, refetchOnFocus: true, refetchOnReconnect: true, refetchOnMountOrArgChange: true });
  const [getDetail, detailQuery] = useLazyGetNotificationQuery();
  const [markRead, markState] = useMarkNotificationReadMutation();
  const [markAll, allState] = useMarkNotificationsReadMutation();
  const scopedUnread = countQuery.currentData?.unread ?? 0;
  const count = globalCountQuery.currentData?.unread ?? scopedUnread;
  const otherProjectsUnread = Boolean(scopedId && count > scopedUnread && countQuery.currentData);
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
    const changed = () => dispatch(notificationsApi.util.invalidateTags(["Notification", "ApprovalInbox"]));
    window.addEventListener("aiae:workflow-changed", changed);
    let stream;
    let reconnect;
    const connect = () => {
      stream = new EventSource(axiosClient.getUri({ url: "/notifications/events" }), { withCredentials: true });
      stream.addEventListener("notifications-changed", changed);
      stream.onerror = () => {
        // EventSource handles ordinary reconnects. A failed authentication
        // handshake closes it, so allow the REST fallback to renew the session.
        if (stream.readyState === EventSource.CLOSED) {
          reconnect = setTimeout(connect, 30000);
        }
      };
    };
    if (userKey && typeof EventSource !== "undefined") connect();
    return () => {
      clearTimeout(reconnect);
      stream?.close();
      window.removeEventListener("aiae:workflow-changed", changed);
    };
  }, [dispatch, userKey]);
  const dismiss = useCallback(() => {
    operation.current += 1;
    setOpeningId(null);
    setScopeOpen(false);
    setDetail(null);
    previousRow.current = null;
    setOpen(false);
  }, []);
  const backToInbox = useCallback(() => {
    operation.current += 1;
    setOpeningId(null);
    setDetail(null);
    setError("");
  }, []);
  const showingDetail = Boolean(detail);
  useEffect(() => {
    if (!open) return;
    const outside = (event) => {
      if (!root.current?.contains(event.target) && !event.target.closest?.("[data-dropdown-menu]")) dismiss();
    };
    const escape = (event) => {
      if (event.key !== "Escape" || scopeOpen || event.defaultPrevented) return;
      event.preventDefault();
      if (showingDetail) backToInbox();
      else { dismiss(); button.current?.focus(); }
    };
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape);
    return () => { document.removeEventListener("pointerdown", outside); document.removeEventListener("keydown", escape); };
  }, [open, scopeOpen, showingDetail, dismiss, backToInbox]);
  useEffect(() => {
    if (!open) return;
    if (showingDetail) backButton.current?.focus();
    else {
      const row = previousRow.current;
      (row?.isConnected ? row : inboxTab.current)?.focus();
      previousRow.current = null;
    }
  }, [open, showingDetail]);
  const scopeKey = `${filter}:${scopedId || "all"}`;
  const [pageScope, setPageScope] = useState(scopeKey);
  if (pageScope !== scopeKey) { setPageScope(scopeKey); setOffset(0); }
  if (data && offset > 0 && offset >= data.total && !query.isFetching) {
    setOffset(Math.max(0, Math.ceil(data.total / 20) - 1) * 20);
  }

  const navigateTo = (href) => {
    if (!allowedPath(href)) return;
    dismiss();
    navigate(href);
  };
  const read = async (item, inspect) => {
    const request = ++operation.current;
    setError("");
    if (inspect) setOpeningId(item.id);
    try {
      const fresh = inspect ? await getDetail({ id: item.id, userKey }).unwrap() : item;
      if (!mounted.current || request !== operation.current) return;
      if (!inspect || !fresh.read_at) {
        await markRead({ id: fresh.id, notificationIds: fresh.notification_ids, isRead: inspect || !item.read_at }).unwrap();
      }
      if (!mounted.current || request !== operation.current) return;
      if (inspect) {
        if (allowedPath(fresh.href)) navigateTo(fresh.href);
        else setDetail(fresh);
      }
    } catch {
      if (mounted.current && request === operation.current) setError(inspect ? "Could not open this notification. Try again." : "Could not update this notification. Try again.");
    } finally {
      if (mounted.current && request === operation.current) setOpeningId(null);
    }
  };
  const openSection = async (section) => {
    const request = ++operation.current;
    setError("");
    try {
      const fresh = await getDetail({ id: detail.id, userKey }).unwrap();
      if (!mounted.current || request !== operation.current) return;
      const destination = fresh.sections.find((item) => item.label === section.label && item.revision === section.revision && allowedPath(item.href));
      if (destination) navigateTo(destination.href);
      else { setDetail(fresh); setError("This section is no longer available from this notification."); }
    } catch { if (mounted.current && request === operation.current) setError("Could not check this section. Try again."); }
  };
  const markVisible = async () => {
    setError("");
    try { await markAll({ systemId: scopedId }).unwrap(); }
    catch { setError("Notifications could not be marked as read. Please try again."); }
  };
  const refresh = async () => {
    setError("");
    setRefreshing(true);
    try {
      await Promise.allSettled([
        ...(!countQuery.isUninitialized ? [refreshCount()] : []),
        ...(scopedId && !globalCountQuery.isUninitialized ? [globalCountQuery.refetch()] : []),
        ...(!query.isUninitialized ? [refreshList()] : []),
      ]);
    } finally {
      if (mounted.current) setRefreshing(false);
    }
  };
  const selectScope = (next) => {
    operation.current += 1;
    setOpeningId(null);
    setCurrent(next);
    setError("");
  };
  const updating = countQuery.isFetching || globalCountQuery.isFetching || query.isFetching;
  const initialLoading = Boolean(!data && !query.isError);
  const hasUnread = scopedUnread > 0 || data?.items.some((item) => !item.read_at);
  const content = <div hidden={showingDetail} className={showingDetail ? "hidden" : "flex min-h-0 flex-col"}>
    <div className="flex min-h-10 shrink-0 flex-wrap items-center justify-between gap-x-2 border-b border-line px-4">
      <div role="group" aria-label="Notification view" className="flex items-center gap-3 sm:gap-4">
        {filters.map(([key, label]) => <button type="button" key={key} ref={filter === key ? inboxTab : null}
          aria-pressed={filter === key}
          className={`min-h-10 border-b-2 px-0.5 text-[13px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-primary ${filter === key ? "border-primary text-primary" : "border-transparent text-ink-2 hover:text-ink"}`}
          onClick={() => { operation.current += 1; setOpeningId(null); setFilter(key); setError(""); }}>{label}</button>)}
      </div>
      {systemId && <Dropdown ariaLabel="Notification project scope" label={scopedId ? "Current project" : "All my projects"}
        selected={scopedId ? "current" : "all"} onOpenChange={setScopeOpen}
        className="min-w-0 !w-auto !justify-start !px-1 !text-xs"
        items={[
          { id: "all", label: <span className="inline-flex items-center gap-2">All my projects{otherProjectsUnread && <>
            <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-primary" />
            <span className="sr-only">Unread notifications in other projects</span>
          </>}</span>, onSelect: () => selectScope(false) },
          { id: "current", label: "Current project", onSelect: () => selectScope(true) },
        ]} />}
    </div>
    {(error || query.isError) && <div role="alert" className="flex items-center justify-between gap-3 border-b border-line px-4 py-3 text-[13px] text-danger-700">
      <span>{error || (data ? "Could not refresh. Showing the last update." : "Could not load notifications.")}</span>
      <button type="button" className="link shrink-0" disabled={refreshing} onClick={refresh}>Retry</button>
    </div>}
    <div className="min-h-0 overflow-y-auto overscroll-contain">
      {initialLoading && <NotificationSkeleton />}
      {data?.items.length === 0 && !query.isError && <div className="p-4"><EmptyState icon={BellIcon} size="sm" title={history ? "No notification history" : unreadOnly ? "No unread notifications" : "No notifications to display"}
        description={history ? "Earlier workflow issues appear here alongside older read notifications." : undefined} className="border-0 bg-transparent" /></div>}
      <ul className="divide-y divide-line">
        {data?.items.map((item) => {
          const title = itemTitle(item);
          const status = stateLabel(item);
          const opening = openingId === item.id;
          const meta = [item.project_name || "Workspace", item.section_revision && `Version ${item.section_revision}`].filter(Boolean).join(" · ");
          const date = time(item.occurred_at);
          return <li key={item.id} className="flex items-center gap-1 pr-3 transition-colors hover:bg-n-25 focus-within:bg-n-25">
            <button type="button" className="grid min-w-0 flex-1 grid-cols-[6px_minmax(0,1fr)] items-start gap-x-3 px-4 py-3 text-left focus-visible:-outline-offset-2 focus-visible:outline-2 focus-visible:outline-primary"
              aria-busy={opening || undefined} aria-disabled={busy || Boolean(openingId)}
              onClick={(event) => {
                if (busy || openingId) return;
                previousRow.current = event.currentTarget;
                void read(item, true);
              }}>
              <span aria-hidden="true" className={`mt-2 size-1.5 rounded-full ${!item.read_at ? "bg-primary" : "invisible"}`} />
              <span className="min-w-0">
                <span className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-0.5">
                  <span className={`break-words text-ui text-ink ${item.read_at ? "font-medium" : "font-semibold"}`}>{title}</span>
                  {opening ? <span className="inline-flex items-center gap-1 text-xs text-ink-2"><ArrowPathIcon className="size-3 motion-safe:animate-spin" {...icon} />Opening…</span>
                    : status && <span className={`shrink-0 text-xs ${item.requires_action ? "font-medium text-primary" : "text-ink-3"}`}>{status}</span>}
                </span>
                <span className="mt-0.5 block break-words text-xs leading-4 text-ink-2">{meta}
                  {date && <> · <time dateTime={item.occurred_at} title={date} className="whitespace-nowrap">{shortTimestamp.format(new Date(item.occurred_at))}</time></>}
                </span>
                {!item.read_at && <span className="sr-only">Unread</span>}
              </span>
            </button>
            {item.read_at && !(item.kind === "workflow_attention" && item.state !== "active") && <button type="button" className="icon-btn shrink-0" disabled={busy || Boolean(openingId)} title="Mark as unread" aria-label={`Mark as unread: ${title}`} onClick={() => read(item, false)}><EnvelopeIcon className="size-4" {...icon} /></button>}
          </li>;
        })}
      </ul>
    </div>
    {!history && (needsAction > 0 || hasUnread) && <div className="flex min-h-10 shrink-0 items-center justify-between gap-3 border-t border-line bg-n-25 px-4 text-xs">
      <span className="text-ink-2">{needsAction > 0 ? `${needsAction} ${needsAction === 1 ? "action" : "actions"} needed` : ""}</span>
      {hasUnread && <button type="button" className="link min-h-9 whitespace-nowrap disabled:opacity-50"
        disabled={busy} onClick={markVisible}>Mark all as read</button>}
    </div>}
    {data && data.total > 20 && <div className="flex items-center justify-between gap-2 border-t border-line p-3 text-ui">
      <button type="button" className="link disabled:opacity-50" disabled={!offset || query.isFetching} onClick={() => setOffset(Math.max(0, offset - 20))}>Newer</button>
      <span className="text-xs text-ink-3">{offset + 1}–{Math.min(offset + 20, data.total)} of {data.total}</span>
      <button type="button" className="link disabled:opacity-50" disabled={offset + 20 >= data.total || query.isFetching} onClick={() => setOffset(offset + 20)}>Older</button>
    </div>}
  </div>;

  return <div ref={root} className="relative">
    <button ref={button} type="button" className="icon-btn icon-btn--chrome relative" aria-label={`Notifications${count ? `, ${count} unread` : ""}`} aria-haspopup="dialog" aria-expanded={open}
      onClick={() => {
        if (open) { dismiss(); return; }
        operation.current += 1;
        setFilter("inbox"); setOffset(0); setError(""); setOpen(true);
      }}>
      <BellIcon className="h-5 w-5" aria-hidden="true" />
      {count > 0 && <span aria-hidden="true" className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-primary px-1 text-center text-[10px] font-semibold leading-4 text-white">{count > 99 ? "99+" : count}</span>}
    </button>
    <span className="sr-only" aria-live="polite">{globalCountQuery.currentData ? `${count} unread notifications across all projects` : ""}</span>
    {open && <div role="dialog" aria-labelledby={headingId} className="fixed left-3 right-3 top-16 z-50 flex max-h-[min(590px,calc(100dvh-80px))] flex-col overflow-hidden rounded-card border border-line bg-surface text-ink shadow-lg sm:absolute sm:left-auto sm:right-0 sm:top-[calc(100%+8px)] sm:w-[424px]">
      <div className="flex shrink-0 items-center justify-between border-b border-line px-4 py-2">
        {showingDetail ? <button ref={backButton} type="button" className="link -ml-1 flex min-h-9 items-center gap-2 px-1 text-ui font-medium" onClick={backToInbox}>
          <ArrowLeftIcon className="size-4" {...icon} /> Back to notifications
        </button> : null}
        <h2 id={headingId} className={showingDetail ? "sr-only" : "type-section-title"}>Notifications</h2>
        <div className="flex items-center">
          {!showingDetail && <button type="button" className="icon-btn" aria-label="Refresh notifications" title="Refresh notifications" disabled={refreshing || updating} onClick={refresh}><ArrowPathIcon className={`size-4 ${refreshing ? "motion-safe:animate-spin" : ""}`} {...icon} /></button>}
          <button type="button" className="icon-btn" aria-label="Close notifications" onClick={() => { dismiss(); button.current?.focus(); }}><XMarkIcon className="size-4" {...icon} /></button>
        </div>
      </div>
      {content}
      {detail && <NotificationSummary notification={detail} error={error} busy={busy} onOpen={openSection} />}
    </div>}
  </div>;
}

function NotificationSummary({ notification, error, busy, onOpen }) {
  const { reason, message, guidance, project_name: project, occurred_at: received } = notification;
  const title = itemTitle(notification);
  const assignment = notification.kind === "assignment_changed";
  const sections = notification.sections.filter((section) => assignment || allowedPath(section.href) || section.label !== title);
  const meta = [
    project || "Workspace",
    notification.section_revision && `Version ${notification.section_revision}`,
    stateLabel(notification),
  ].filter(Boolean).join(" · ");
  const action = notification.requires_action && guidance && guidance !== message && guidance !== reason;
  return <div className="min-h-0 space-y-3 overflow-y-auto overscroll-contain p-4">
    <header>
      <h3 className="type-section-title [overflow-wrap:anywhere]">{title}</h3>
      <p className="mt-1 text-xs leading-5 text-ink-2">{meta}
        {time(received) && <> · <time dateTime={received}>{shortTimestamp.format(new Date(received))}</time></>}
      </p>
    </header>
    {error && <p role="alert" className="text-ui text-danger-700">{error}</p>}
    <p className="text-ui leading-5 text-ink-2 [overflow-wrap:anywhere]">{message}</p>
    {reason && reason !== message && <p className="text-ui leading-5 text-ink [overflow-wrap:anywhere]">{reason}</p>}
    {sections.length > 0 && <ul aria-label={assignment ? "Section assignments" : "Related sections"} className="divide-y divide-line border-y border-line">
      {sections.map((section, index) => <li key={`${section.label}:${index}`} className="flex items-start justify-between gap-3 py-2.5">
        <div className="min-w-0 text-ui leading-5 [overflow-wrap:anywhere]">
          <p className="font-medium text-ink">{section.label}</p>
          {section.revision && <p className="text-xs text-ink-2">Version {section.revision}</p>}
          {section.previous_reviewers?.length > 0 && <p className="text-xs text-ink-2">Previously assigned: {section.previous_reviewers.join(", ")}</p>}
          {section.reviewers?.length > 0 && <p className="text-xs text-ink-2">Now assigned: {section.reviewers.join(", ")}</p>}
          {section.change && section.change !== "review" && !section.reviewers?.length && <p className="text-xs text-ink-2">{section.change === "assigned" ? "Assigned as reviewer" : "Reviewer assignment removed"}</p>}
        </div>
        {allowedPath(section.href) && <button type="button" className="link inline-flex min-h-8 shrink-0 items-center gap-1.5 text-xs"
          aria-label={`Open ${section.label}`} disabled={busy} onClick={() => onOpen(section)}>Open<ArrowRightIcon className="size-3.5" {...icon} /></button>}
      </li>)}
    </ul>}
    {action && <p className="text-ui leading-5 text-ink-2 [overflow-wrap:anywhere]">{guidance}</p>}
  </div>;
}
