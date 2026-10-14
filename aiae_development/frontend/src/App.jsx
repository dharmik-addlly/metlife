import { Navigate, Route, Routes } from "react-router-dom";
import Approvals from "./Components/Approvals";
import Monitoring from "./Components/Monitoring";
import NewSystem from "./Components/NewSystem/NewSystem";
import SignIn from "./Components/SignIn";
import Systems from "./Components/Systems";
import SystemLayout from "./Components/Layout/SystemLayout";
import WorkspaceSettings from "./Components/settings/WorkspaceSettings";
import DashboardLayout from "./Components/Layout/DashboardLayout";

function App() {
  return (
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
  );
}

export default App;
