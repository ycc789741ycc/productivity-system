import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { NewsEditForm } from "./NewsEditForm";
import { useNewsSubscription, useRefreshNewsSubscription } from "./queries";
import type { NewsAIProvider, NewsPost } from "./types";
import { formatTimestamp } from "./utils";

function ProviderNotice({ provider, model }: { provider: NewsAIProvider; model: string | null }) {
  if (provider === "none") {
    return (
      <p className="muted" role="status" style={{ fontSize: "0.85rem" }}>
        AI summaries: <strong>Disabled</strong>
      </p>
    );
  }
  return (
    <p className="muted" role="status" style={{ fontSize: "0.85rem" }}>
      AI summaries: <strong>Enabled</strong> — using <code>{model ?? "default"}</code>
    </p>
  );
}

function PostCard({ post }: { post: NewsPost }) {
  return (
    <li className="ticket-card">
      <div className="ticket-card-link">
        <div className="ticket-card-header">
          <h3>
            <a href={post.url} target="_blank" rel="noopener noreferrer">
              {post.title}
            </a>
          </h3>
        </div>
        <p className="ticket-card-meta muted">Fetched: {formatTimestamp(post.fetched_at)}</p>
        {post.summary_bullets.length > 0 ? (
          <ul style={{ paddingLeft: "1.2rem", margin: "0.5rem 0" }}>
            {post.summary_bullets.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
        ) : post.excerpt ? (
          <p className="ticket-card-desc">{post.excerpt}</p>
        ) : null}
      </div>
    </li>
  );
}

export function NewsDetailPage() {
  const { id } = useParams<{ id: string }>();
  const detail = useNewsSubscription(id);
  const refresh = useRefreshNewsSubscription();
  const [editing, setEditing] = useState(false);

  if (!id) return <div className="error">Invalid subscription</div>;
  if (detail.isPending) return <div className="loading">Loading…</div>;
  if (detail.error) {
    return (
      <div className="error" role="alert">
        {detail.error.detail ?? detail.error.message}
      </div>
    );
  }

  const { subscription, posts, ai_provider, ai_model } = detail.data;
  const refreshError = refresh.data?.error;

  return (
    <div className="page">
      <Link to="/news" className="back-link">
        ← Back to subscriptions
      </Link>
      <header className="page-header">
        <h1>{subscription.name}</h1>
        <div className="page-header-actions">
          <button type="button" className="secondary" onClick={() => setEditing((v) => !v)}>
            {editing ? "Close" : "Edit"}
          </button>
          <button
            type="button"
            onClick={() => refresh.mutate(subscription.id)}
            disabled={refresh.isPending}
          >
            {refresh.isPending ? "Refreshing…" : "Refresh now"}
          </button>
        </div>
      </header>

      {editing ? (
        <NewsEditForm
          subscription={subscription}
          onCancel={() => setEditing(false)}
          onSaved={() => setEditing(false)}
        />
      ) : null}

      <div className="card">
        <p className="muted" style={{ wordBreak: "break-all" }}>
          {subscription.source_url}
        </p>
        <p className="muted">
          Top K: <strong>{subscription.max_articles}</strong> · Last fetched:{" "}
          {formatTimestamp(subscription.last_fetched_at)}
        </p>
        {subscription.last_error ? (
          <p className="error" role="alert">
            {subscription.last_error}
          </p>
        ) : null}
        {refresh.data && !refresh.data.error ? (
          <p className="muted" role="status">
            +{refresh.data.new_post_count} new post(s), {refresh.data.skipped_count} already seen.
          </p>
        ) : null}
        {refreshError ? (
          <p className="error" role="alert">
            Refresh failed: {refreshError}
          </p>
        ) : null}
        <ProviderNotice provider={ai_provider} model={ai_model} />
      </div>

      {posts.length === 0 ? (
        <div className="card muted">No posts yet. Click "Refresh now" to fetch.</div>
      ) : (
        <ul className="ticket-list">
          {posts.map((post) => (
            <PostCard key={post.id} post={post} />
          ))}
        </ul>
      )}
    </div>
  );
}
