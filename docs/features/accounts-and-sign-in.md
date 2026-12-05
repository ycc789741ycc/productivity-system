# Accounts and sign-in

Every account is private: a user sees and changes only their own tickets, sprints, learning maps,
materials and flashcards. There are no teams, roles or shared workspaces, and no admin.

## Who uses it

Anyone who can reach the app. Registration is open.

## Entry points

- Screens: `/register`, `/login`; sign out from the app's menu.
- API: `POST /api/v1/users` (register, then signed in), `/api/v1/sessions` (sign in and out). The
  request and response shapes are in the OpenAPI document at `/api/v1/docs`.
- Configuration: `ADMIN_USERNAME` / `ADMIN_PASSWORD` in `.env` create a bootstrap account at
  startup, or keep its password in sync. It is an ordinary account.

## Rules and limits

- A username is 3–64 characters of `[a-zA-Z0-9_.-]`; a password at least 8 characters. Passwords
  are stored as argon2 hashes.
- A session is an opaque id in an HttpOnly, SameSite=Lax cookie (Secure when `COOKIE_SECURE=true`).
  Signing out deletes the session row.
- Every route but registration, sign-in and `/health` needs a session, or answers `401`.
- Another user's record answers `404`, never `403`, so its existence does not leak.
- Programs, such as the ChatGPT connector, sign in with a scoped personal API token instead of a
  cookie ([settings-and-api-tokens.md](settings-and-api-tokens.md), ADR 0003).
