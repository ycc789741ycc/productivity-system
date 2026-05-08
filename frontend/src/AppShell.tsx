import { Link, Outlet } from "react-router-dom";

import { useCurrentSession, useLogout } from "./auth";

export function AppShell() {
  const session = useCurrentSession();
  const logout = useLogout();

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link to="/tickets" className="brand">
          Tickets
        </Link>
        {session.data ? (
          <div className="app-header-right">
            <span className="muted">{session.data.user.username}</span>
            <button
              type="button"
              className="secondary"
              onClick={() => logout.mutate()}
              disabled={logout.isPending}
            >
              {logout.isPending ? "Signing out…" : "Sign out"}
            </button>
          </div>
        ) : null}
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
