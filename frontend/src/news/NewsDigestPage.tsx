import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { useUpdateUserSettings, useUserSettings } from "../settings/queries";
import { useDefaultDigestPrompt, useGenerateNewsDigest, useNewsDigest } from "./queries";
import { formatTimestamp } from "./utils";

export function NewsDigestPage() {
  const digest = useNewsDigest();
  const generate = useGenerateNewsDigest();
  const defaultPrompt = useDefaultDigestPrompt();
  const settings = useUserSettings();
  const updateSettings = useUpdateUserSettings();

  // Local copy of the prompt so the user can edit before saving. Hydrated
  // when settings load and re-synced when the user clicks "Reset".
  const [prompt, setPrompt] = useState<string>("");
  const [savedNote, setSavedNote] = useState<string | null>(null);

  useEffect(() => {
    if (settings.data) {
      setPrompt(settings.data.digest_prompt ?? "");
    }
  }, [settings.data]);

  if (settings.isPending || defaultPrompt.isPending) {
    return <div className="loading">Loading…</div>;
  }
  if (settings.error) {
    return (
      <div className="error" role="alert">
        Failed to load settings: {settings.error.detail ?? settings.error.message}
      </div>
    );
  }

  const isUsingDefault = !prompt.trim();
  const placeholderText = defaultPrompt.data ?? "";

  function handleSavePrompt() {
    setSavedNote(null);
    const trimmed = prompt.trim();
    updateSettings.mutate(
      { digest_prompt: trimmed === "" ? "" : trimmed },
      {
        onSuccess: () => {
          setSavedNote(trimmed === "" ? "Prompt reset to default." : "Prompt saved.");
        },
      },
    );
  }

  function handleResetPrompt() {
    setPrompt("");
    setSavedNote(null);
  }

  return (
    <div className="page">
      <Link to="/news" className="back-link">
        ← Back to subscriptions
      </Link>
      <header className="page-header">
        <h1>Digest</h1>
        <div className="page-header-actions">
          <button type="button" onClick={() => generate.mutate()} disabled={generate.isPending}>
            {generate.isPending ? "Generating…" : "Generate digest"}
          </button>
        </div>
      </header>

      <div className="card">
        <p className="muted" style={{ margin: 0 }}>
          Synthesizes recent posts across all your subscriptions using the prompt below. Default
          focus: technology trends and their future applications.
        </p>
      </div>

      {generate.error ? (
        <div className="error" role="alert">
          {generate.error.detail ?? generate.error.message}
        </div>
      ) : null}

      <article className="card">
        <h2>Latest digest</h2>
        {digest.isPending ? (
          <p className="muted">Loading…</p>
        ) : digest.error ? (
          <p className="error" role="alert">
            {digest.error.detail ?? digest.error.message}
          </p>
        ) : digest.data ? (
          <>
            <p className="muted" style={{ fontSize: "0.85rem" }}>
              Generated {formatTimestamp(digest.data.generated_at)} ·{" "}
              {digest.data.is_default_prompt ? "default prompt" : "custom prompt"}
            </p>
            <div className="news-digest-content">
              {digest.data.content
                .split(/\n{2,}/)
                .map((para, i) => (para.trim() ? <p key={i}>{para.trim()}</p> : null))}
            </div>
          </>
        ) : (
          <p className="muted">
            No digest yet. Click <strong>Generate digest</strong> above to synthesize one from your
            subscribed posts.
          </p>
        )}
      </article>

      <article className="card">
        <h2>Prompt</h2>
        <p className="muted" style={{ fontSize: "0.85rem" }}>
          Tune what the AI looks for. Leave blank to use the default
          {isUsingDefault ? " (currently active)" : ""}.
        </p>
        <label>
          <span>{isUsingDefault ? "Default (read-only preview)" : "Your prompt"}</span>
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={placeholderText}
            rows={10}
            maxLength={4000}
            style={{ fontFamily: "inherit", lineHeight: 1.5 }}
          />
        </label>
        {updateSettings.error ? (
          <p className="error" role="alert">
            {updateSettings.error.detail ?? updateSettings.error.message}
          </p>
        ) : null}
        {savedNote ? (
          <p className="muted" role="status">
            {savedNote}
          </p>
        ) : null}
        <div className="row">
          <button type="button" onClick={handleSavePrompt} disabled={updateSettings.isPending}>
            {updateSettings.isPending ? "Saving…" : "Save prompt"}
          </button>
          <button
            type="button"
            className="secondary"
            onClick={handleResetPrompt}
            disabled={updateSettings.isPending}
          >
            Reset to default
          </button>
        </div>
      </article>
    </div>
  );
}
