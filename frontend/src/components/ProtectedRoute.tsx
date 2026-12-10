import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "@/stores/auth";
import type { Role } from "@/types";

export function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const user = useAuth((s) => s.user);
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (roles && !roles.includes(user.role)) return <Navigate to={user.role === "CONSUMER" ? "/dashboard" : "/admin"} replace />;
  return <Outlet />;
}
