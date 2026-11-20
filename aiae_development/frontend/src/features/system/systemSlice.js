import { createSlice } from "@reduxjs/toolkit";

const initialState = {
  selectedSystemId: null,
};

const systemSlice = createSlice({
  name: "system",
  initialState,

  reducers: {
    setSelectedSystem: (state, action) => {
      state.selectedSystemId = action.payload;
    },

    clearSelectedSystem: (state) => {
      state.selectedSystemId = null;
    },
  },
});

// Actions
export const {
  setSelectedSystem,
  clearSelectedSystem,
} = systemSlice.actions;

// Reducer used by store.js
export default systemSlice.reducer;