import {
  Navigate,
  Outlet,
  useLocation,
} from "react-router";

import { useAuth } from "../context/authContext.js";

export default function ProtectedRoute() {
  const { status, error, retrySession } = useAuth();
  const location = useLocation();

  if (status === "checking") {
    return (
      <div className="grid min-h-dvh place-items-center">
        <p className="text-app-muted">
          Checking your session...
        </p>
      </div>
    );
  }

  if (status === "error") {
    return (
      <div className="grid min-h-dvh place-items-center p-6">
        <div className="space-y-4 text-center">
          <p className="text-app-danger">{error}</p>

          <button
            onClick={retrySession}
            className="rounded-lg bg-app-primary px-4 py-2 text-white"
          >
            Retry Connection
          </button>
        </div>
      </div>
    );
  }

  if (status !== "authenticated") {
    return (
      <Navigate
        to="/login"
        replace
        state={{
          from: location.pathname + location.search,
        }}
      />
    );
  }

  return <Outlet />;
}