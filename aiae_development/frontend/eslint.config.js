import js from "@eslint/js";
import globals from "globals";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import { defineConfig, globalIgnores } from "eslint/config";

export default defineConfig([
  globalIgnores(["dist"]),
  {
    files: ["**/*.{js,jsx}"],
    extends: [
      js.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
      parserOptions: { ecmaFeatures: { jsx: true } },
    },
  },
  {
    // These files deliberately export the state a piece starts in — the page
    // options a table offers, the files a wizard opens empty with — beside the
    // component that uses it, so each one can be lifted out on its own.
    files: [
      "src/util/Pagination.jsx",
      "src/Components/NewSystem/Inputs.jsx",
      "src/Components/NewSystem/Approvers.jsx",
      "src/Components/ToastNotifications.jsx",
    ],
    rules: {
      "react-refresh/only-export-components": [
        "error",
        {
          allowConstantExport: true,
          allowExportNames: [
            "usePagination",
            "PAGE_SIZES",
            "EMPTY_FILES",
            "defaultApprovers",
            "useToast",
            "NOTIFICATION_SCENARIOS",
            "TOAST_SCENARIO_KEYS",
          ],
        },
      ],
    },
  },
]);
