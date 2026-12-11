import { baseApi } from "../../app/api/baseApi";

export const notificationsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    getNotifications: builder.query({
      query: ({ systemId, unreadOnly = false, offset = 0, view = "inbox" }) => ({ url: "/notifications", params: { ...(systemId && { system_id: systemId }), unread_only: unreadOnly, view, limit: 20, offset } }),
      providesTags: ["Notification"],
    }),
    getNotification: builder.query({
      query: ({ id, view = "inbox", unreadOnly = false }) => ({ url: `/notifications/${id}`, params: { view, unread_only: unreadOnly } }),
    }),
    getNotificationCounts: builder.query({
      query: ({ systemId }) => ({ url: "/notifications/unread-count", params: systemId ? { system_id: systemId } : undefined }),
      providesTags: ["Notification"],
    }),
    markNotificationRead: builder.mutation({
      query: ({ id, isRead = true, notificationIds = [] }) => ({ url: `/notifications/${id}/read`, method: "PATCH", data: { is_read: isRead, notification_ids: notificationIds } }),
      invalidatesTags: ["Notification"],
    }),
    markNotificationsRead: builder.mutation({
      query: ({ systemId }) => ({ url: "/notifications/read-all", method: "POST", data: { ...(systemId && { system_id: systemId }) } }),
      invalidatesTags: ["Notification"],
    }),
  }),
});
export const { useLazyGetNotificationQuery, useGetNotificationsQuery, useGetNotificationCountsQuery, useMarkNotificationReadMutation, useMarkNotificationsReadMutation } = notificationsApi;
