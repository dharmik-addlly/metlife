import { baseApi } from "../../app/api/baseApi";

// One committed read can produce both a mutation result and a PostgreSQL hint.
// Use a bounded window so a burst of changes cannot postpone updates indefinitely.
let refreshTimer;
export function refreshNotifications(dispatch) {
  if (refreshTimer) return;
  refreshTimer = setTimeout(() => {
    refreshTimer = undefined;
    dispatch(baseApi.util.invalidateTags(["Notification", "ApprovalInbox"]));
  }, 200);
}

async function refreshAfterRead(_arg, { dispatch, queryFulfilled }) {
  try { await queryFulfilled; } catch { return; }
  refreshNotifications(dispatch);
}

export const notificationsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getNotifications: builder.query({
      query: ({ systemId, unreadOnly = false, offset = 0, view = "inbox" }) => ({ url: "/notifications", params: { ...(systemId && { system_id: systemId }), unread_only: unreadOnly, view, limit: 20, offset } }),
      providesTags: ["Notification"],
    }),
    getNotification: builder.query({
      query: ({ id }) => ({ url: `/notifications/${id}` }),
    }),
    getNotificationCounts: builder.query({
      query: ({ systemId }) => ({ url: "/notifications/unread-count", params: systemId ? { system_id: systemId } : undefined }),
      providesTags: ["Notification"],
    }),
    markNotificationRead: builder.mutation({
      query: ({ id, isRead = true, notificationIds = [] }) => ({ url: `/notifications/${id}/read`, method: "PATCH", data: { is_read: isRead, notification_ids: notificationIds } }),
      onQueryStarted: refreshAfterRead,
    }),
    markNotificationsRead: builder.mutation({
      query: ({ systemId }) => ({ url: "/notifications/read-all", method: "POST", data: { ...(systemId && { system_id: systemId }) } }),
      onQueryStarted: refreshAfterRead,
    }),
  }),
});
export const { useLazyGetNotificationQuery, useGetNotificationsQuery, useGetNotificationCountsQuery, useMarkNotificationReadMutation, useMarkNotificationsReadMutation } = notificationsApi;
