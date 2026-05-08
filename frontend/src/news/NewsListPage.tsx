import { useState } from "react";
import { Link } from "react-router-dom";

import { NewsCreateForm } from "./NewsCreateForm";
import { useDeleteNewsSubscription, useNewsSubscriptionList } from "./queries";
import type { NewsAIProvider, NewsSubscription } from "./types";
import { formatTimestamp } from "./utils";

function ProviderNotice({ provider, model }: { provider: NewsAIProvider; model: string | null }) {
  if (provider === "none") {
    return (
      <div className="card muted" role="status">
        AI summaries: <strong>Disabled</strong>
      </div>
    );
  }
  return (
    <div className="card muted" role="status">
      AI summaries: <strong>Enabled</strong> — using <code>{model ?? "default"}</code>
    </div>
  );
}

function SubscriptionRow({ sub }: { sub: NewsSubscription }) {
  const remove = useDeleteNewsSubscription();
  return (
    <li className="ticket-card">
      <div
        className="ticket-card-link"
        style={{
          display: "flex",
          justifyContent: "space-between",
          gap: "0.75rem",
          alignItems: "flex-start",
        }}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="ticket-card-header">
            <h3>
              <Link to={`/news/${sub.id}`}>{sub.name}</Link>
            </h3>
          </div>
          <p className="ticket-card-meta muted" style={{ wordBreak: "break-all" }}>
            {sub.source_url}
          </p>
          <p className="ticket-card-meta muted">
            Top K: <strong>{sub.max_articles}</strong> · Last fetched:{" "}
            {formatTimestamp(sub.last_fetched_at)}
          </p>
          {sub.last_error ? (
            <p className="error" role="alert">
              {sub.last_error}
            </p>
          ) : null}
        </div>
        <button
          type="button"
          className="secondary"
          onClick={() => {
            if (window.confirm(`Delete "${sub.name}" and all its posts?`)) {
              remove.mutate(sub.id);
            }
          }}
          disabled={remove.isPending}
        >
          {remove.isPending ? "Deleting…" : "Delete"}
        </button>
      </div>
    </li>
  );
}

export function NewsListPage() {
  const [showForm, setShowForm] = useState(false);
  const list = useNewsSubscriptionList();

  if (list.isPending) {
    return <div className="loading">Loading subscriptions…</div>;
  }
  if (list.error) {
    return (
      <div className="error" role="alert">
        Failed to load subscriptions: {list.error.detail ?? list.error.message}
      </div>
    );
  }

  const items = list.data.items;

  return (
    <div className="page">
      <header className="page-header">
        <h1>News</h1>
        <div className="page-header-actions">
          <Link to="/news/digest" className="app-nav-link">
            Digest
          </Link>
          <button type="button" onClick={() => setShowForm((v) => !v)}>
            {showForm ? "Close" : "New subscription"}
          </button>
        </div>
      </header>

      {showForm ? <NewsCreateForm onCreated={() => setShowForm(false)} /> : null}

      <ProviderNotice provider={list.data.ai_provider} model={list.data.ai_model} />

      {items.length === 0 ? (
        <div className="card muted">
          No subscriptions yet. Add one to start receiving daily summaries.
        </div>
      ) : (
        <ul className="ticket-list">
          {items.map((sub) => (
            <SubscriptionRow key={sub.id} sub={sub} />
          ))}
        </ul>
      )}
    </div>
  );
}
