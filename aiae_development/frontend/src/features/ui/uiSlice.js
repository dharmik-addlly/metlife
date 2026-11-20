import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  sidebarCollapsed: false,
  conversationOpen: false,
};

const uiSlice = createSlice({
  name: "ui",
  initialState,

  reducers: {
    toggleSidebar: (state) => {
      state.sidebarCollapsed = !state.sidebarCollapsed;
    },

    setSidebarCollapsed: (state, action) => {
      state.sidebarCollapsed = action.payload;
    },

    toggleConversation: (state) => {
      state.conversationOpen = !state.conversationOpen;
    },

    setConversationOpen: (state, action) => {
      state.conversationOpen = action.payload;
    },
  },
});

// Actions
export const {
  toggleSidebar,
  setSidebarCollapsed,
  toggleConversation,
  setConversationOpen,
} = uiSlice.actions;

// Default reducer export used by store.js
export default uiSlice.reducer;