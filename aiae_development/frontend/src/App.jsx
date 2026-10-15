import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import SignIn from "./Components/SignIn";
import Systems from "./Components/Systems";
import DashboardLayout from "./Components/Layout/DashboardLayout";
import { Spinner } from "./util/Loader";
const Approvals = lazy(() => import("./Components/Approvals"));
const Monitoring = lazy(() => import("./Components/Monitoring"));
const NewSystem = lazy(() => import("./Components/NewSystem/NewSystem"));
const SystemLayout = lazy(() => import("./Components/Layout/SystemLayout"));
const WorkspaceSettings = lazy(
  () => import("./Components/settings/WorkspaceSettings"),
);

function RouteFallback() {
  return (
    <div className="grid min-h-dvh place-items-center bg-page">
      <Spinner />
    </div>
  );
}

function App() {
  return (
    <Suspense fallback={<RouteFallback />}>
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
    </Suspense>
  );
}

export default App;
