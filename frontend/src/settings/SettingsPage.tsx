import { useEffect, useState, type FormEvent } from "react";

import { ApiTokensSection } from "./ApiTokensSection";
import { useProviderModels, useUpdateUserSettings, useUserSettings } from "./queries";
import type { CatalogProvider, ProviderChoice, ProviderModels, UserSettingsUpdate } from "./types";

const PROVIDER_OPTIONS: { value: "" | ProviderChoice; label: string }[] = [
  { value: "", label: "Use server default" },
  { value: "claude", label: "Anthropic Claude" },
  { value: "openai", label: "OpenAI" },
  { value: "vllm", label: "vLLM (self-hosted)" },
];

const PROVIDER_LABEL: Record<ProviderChoice, string> = {
  claude: "Anthropic Claude",
  openai: "OpenAI",
  vllm: "vLLM (self-hosted)",
  none: "Disabled",
};

function toCatalogProvider(provider: "" | ProviderChoice): CatalogProvider | null {
  return provider === "claude" || provider === "openai" ? provider : null;
}

function describeModelList(models: ProviderModels | undefined): string | null {
  if (!models) return null;
  if (models.error) {
    const shown = models.source === "cache" ? "the last list loaded" : "the built-in list";
    const reason = models.error.replace(/\.$/, "");
    return `Couldn't load the current model list: ${reason}. Showing ${shown}.`;
  }
  if (models.source === "fallback") {
    return "Showing the built-in list. Enter an API key to load the provider's current models.";
  }
  return null;
}

function describeKeyState(configured: boolean, last4: string | null): string {
  if (!configured) return "Not configured";
  return last4 ? `Configured · ends in …${last4}` : "Configured";
}

export function SettingsPage() {
  const settings = useUserSettings();
  const update = useUpdateUserSettings();

  const [provider, setProvider] = useState<"" | ProviderChoice>("");
  const [model, setModel] = useState<string>("");
  const [baseUrl, setBaseUrl] = useState<string>("");
  const [apiKey, setApiKey] = useState("");
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  // A saved model the provider no longer lists; shown once it's reset.
  const [droppedModel, setDroppedModel] = useState<string | null>(null);

  const catalogProvider = toCatalogProvider(provider);
  const providerModels = useProviderModels(catalogProvider, apiKey);
  // Only a list the provider actually returned can rule a model out; the
  // built-in fallback may lag behind what the key can use.
  const listedModels =
    providerModels.query.data && providerModels.query.data.source !== "fallback"
      ? providerModels.query.data.models
      : null;

  useEffect(() => {
    if (settings.data) {
      setProvider(
        settings.data.news_ai_provider === "none" ? "" : (settings.data.news_ai_provider ?? ""),
      );
      setModel(settings.data.news_ai_model ?? "");
      setBaseUrl(settings.data.news_ai_base_url ?? "");
    }
  }, [settings.data]);

  useEffect(() => {
    if (listedModels && model && !listedModels.includes(model)) {
      setDroppedModel(model);
      setModel("");
    }
  }, [listedModels, model]);

  if (settings.isPending) {
    return <div className="loading">Loading settings…</div>;
  }
  if (settings.error) {
    return (
      <div className="error" role="alert">
        Failed to load settings: {settings.error.detail ?? settings.error.message}
      </div>
    );
  }

  const data = settings.data;
  const enabled = data.news_ai_enabled;
  const savedProviderLabel: string =
    data.news_ai_provider === null
      ? `Using server default (${PROVIDER_LABEL[data.effective_provider]})`
      : PROVIDER_LABEL[data.news_ai_provider];
  // Models for the *currently-selected* provider in the form (which may
  // differ from the persisted provider while the user is editing): the
  // live list once loaded, the settings payload's list until then.
  const modelOptions: string[] =
    catalogProvider === null
      ? []
      : (providerModels.query.data?.models ?? data.available_models?.[catalogProvider] ?? []);
  const defaultModel: string | undefined =
    catalogProvider === null
      ? undefined
      : (providerModels.query.data?.default_model ??
        data.default_models?.[catalogProvider] ??
        modelOptions[0]);
  const modelListNote: string | null = providerModels.query.error
    ? `Couldn't load the current model list: ${providerModels.query.error.detail ?? providerModels.query.error.message}`
    : describeModelList(providerModels.query.data);
  const isLoadingModels = providerModels.query.isFetching || providerModels.refresh.isPending;
  const modelDisplay: string =
    data.effective_model ?? (data.effective_provider === "none" ? "—" : "default");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setStatusMessage(null);
    const payload: UserSettingsUpdate = {
      news_ai_provider: provider === "" ? null : provider,
      news_ai_model: model === "" ? null : model,
      news_ai_base_url: baseUrl.trim() === "" ? null : baseUrl.trim(),
    };
    if (apiKey) payload.api_key = apiKey;
    update.mutate(payload, {
      onSuccess: () => {
        setApiKey("");
        setStatusMessage("Settings saved.");
      },
    });
  }

  function saveModelOnly() {
    setStatusMessage(null);
    // Sending only news_ai_model tells the backend to skip the
    // credential re-validation roundtrip. The stored key was already
    // authenticated when it was set; changing the model doesn't
    // re-authenticate.
    update.mutate(
      { news_ai_model: model === "" ? null : model },
      {
        onSuccess: () => setStatusMessage("Model saved."),
      },
    );
  }

  function clearKey() {
    setStatusMessage(null);
    update.mutate(
      { api_key: "" },
      {
        onSuccess: () => setStatusMessage("API key cleared."),
      },
    );
  }

  function toggleEnabled() {
    setStatusMessage(null);
    update.mutate(
      { news_ai_enabled: !enabled },
      {
        onSuccess: () => {
          setStatusMessage(enabled ? "AI summaries disabled." : "AI summaries enabled.");
        },
      },
    );
  }

  return (
    <div className="page">
      <header className="page-header">
        <h1>Settings</h1>
      </header>

      <form className="card" onSubmit={handleSubmit} aria-label="AI provider settings">
        <div className="settings-card-header">
          <h2>AI configuration</h2>
          <span
            className={enabled ? "badge badge-done" : "badge badge-failed"}
            aria-label={enabled ? "AI summaries enabled" : "AI summaries disabled"}
          >
            {enabled ? "Enabled" : "Disabled"}
          </span>
          <button
            type="button"
            className={enabled ? "secondary" : ""}
            onClick={toggleEnabled}
            disabled={update.isPending}
            aria-pressed={enabled}
          >
            {update.isPending ? "Working…" : enabled ? "Disable" : "Enable"}
          </button>
        </div>

        <dl className="settings-summary" aria-label="Current configuration">
          <div>
            <dt>Provider</dt>
            <dd>{savedProviderLabel}</dd>
          </div>
          <div>
            <dt>Model</dt>
            <dd>
              <code>{modelDisplay}</code>
            </dd>
          </div>
          <div>
            <dt>API key</dt>
            <dd>{describeKeyState(data.api_key_configured, data.api_key_last4)}</dd>
          </div>
        </dl>

        <p className="muted">
          Choose which model summarizes news posts for you. Per-user values override the server's
          defaults. Saving runs a quick test call against the provider — your settings are persisted
          only if it succeeds. Use the {enabled ? "Disable" : "Enable"} button above to toggle the
          feature without losing your configuration.
        </p>

        <fieldset disabled={!enabled} className="settings-fieldset" aria-disabled={!enabled}>
          <label>
            <span>Provider</span>
            <select
              value={provider}
              onChange={(e) => {
                const next = e.target.value as "" | ProviderChoice;
                setProvider(next);
                // Switching providers clears any stale model/base-URL
                // selection so the form doesn't carry over values scoped
                // to the previous provider.
                setModel("");
                setBaseUrl("");
                setDroppedModel(null);
              }}
            >
              {PROVIDER_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          {provider === "vllm" ? (
            <>
              <label>
                <span>Base URL</span>
                <input
                  type="text"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                  placeholder="http://localhost:8000/v1"
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
              <label>
                <span>Model</span>
                <input
                  type="text"
                  value={model}
                  onChange={(e) => setModel(e.target.value)}
                  placeholder="the model name your server was started with"
                  autoComplete="off"
                  spellCheck={false}
                />
              </label>
            </>
          ) : null}

          {modelOptions.length > 0 ? (
            <div>
              <label>
                <span>Model</span>
                <select
                  value={model}
                  onChange={(e) => {
                    setModel(e.target.value);
                    setDroppedModel(null);
                  }}
                >
                  <option value="">Use provider default ({defaultModel})</option>
                  {modelOptions.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </label>
              {droppedModel ? (
                <p className="muted" role="note">
                  {droppedModel} isn't in this provider's current list, so the selection was reset
                  to the provider default.
                </p>
              ) : null}
              {isLoadingModels ? (
                <p className="muted" aria-live="polite">
                  Loading models…
                </p>
              ) : modelListNote ? (
                <p className="muted" aria-live="polite">
                  {modelListNote}
                </p>
              ) : null}
              <div className="row" style={{ marginTop: "0.5rem" }}>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => providerModels.refresh.mutate()}
                  disabled={isLoadingModels}
                  title="Ask the provider for its current models now."
                >
                  Refresh list
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={saveModelOnly}
                  disabled={update.isPending || model === (data.news_ai_model ?? "") || !enabled}
                  title="Save the selected model without re-validating the API key."
                >
                  {update.isPending ? "Saving…" : "Save model"}
                </button>
              </div>
            </div>
          ) : null}

          <label>
            <span>API key</span>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={
                data.api_key_configured
                  ? "Leave blank to keep current"
                  : provider === "vllm"
                    ? "Optional — only if your server requires auth"
                    : "sk-…"
              }
              autoComplete="off"
              spellCheck={false}
            />
          </label>
        </fieldset>

        {update.error ? (
          <div className="error" role="alert">
            {update.error.detail ?? update.error.message}
          </div>
        ) : null}
        {statusMessage ? (
          <div className="muted" role="status">
            {statusMessage}
          </div>
        ) : null}

        <div className="row">
          <button type="submit" disabled={update.isPending || !enabled}>
            {update.isPending ? "Validating…" : "Save"}
          </button>
          {data.api_key_configured ? (
            <button
              type="button"
              className="secondary"
              onClick={clearKey}
              disabled={update.isPending}
            >
              Clear key
            </button>
          ) : null}
        </div>
      </form>

      <div className="card muted" role="note">
        <p style={{ margin: 0 }}>
          The key is encrypted before it's stored, never returned to the browser, and only ever
          shown back as the last four characters for confirmation.
        </p>
      </div>

      <ApiTokensSection />
    </div>
  );
}
