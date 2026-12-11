import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./assets/css/index.css";
import App from "./App.jsx";
import { initTheme } from "./Components/settings/ThemeEngine";
import { Provider } from "react-redux";
import { store } from "./app/store";
import { setFeedbackAccount } from "./features/notifications/workflowFeedback";

store.subscribe(() => setFeedbackAccount(store.getState().auth.user?.user_id));

initTheme();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <Provider store={store}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </Provider>
  </StrictMode>,
);
