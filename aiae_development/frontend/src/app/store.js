import { configureStore } from "@reduxjs/toolkit";
import { setupListeners } from "@reduxjs/toolkit/query";

import { baseApi } from "./api/baseApi";
import systemReducer from "../features/system/systemSlice";
import uiReducer from "../features/ui/uiSlice";

export const store = configureStore({
  reducer: {
    system: systemReducer,
    ui: uiReducer,

    [baseApi.reducerPath]: baseApi.reducer,
  },

  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware().concat(baseApi.middleware),

  devTools: import.meta.env.DEV,
});

setupListeners(store.dispatch);