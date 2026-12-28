import { useEffect, useState } from "react";
import { useDispatch } from "react-redux";
import axiosClient from "../../app/api/axiosClient";
import { notificationsApi, refreshNotifications } from "./notificationsApi";

const retryFailedRead = ({ error }) => error ? 30000 : 0;

/** Subscribe before the first count read, so changes during startup cannot be missed. */
export default function useNotificationStream(userKey) {
  const dispatch = useDispatch();
  const [status, setStatus] = useState(typeof EventSource === "undefined" ? "offline" : "starting");
  useEffect(() => {
    if (!userKey) return;
    let source;
    let reconnect;
    let disposed = false;
    let started = false;
    let live = false;
    const offline = () => {
      if (disposed) return;
      started = true;
      live = false;
      setStatus("offline");
    };
    // A stalled handshake must not hide the badge or prevent session renewal.
    const timeout = setTimeout(offline, 1000);
    const ready = () => {
      if (disposed) return;
      clearTimeout(timeout);
      // This stream carries hints, not replayable events. Catch up after a gap.
      if (started && !live) refreshNotifications(dispatch);
      started = live = true;
      setStatus("live");
    };
    const changed = () => {
      if (disposed) return;
      // An older server's first change hint starts the count query. Approvals
      // can already be on screen and still need their own invalidation.
      if (!started) dispatch(notificationsApi.util.invalidateTags(["ApprovalInbox"]));
      if (live) refreshNotifications(dispatch);
      else ready();
    };
    const fallback = () => {
      if (!live) refreshNotifications(dispatch);
    };
    const connect = () => {
      source = new EventSource(axiosClient.getUri({ url: "/notifications/events" }), { withCredentials: true });
      source.addEventListener("notifications-ready", ready);
      source.addEventListener("notifications-offline", offline);
      source.addEventListener("notifications-changed", changed);
      source.onerror = () => {
        offline();
        // Native EventSource retries transient errors. REST can renew an expired session.
        if (!disposed && source.readyState === EventSource.CLOSED) reconnect = setTimeout(connect, 30000);
      };
    };
    window.addEventListener("aiae:workflow-changed", fallback);
    if (typeof EventSource !== "undefined") connect();
    return () => {
      disposed = true;
      clearTimeout(timeout);
      clearTimeout(reconnect);
      source?.close();
      window.removeEventListener("aiae:workflow-changed", fallback);
    };
  }, [dispatch, userKey]);
  const live = status === "live";
  return {
    skip: !userKey || status === "starting",
    pollingInterval: live ? retryFailedRead : 30000,
    skipPollingIfUnfocused: true,
    refetchOnFocus: !live,
    refetchOnReconnect: !live,
    refetchOnMountOrArgChange: true,
  };
}
