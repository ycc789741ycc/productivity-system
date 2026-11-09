import { useState, type FormEvent } from "react";

import { useApiTokens, useCreateApiToken, useDeleteApiToken } from "./queries";
import type { ApiToken, ApiTokenScope, CreatedApiToken } from "./types";

const SCOPE_OPTIONS: { value: ApiTokenScope; label: string }[] = [
  { value: "flashcards:create", label: "Create flashcards" },
  { value: "flashcards:tags:read", label: "Read flashcard tags" },
];

const SCOPE_LABEL: Record<ApiTokenScope, string> = {
  "flashcards:create": "Create flashcards",
  "flashcards:tags:read": "Read flashcard tags",
};

function formatDate(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "Never";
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
    <div className="card" role="status" aria-label="New API token">
      <p style={{ margin: 0 }}>
        <strong>Copy “{token.name}” now.</strong> This is the only time it is shown. Anyone holding
        it can do what its scopes allow, as you.
      </p>
      <label>
        <span>Token</span>
        <input
          readOnly
          value={token.token}
          onFocus={(e) => e.currentTarget.select()}
          spellCheck={false}
        />
      </label>
      <div className="row">
        <button type="button" className="secondary" onClick={() => void copy()}>
          {copyState === "copied" ? "Copied" : "Copy"}
        </button>
        <button type="button" onClick={onDone}>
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
    <li className="card" aria-label={`API token ${token.name}`}>
      <div className="settings-card-header">
        <h3 style={{ margin: 0, fontSize: "1rem" }}>{token.name}</h3>
        <code>{token.token_prefix}…</code>
      </div>
      <dl className="settings-summary">
        <div>
          <dt>Can</dt>
          <dd>{token.scopes.map((s) => SCOPE_LABEL[s]).join(", ")}</dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>{formatDate(token.created_at)}</dd>
        </div>
        <div>
          <dt>Last used</dt>
          <dd>{formatDate(token.last_used_at)}</dd>
        </div>
      </dl>
      <div className="row">
        {isConfirming ? (
          <>
            <button
              type="button"
              className="danger"
              onClick={() => del.mutate(token.id)}
              disabled={del.isPending}
            >
              {del.isPending ? "Revoking…" : `Revoke “${token.name}”`}
            </button>
            <button
              type="button"
              className="secondary"
              onClick={() => setIsConfirming(false)}
              disabled={del.isPending}
            >
              Cancel
            </button>
          </>
        ) : (
          <button type="button" className="danger" onClick={() => setIsConfirming(true)}>
            Revoke
          </button>
        )}
      </div>
      {isConfirming && !del.isPending ? (
        <p className="muted" role="note" style={{ margin: 0 }}>
          Anything using “{token.name}” stops working immediately.
        </p>
      ) : null}
      {del.error ? (
        <p className="error" role="alert">
          {del.error.detail ?? "Could not revoke the token."}
        </p>
      ) : null}
    </li>
  );
}

export function ApiTokensSection() {
  const tokens = useApiTokens();
  const create = useCreateApiToken();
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
        },
      },
    );
  }

  return (
    <section className="card" aria-labelledby="api-tokens-heading">
      <h2 id="api-tokens-heading">API tokens</h2>
      <p className="muted" style={{ margin: 0 }}>
        Let another program act for you with limited access, such as the ChatGPT flashcard export. A
        token can only do what its scopes allow, and nothing else in your account.
      </p>

      {created ? <NewTokenNotice token={created} onDone={() => setCreated(null)} /> : null}

      <form onSubmit={handleSubmit} aria-label="Create API token">
        <label>
          <span>Name</span>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={100}
            placeholder="ChatGPT flashcard export"
            autoComplete="off"
          />
        </label>
        <fieldset className="settings-fieldset">
          <legend>Scopes</legend>
          {SCOPE_OPTIONS.map((option) => (
            <label key={option.value} className="row" style={{ alignItems: "center" }}>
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

      {tokens.isPending ? (
        <p className="loading">Loading tokens…</p>
      ) : tokens.error ? (
        <p className="error" role="alert">
          Failed to load tokens: {tokens.error.detail ?? tokens.error.message}
        </p>
      ) : tokens.data.length === 0 ? (
        <p className="muted">No tokens yet. Nothing outside this browser can reach your account.</p>
      ) : (
        <ul aria-label="Your API tokens" style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {tokens.data.map((token) => (
            <TokenRow key={token.id} token={token} />
          ))}
        </ul>
      )}
    </section>
  );
}
