import { useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";

import { useCurrentSession, useLogin } from "./queries";

interface LocationState {
  from?: { pathname: string };
}

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const login = useLogin();
  const session = useCurrentSession();
  const location = useLocation();
  const from = (location.state as LocationState | null)?.from?.pathname ?? "/tickets";

  if (session.data) return <Navigate to={from} replace />;

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    login.mutate({ username, password });
  };

  return (
    <div className="auth-page">
      <form className="card" onSubmit={onSubmit} aria-label="Login">
        <h1>Sign in</h1>
        <label>
          <span>Username</span>
          <input
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            required
            autoFocus
          />
        </label>
        <label>
          <span>Password</span>
          <input
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {login.error ? (
          <p role="alert" className="error">
            {login.error.status === 401
              ? "Invalid username or password."
              : (login.error.detail ?? "Sign-in failed.")}
          </p>
        ) : null}
        <button type="submit" disabled={login.isPending}>
          {login.isPending ? "Signing in…" : "Sign in"}
        </button>
        <p className="muted">
          New here? <Link to="/register">Create an account</Link>
        </p>
      </form>
    </div>
  );
}
