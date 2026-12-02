import { Navigate, useLocation } from "react-router-dom";
import { useSelector } from "react-redux";
import { selectAuthStatus } from "./authSlice";
import PageLoader from "../../util/PageLoader";

export default function RequireAuth({ children }) {
  const status = useSelector(selectAuthStatus);
  const location = useLocation();

  if (status === "idle" || status === "loading") {
    return <PageLoader fullscreen />;
  }

  if (status !== "authenticated") {
    return <Navigate to="/" replace state={{ from: location }} />;
  }

  return children;
}
