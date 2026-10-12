import { Navigate, Route, Routes } from "react-router-dom";
import SignIn from "./Components/SignIn";
import Systems from "./Components/Systems";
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
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;