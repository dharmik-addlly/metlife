import { Navigate, useLocation } from "react-router-dom";
import { useSelector } from "react-redux";
import { selectAuthStatus, selectAuthUser } from "./authSlice";
import PageLoader from "../../util/PageLoader";

export default function RequireAuth({ children, workspaceAdminOnly = false }) {
  const status = useSelector(selectAuthStatus);
  const user = useSelector(selectAuthUser);
  const location = useLocation();

  if (status === "idle" || status === "loading") {
    return <PageLoader fullscreen />;
  }

  if (status !== "authenticated") {
    return <Navigate to="/" replace state={{ from: location }} />;
  }

  if (workspaceAdminOnly && user?.is_workspace_admin !== true) {
    return <Navigate to="/systems" replace />;
  }

  return children;
}
