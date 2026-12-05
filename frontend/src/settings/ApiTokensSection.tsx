import { useState, type FormEvent } from "react";

import { Icon } from "../Icon";
import { useApiTokens, useCreateApiToken, useDeleteApiToken } from "./queries";
import type { ApiToken, ApiTokenScope, CreatedApiToken } from "./types";

const SCOPE_LABEL: Record<ApiTokenScope, string> = {
  "flashcards:create": "Create flashcards",
  "flashcards:tags:read": "Read flashcard tags",
  "tickets:read": "Read tickets",
  // Never delete: deleting a ticket needs a signed-in browser (ADR 0007).
  "tickets:write": "Create and edit tickets",
  "learn:read": "Read learning goals and test results",
  // Drafts only: accepting a map and taking tests need a signed-in browser (ADR 0009).
  "learn:write": "Save learning maps and skill tests",
  "learn:evaluate": "Score open answers",
  "knowledge:read": "Read reading materials",
  // Save only: editing, deleting and read state need a signed-in browser (ADR 0012).
  "knowledge:write": "Save reading materials",
};

const SCOPE_OPTIONS: { value: ApiTokenScope; label: string }[] = (
  Object.keys(SCOPE_LABEL) as ApiTokenScope[]
).map((value) => ({ value, label: SCOPE_LABEL[value] }));

function formatDate(value: string | null): string {
  return value
    ? new Date(value).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "Never";
}

function NewTokenNotice({ token, onDone }: { token: CreatedApiToken; onDone: () => void }) {
  const [copyState, setCopyState] = useState<"idle" | "copied" | "failed">("idle");

  async function copy() {
    try {
      await navigator.clipboard.writeText(token.token);
      setCopyState("copied");
    } catch {
      setCopyState("failed");
    }
  }

  return (
    <div className="token-notice" role="status" aria-label="New API token">
      <p className="token-notice-title">
        Copy “{token.name}” now — it won’t be shown again. Anyone holding it can do what its scopes
        allow, as you.
      </p>
      <div className="token-notice-row">
        <label className="token-notice-value">
          <span className="visually-hidden">Token</span>
          <input
            readOnly
            value={token.token}
            onFocus={(e) => e.currentTarget.select()}
            spellCheck={false}
          />
        </label>
        <button type="button" className="dark" onClick={() => void copy()}>
          {copyState === "copied" ? "Copied" : "Copy"}
        </button>
        <button type="button" className="secondary" onClick={onDone}>
          Done
        </button>
      </div>
      {copyState === "failed" ? (
        <p className="error" role="alert">
          Couldn&apos;t copy automatically. Select the token above and copy it by hand.
        </p>
      ) : null}
    </div>
  );
}

function TokenRow({ token }: { token: ApiToken }) {
  const del = useDeleteApiToken();
  const [isConfirming, setIsConfirming] = useState(false);

  return (
    <tr aria-label={`API token ${token.name}`}>
      <td>
        <div className="token-name">{token.name}</div>
        <code className="token-prefix">{token.token_prefix}…</code>
      </td>
      <td>
        <div className="library-tags">
          {token.scopes.map((s) => (
            <span key={s} className="badge badge-tag">
              {SCOPE_LABEL[s]}
            </span>
          ))}
        </div>
      </td>
      <td>{formatDate(token.created_at)}</td>
      <td>{formatDate(token.last_used_at)}</td>
      <td className="token-actions">
        {isConfirming ? (
          <div className="token-confirm">
            <p className="muted" role="note">
              Anything using “{token.name}” stops working immediately.
            </p>
            <div className="row" style={{ justifyContent: "flex-end" }}>
              <button
                type="button"
                className="secondary"
                onClick={() => setIsConfirming(false)}
                disabled={del.isPending}
              >
                Cancel
              </button>
              <button
                type="button"
                className="danger-solid"
                onClick={() => del.mutate(token.id)}
                disabled={del.isPending}
              >
                {del.isPending ? "Revoking…" : `Revoke “${token.name}”`}
              </button>
            </div>
          </div>
        ) : (
          <button type="button" className="danger" onClick={() => setIsConfirming(true)}>
            Revoke
          </button>
        )}
        {del.error ? (
          <p className="error" role="alert">
            {del.error.detail ?? "Could not revoke the token."}
          </p>
        ) : null}
      </td>
    </tr>
  );
}

export function ApiTokensSection() {
  const tokens = useApiTokens();
  const create = useCreateApiToken();
  const [isCreating, setIsCreating] = useState(false);
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<ApiTokenScope[]>(SCOPE_OPTIONS.map((o) => o.value));
  const [created, setCreated] = useState<CreatedApiToken | null>(null);

  const canSubmit = name.trim().length > 0 && scopes.length > 0 && !create.isPending;

  function toggleScope(scope: ApiTokenScope, isChecked: boolean) {
    setScopes((prev) => (isChecked ? [...prev, scope] : prev.filter((s) => s !== scope)));
  }

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!canSubmit) return;
    create.mutate(
      { name: name.trim(), scopes },
      {
        onSuccess: (token) => {
          setCreated(token);
          setName("");
          setIsCreating(false);
        },
      },
    );
  }

  return (
    <section id="tokens" className="card settings-section" aria-labelledby="api-tokens-heading">
      <div className="settings-section-head">
        <div className="settings-section-title">
          <h2 id="api-tokens-heading">API tokens</h2>
          <p>
            Let another app, like the ChatGPT connector, act for you. A token can only do what its
            scopes allow.
          </p>
        </div>
        <button
          type="button"
          className="secondary"
          onClick={() => setIsCreating((v) => !v)}
          aria-expanded={isCreating}
        >
          {isCreating ? null : <Icon name="plus" />}
          {isCreating ? "Close" : "New token"}
        </button>
      </div>

      {created ? <NewTokenNotice token={created} onDone={() => setCreated(null)} /> : null}

      {isCreating ? (
        <form className="token-form" onSubmit={handleSubmit} aria-label="Create API token">
          <label>
            <span>Name</span>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={100}
              placeholder="ChatGPT"
              autoComplete="off"
            />
          </label>
          <fieldset className="token-scopes">
            <legend>Scopes</legend>
            {SCOPE_OPTIONS.map((option) => (
              <label key={option.value} className="checkbox-row">
                <input
                  type="checkbox"
                  checked={scopes.includes(option.value)}
                  onChange={(e) => toggleScope(option.value, e.target.checked)}
                />
                <span>
                  {option.label} <code>{option.value}</code>
                </span>
              </label>
            ))}
          </fieldset>
          {create.error ? (
            <p className="error" role="alert">
              {create.error.detail ?? "Could not create the token."}
            </p>
          ) : null}
          <div className="row">
            <button type="submit" disabled={!canSubmit}>
              {create.isPending ? "Creating…" : "Create token"}
            </button>
          </div>
        </form>
      ) : null}

      {tokens.isPending ? (
        <p className="loading">Loading tokens…</p>
      ) : tokens.error ? (
        <p className="error" role="alert">
          Failed to load tokens: {tokens.error.detail ?? tokens.error.message}
        </p>
      ) : tokens.data.length === 0 ? (
        <p className="settings-empty">
          No tokens yet. Nothing outside this browser can reach your account.
        </p>
      ) : (
        <div className="token-table-wrap">
          <table className="token-table" aria-label="Your API tokens">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Scopes</th>
                <th scope="col">Created</th>
                <th scope="col">Last used</th>
                <th scope="col">
                  <span className="visually-hidden">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {tokens.data.map((token) => (
                <TokenRow key={token.id} token={token} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
