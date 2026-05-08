import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useCurrentSession } from "./queries";

export function ProtectedRoute() {
  const session = useCurrentSession();
  const location = useLocation();

  if (session.isPending) {
    return (
      <div className="loading" aria-live="polite">
        Loading…
      </div>
    );
  }

  if (!session.data) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  return <Outlet />;
}
