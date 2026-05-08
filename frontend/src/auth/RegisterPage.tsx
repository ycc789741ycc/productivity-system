import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { useCurrentSession, useRegister } from "./queries";
import { PASSWORD_MIN, USERNAME_MAX, USERNAME_MIN, USERNAME_PATTERN } from "./types";

function describeRegisterError(status: number, detail: string | null): string {
  if (status === 409) return "Username is already taken.";
  if (status === 403)
    return "This origin is not allowed to register here. Add it to CSRF_ALLOWED_ORIGINS in docker-compose.yml or contact the operator.";
  if (status === 422) return "Username or password is invalid.";
  return detail ?? "Could not create account.";
}

const USERNAME_HINT = `${USERNAME_MIN}-${USERNAME_MAX} characters: letters, numbers, dot, dash, underscore, @.`;
const PASSWORD_HINT = `At least ${PASSWORD_MIN} characters.`;

export function RegisterPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [localError, setLocalError] = useState<string | null>(null);

  const session = useCurrentSession();
  const register = useRegister();
  const navigate = useNavigate();

  if (session.data) return <Navigate to="/tickets" replace />;

  const usernameValid =
    username.length >= USERNAME_MIN &&
    username.length <= USERNAME_MAX &&
    USERNAME_PATTERN.test(username);
  const passwordValid = password.length >= PASSWORD_MIN;
  const confirmMatches = confirm.length > 0 && confirm === password;
  const formValid = usernameValid && passwordValid && confirmMatches;

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!usernameValid) {
      setLocalError(`Username: ${USERNAME_HINT}`);
      return;
    }
    if (!passwordValid) {
      setLocalError(`Password: ${PASSWORD_HINT}`);
      return;
    }
    if (!confirmMatches) {
      setLocalError("Passwords do not match.");
      return;
    }
    setLocalError(null);
    register.mutate(
      { username, password },
      { onSuccess: () => navigate("/tickets", { replace: true }) },
    );
  };

  const remoteError = register.error
    ? describeRegisterError(register.error.status, register.error.detail)
    : null;
  const errorMessage = localError ?? remoteError;

  return (
    <div className="auth-page">
      <form className="card" onSubmit={onSubmit} aria-label="Register" noValidate>
        <h1>Create account</h1>
        <label>
          <span>Username</span>
          <input
            type="text"
            autoComplete="username"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            aria-invalid={username.length > 0 && !usernameValid}
            aria-describedby="username-hint"
            required
            autoFocus
          />
          <small id="username-hint" className="muted">
            {USERNAME_HINT}
          </small>
        </label>
        <label>
          <span>Password</span>
          <input
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            aria-invalid={password.length > 0 && !passwordValid}
            aria-describedby="password-hint"
            required
          />
          <small id="password-hint" className="muted">
            {PASSWORD_HINT}
          </small>
        </label>
        <label>
          <span>Confirm password</span>
          <input
            type="password"
            autoComplete="new-password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            aria-invalid={confirm.length > 0 && !confirmMatches}
            required
          />
        </label>
        {errorMessage ? (
          <p role="alert" className="error">
            {errorMessage}
          </p>
        ) : null}
        <button type="submit" disabled={register.isPending}>
          {register.isPending ? "Creating account…" : "Create account"}
        </button>
        {!formValid && !localError && !remoteError ? (
          <p className="muted">Fill in the fields above to enable submit.</p>
        ) : null}
        <p className="muted">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </form>
    </div>
  );
}
