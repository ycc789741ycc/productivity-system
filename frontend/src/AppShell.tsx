import { Link, NavLink, Outlet } from "react-router-dom";

import { useCurrentSession, useLogout } from "./auth";

export function AppShell() {
  const session = useCurrentSession();
  const logout = useLogout();
  const isAuthenticated = Boolean(session.data);

  return (
    <div className="app-shell">
      <header className="app-header">
        <div className="app-header-left">
          <Link to="/" className="brand">
            Productivity System
          </Link>
          {isAuthenticated ? (
            <nav className="app-nav" aria-label="Primary">
              <NavLink
                to="/tickets"
                className={({ isActive }) => (isActive ? "app-nav-link is-active" : "app-nav-link")}
              >
                Tickets
              </NavLink>
              <NavLink
                to="/news"
                className={({ isActive }) => (isActive ? "app-nav-link is-active" : "app-nav-link")}
              >
                News
              </NavLink>
            </nav>
          ) : null}
        </div>
        {isAuthenticated && session.data ? (
          <div className="app-header-right">
            <span className="muted">{session.data.user.username}</span>
            <NavLink
              to="/settings"
              className={({ isActive }) =>
                isActive ? "app-icon-button is-active" : "app-icon-button"
              }
              aria-label="Settings"
              title="Settings"
            >
              <span aria-hidden="true">⚙</span>
            </NavLink>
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
