import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  user: null,
  status: "idle", // idle | loading | authenticated | anonymous
};

const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    setUser(state, action) {
      state.user = action.payload;
      state.status = action.payload ? "authenticated" : "anonymous";
    },
    setAuthLoading(state) {
      state.status = "loading";
    },
    clearAuth(state) {
      state.user = null;
      state.status = "anonymous";
    },
  },
});

export const { setUser, setAuthLoading, clearAuth } = authSlice.actions;
export const selectAuthUser = (state) => state.auth.user;
export const selectAuthStatus = (state) => state.auth.status;
export default authSlice.reducer;
