import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useDispatch } from "react-redux";
import SignIn from "./Components/SignIn";
import Systems from "./Components/Systems";
import DashboardLayout from "./Components/Layout/DashboardLayout";
import PageLoader from "./util/PageLoader";
import { AZURE_BOARDS_ENABLED } from "./config/features";
import { ToastProvider } from './Components/ToastNotifications';
import { syncSystemDataFromPath } from "./data/mockData";
import RequireAuth from "./features/auth/RequireAuth";
import { useLazyGetMeQuery } from "./features/auth/authApi";
import { clearAuth, setAuthLoading, setUser } from "./features/auth/authSlice";
import { unwrapApi } from "./features/auth/authUtils";
const Approvals = lazy(() => import("./Components/Approvals"));
const Monitoring = lazy(() => import("./Components/Monitoring"));
const BoardsHub = lazy(() => import("./Components/AzureBoards/BoardsHub"));
const NewSystem = lazy(() => import("./Components/NewSystem/NewSystem"));
const SystemLayout = lazy(() => import("./Components/Layout/SystemLayout"));
const PlanningPage = lazy(() => import("./Components/System/Plan/PlanningPage"));
const PrototypePage = lazy(() => import("./Components/System/Design/PrototypePage"));
const WorkspaceSettings = lazy(
  () => import("./Components/settings/WorkspaceSettings"),
);

function Protected({ children }) {
  return <RequireAuth>{children}</RequireAuth>;
}

function App() {
  const { pathname } = useLocation();
  const dispatch = useDispatch();
  const [getMe] = useLazyGetMeQuery();

  // Point the mock-data façade at the project in the URL before any screen reads it.
  syncSystemDataFromPath(pathname);

  useEffect(() => {
    let active = true;
    dispatch(setAuthLoading());
    getMe()
      .unwrap()
      .then((payload) => {
        if (!active) return;
        const data = unwrapApi(payload);
        dispatch(setUser(data?.principal ?? data ?? null));
      })
      .catch(() => {
        if (active) dispatch(clearAuth());
      });
    return () => {
      active = false;
    };
  }, [dispatch, getMe]);

  return (
    <Suspense fallback={<PageLoader fullscreen />}>
      <ToastProvider>
        <Routes>
          <Route path="/" element={<SignIn />} />

          <Route path="/dashboard" element={<Navigate to="/systems" replace />} />
          <Route path="/systems" element={<Protected><DashboardLayout><Systems /></DashboardLayout></Protected>} />
          <Route path="/systems/:systemId" element={<Protected><SystemLayout /></Protected>} />
          <Route path="/systems/:systemId/planning" element={<Protected><DashboardLayout><PlanningPage /></DashboardLayout></Protected>} />
          <Route path="/systems/:systemId/prototype" element={<Protected><DashboardLayout><PrototypePage /></DashboardLayout></Protected>} />
          <Route path="/systems/:systemId/:moduleId" element={<Protected><SystemLayout /></Protected>} />
          <Route path="/systems/:systemId/:moduleId/:viewId" element={<Protected><SystemLayout /></Protected>} />
          <Route path="/systems/new" element={<Protected><DashboardLayout><NewSystem /></DashboardLayout></Protected>} />
          <Route path="/approvals" element={<Protected><DashboardLayout><Approvals /></DashboardLayout></Protected>} />
          <Route path="/monitoring" element={<Protected><DashboardLayout><Monitoring /></DashboardLayout></Protected>} />
          {/* Azure Boards is switched off for now (see config/features.js). */}
          {AZURE_BOARDS_ENABLED ? (
            <>
              <Route path="/boards" element={<Protected><DashboardLayout><BoardsHub /></DashboardLayout></Protected>} />
              <Route path="/boards/:systemId" element={<Protected><DashboardLayout><BoardsHub /></DashboardLayout></Protected>} />
            </>
          ) : (
            <Route path="/boards/*" element={<Navigate to="/systems" replace />} />
          )}
          <Route path="/settings" element={<Protected><DashboardLayout><WorkspaceSettings /></DashboardLayout></Protected>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ToastProvider>
    </Suspense>
  );
}

export default App;
