import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import SignIn from "./Components/SignIn";
import Systems from "./Components/Systems";
import DashboardLayout from "./Components/Layout/DashboardLayout";
import PageLoader from "./util/PageLoader";
import { AZURE_BOARDS_ENABLED } from "./config/features";
import { ToastProvider } from './Components/ToastNotifications';
import { syncSystemDataFromPath } from "./data/mockData";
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

function App() {
  const { pathname } = useLocation();
  // Point the mock-data façade at the project in the URL before any screen reads it.
  syncSystemDataFromPath(pathname);

  return (
    <Suspense fallback={<PageLoader fullscreen />}>
      <ToastProvider>
        <Routes>
          <Route path="/" element={<SignIn />} />

          <Route path="/dashboard" element={<Navigate to="/systems" replace />} />
          <Route
            path="/systems"
            element={
              <DashboardLayout>
                <Systems />
              </DashboardLayout>
            }
          />
          <Route path="/systems/:systemId" element={<SystemLayout />} />
          <Route path="/systems/:systemId/planning" element={<DashboardLayout><PlanningPage /></DashboardLayout>} />
          <Route path="/systems/:systemId/prototype" element={<DashboardLayout><PrototypePage /></DashboardLayout>} />
          <Route path="/systems/:systemId/:moduleId" element={<SystemLayout />} />
          <Route
            path="/systems/:systemId/:moduleId/:viewId"
            element={<SystemLayout />}
          />
          <Route
            path="/systems/new"
            element={
              <DashboardLayout>
                <NewSystem />
              </DashboardLayout>
            }
          />
          <Route
            path="/approvals"
            element={
              <DashboardLayout>
                <Approvals />
              </DashboardLayout>
            }
          />
          <Route
            path="/monitoring"
            element={
              <DashboardLayout>
                <Monitoring />
              </DashboardLayout>
            }
          />
          {/* Azure Boards is switched off for now (see config/features.js). */}
          {AZURE_BOARDS_ENABLED ? (
            <>
              <Route
                path="/boards"
                element={
                  <DashboardLayout>
                    <BoardsHub />
                  </DashboardLayout>
                }
              />
              <Route
                path="/boards/:systemId"
                element={
                  <DashboardLayout>
                    <BoardsHub />
                  </DashboardLayout>
                }
              />
            </>
          ) : (
            <Route path="/boards/*" element={<Navigate to="/systems" replace />} />
          )}
          <Route
            path="/settings"
            element={
              <DashboardLayout>
                <WorkspaceSettings />
              </DashboardLayout>
            }
          />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </ToastProvider>
    </Suspense>
  );
}

export default App;
