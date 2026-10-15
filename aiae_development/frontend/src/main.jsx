import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./assets/css/index.css";
import App from "./App.jsx";
import ErrorProbe from "./ErrorProbe";
import { initTheme } from "./Components/settings/ThemeEngine";

initTheme();

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <ErrorProbe>
        <App />
      </ErrorProbe>
    </BrowserRouter>
  </StrictMode>,
);
