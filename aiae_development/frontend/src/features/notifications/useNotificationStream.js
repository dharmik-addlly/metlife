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
    let timeout;
    let disposed = false;
    let started = false;
    let live = false;
    const offline = () => {
      if (disposed) return;
      started = true;
      live = false;
      setStatus("offline");
    };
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
      if (!live && !document.hidden) refreshNotifications(dispatch);
    };
    const connect = () => {
      if (disposed || document.hidden) return;
      // A stalled handshake must not hide the badge or prevent session renewal.
      clearTimeout(timeout);
      timeout = setTimeout(offline, 1000);
      const stream = new EventSource(axiosClient.getUri({ url: "/notifications/events" }), { withCredentials: true });
      source = stream;
      stream.addEventListener("notifications-ready", ready);
      stream.addEventListener("notifications-offline", offline);
      stream.addEventListener("notifications-changed", changed);
      stream.onerror = () => {
        if (stream !== source) return;
        offline();
        // Native EventSource retries transient errors. REST can renew an expired session.
        if (stream.readyState === EventSource.CLOSED) reconnect = setTimeout(connect, 30000);
      };
    };
    const disconnect = () => {
      clearTimeout(timeout);
      clearTimeout(reconnect);
      source?.removeEventListener("notifications-ready", ready);
      source?.removeEventListener("notifications-offline", offline);
      source?.removeEventListener("notifications-changed", changed);
      source?.close();
      source = undefined;
    };
    const visibilityChanged = () => {
      if (document.hidden) {
        disconnect();
        live = false;
        setStatus("hidden");
      } else if (!source) {
        connect();
      }
    };
    window.addEventListener("aiae:workflow-changed", fallback);
    if (typeof EventSource !== "undefined") {
      document.addEventListener("visibilitychange", visibilityChanged);
      visibilityChanged();
    }
    return () => {
      disposed = true;
      document.removeEventListener("visibilitychange", visibilityChanged);
      window.removeEventListener("aiae:workflow-changed", fallback);
      disconnect();
    };
  }, [dispatch, userKey]);
  const live = status === "live";
  return {
    skip: !userKey || status === "starting",
    pollingInterval: status === "hidden" ? 0 : live ? retryFailedRead : 30000,
    skipPollingIfUnfocused: true,
    refetchOnFocus: status === "offline",
    refetchOnReconnect: status === "offline",
    refetchOnMountOrArgChange: true,
  };
}
